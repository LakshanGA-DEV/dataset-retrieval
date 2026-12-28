"""Turns a downloaded file into a DataFrame. Files are only parsed, never executed.

The real content decides the format, not the file name. Archives are read member by member with
size, ratio and name checks; nothing is ever extracted to a path taken from the archive.
"""

import csv
import gzip
import io
import itertools
import json
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO, Any

import pandas as pd
import pyarrow.parquet as pq

# Marks that people type where a value is unknown. pandas already knows "", "NA", "N/A", "null" and similar.
PLACEHOLDERS = frozenset(
    {"", "?", "-", "--", ".", "..", "n.a.", "N.A.", "missing", "Missing", "not available"}
)
SUPPORTED = ("parquet", "csv", "jsonl", "json", "excel", "arff")


class ReadError(Exception):
    """A file problem with a message that is safe to show to users."""


@dataclass
class Limits:
    max_rows: int
    max_columns: int
    max_expanded: int
    max_ratio: int


@dataclass
class Table:
    frame: pd.DataFrame
    format: str
    complete: bool
    total_rows: int | None = None
    member: str | None = None
    warnings: list[str] = field(default_factory=list)
    # How pandas can read the same table again: "options" for read_csv, "member" of an archive and so on.
    reading: dict[str, Any] = field(default_factory=dict)


def sniff(head: bytes, name: str) -> str:
    """The format shown by the first bytes, using the name only to separate text formats."""
    if head.startswith(b"PAR1"):
        return "parquet"
    if head.startswith(b"PK\x03\x04"):
        workbook = name.lower().endswith((".xlsx", ".xlsm")) or b"xl/workbook.xml" in head
        return "excel" if workbook else "zip"
    if head.startswith(b"\x1f\x8b"):
        return "gzip"
    if head.startswith(
        (
            b"\xd0\xcf\x11\xe0",
            b"%PDF",
            b"\x7fELF",
            b"MZ",
            b"\x89PNG",
            b"\xff\xd8\xff",
            b"\x89HDF",
            b"Rar!",
            b"7z\xbc\xaf",
            b"BZh",
        )
    ):
        raise ReadError("This file type cannot be inspected.")
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        head = head[: len(head) // 2 * 2].decode("utf-16", errors="replace").encode()
    text = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if re.match(rb"(?i)<(!doctype|html|\?xml)", text):
        raise ReadError("This is a web page, not a data file.")
    if b"\x00" in head:
        raise ReadError("This looks like a binary file that cannot be inspected.")
    lowered = name.lower()
    if re.search(rb"(?im)^\s*@relation\b", head):
        return "arff"
    if text.startswith((b"{", b"[")):
        lines = [line for line in text.splitlines() if line.strip()]
        many = (
            text.startswith(b"{")
            and len(lines) > 1
            and lines[1].lstrip().startswith(b"{")
            and lines[0].rstrip().endswith(b"}")
        )
        return "jsonl" if many or lowered.endswith((".jsonl", ".ndjson")) else "json"
    return "csv"


def check_archive(archive: zipfile.ZipFile, limits: Limits) -> None:
    infos = archive.infolist()
    if len(infos) > 10_000:
        raise ReadError("The archive has too many files to inspect safely.")
    total = sum(info.file_size for info in infos)
    packed = sum(info.compress_size for info in infos) or 1
    if total > limits.max_expanded * 4 or (total > 10_000_000 and total / packed > limits.max_ratio):
        raise ReadError("The archive expands to an unsafe size, so it was not opened.")


def _bounded(stream: IO[bytes] | gzip.GzipFile, limits: Limits) -> tuple[bytes, bool]:
    """Reads at most the allowed size. Declared sizes are not trusted, so bytes are counted."""
    data = stream.read(limits.max_expanded + 1)
    return data[: limits.max_expanded], len(data) > limits.max_expanded


def read_table(path: Path, name: str, limits: Limits, truncated: bool = False) -> Table:
    with path.open("rb") as file:
        head = file.read(64 * 1024)
    kind = sniff(head, name)
    if truncated and kind not in {"csv", "jsonl", "gzip", "arff"}:
        raise ReadError("The file is larger than the inspection limit and cannot be read in part.")
    if kind == "zip":
        return _read_zip(path, limits)
    if kind == "gzip":
        with gzip.open(path) as stream:
            try:
                data, cut = _bounded(stream, limits)
            except (EOFError, OSError, zlib.error):
                raise ReadError("The compressed file is incomplete or damaged.") from None
        inner = name[:-3] if name.lower().endswith(".gz") else name
        table = _read_bytes(data, inner, limits, cut or truncated)
        table.reading["compression"] = "gzip"
        return table
    if kind == "parquet":
        return _parquet(path, limits)
    if kind == "excel":
        return _excel(path, limits)
    return _read_bytes(path.read_bytes(), name, limits, truncated)


def _read_zip(path: Path, limits: Limits) -> Table:
    try:
        with zipfile.ZipFile(path) as archive:
            check_archive(archive, limits)
            choices = []
            for info in archive.infolist():
                member = PurePosixPath(info.filename.replace("\\", "/"))
                if info.is_dir() or member.is_absolute() or ".." in member.parts:
                    continue
                if any(part.startswith((".", "__MACOSX")) for part in member.parts):
                    continue
                ending = member.suffix.lower().lstrip(".")
                rank = {
                    "csv": 0,
                    "tsv": 0,
                    "parquet": 1,
                    "jsonl": 2,
                    "arff": 2,
                    "json": 3,
                    "data": 4,
                    "xlsx": 5,
                    "txt": 6,
                }.get(ending)
                if rank is not None and not member.name.lower().startswith(("metadata", "readme")):
                    choices.append((rank, -info.file_size, info))
            pictures = _pictures(archive)
            if not choices and pictures:
                return _image_table(archive, pictures, limits)
            if not choices:
                raise ReadError("The archive has no table or pictures that can be inspected.")
            info = min(choices, key=lambda choice: choice[:2])[2]
            if info.flag_bits & 0x1:
                raise ReadError("The archive is password-protected.")
            with archive.open(info) as stream:
                data, cut = _bounded(stream, limits)
    except (zipfile.BadZipFile, NotImplementedError, OSError, zlib.error, EOFError, RuntimeError) as error:
        raise ReadError("The archive is damaged or uses an unsupported format.") from error
    table = _read_bytes(data, info.filename, limits, cut)
    table.member = PurePosixPath(info.filename).name
    table.reading["member"] = info.filename
    if len(choices) > 1:
        table.warnings.append(
            f"The archive has {len(choices)} data files. Only “{table.member}” was inspected."
        )
        table.complete = False
        table.total_rows = None
    return table


IMAGE_ENDINGS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_IMAGES = 20_000


def _pictures(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    found = []
    for info in archive.infolist():
        member = PurePosixPath(info.filename.replace("\\", "/"))
        hidden = any(part.startswith((".", "__MACOSX")) for part in member.parts)
        if not info.is_dir() and not hidden and member.suffix.lower() in IMAGE_ENDINGS:
            found.append(info)
    return found


def image_size(head: bytes) -> tuple[str, int, int] | None:
    """Type, width and height from the first bytes. The picture itself is never decoded."""
    if head.startswith(b"\x89PNG\r\n\x1a\n") and len(head) >= 24:
        return "png", int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        return "gif", int.from_bytes(head[6:8], "little"), int.from_bytes(head[8:10], "little")
    if head.startswith(b"BM") and len(head) >= 26:
        height = int.from_bytes(head[22:26], "little", signed=True)
        return "bmp", int.from_bytes(head[18:22], "little"), abs(height)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP" and len(head) >= 30:
        kind = head[12:16]
        if kind == b"VP8X":
            return (
                "webp",
                int.from_bytes(head[24:27], "little") + 1,
                int.from_bytes(head[27:30], "little") + 1,
            )
        if kind == b"VP8 ":
            return (
                "webp",
                int.from_bytes(head[26:28], "little") & 0x3FFF,
                int.from_bytes(head[28:30], "little") & 0x3FFF,
            )
        if kind == b"VP8L":
            bits = int.from_bytes(head[21:25], "little")
            return "webp", (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if head.startswith(b"\xff\xd8"):
        place = 2
        while place + 9 <= len(head) and head[place] == 0xFF:
            marker = head[place + 1]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                return (
                    "jpeg",
                    int.from_bytes(head[place + 7 : place + 9], "big"),
                    int.from_bytes(head[place + 5 : place + 7], "big"),
                )
            place += 2 + int.from_bytes(head[place + 2 : place + 4], "big")
    return None


def _image_table(archive: zipfile.ZipFile, pictures: list[zipfile.ZipInfo], limits: Limits) -> Table:
    """One row per picture. Folders often name the class, so they become a column."""
    kept = pictures[: min(MAX_IMAGES, limits.max_rows)]
    rows = []
    for info in kept:
        if info.flag_bits & 0x1:
            raise ReadError("The archive is password-protected.")
        folder = PurePosixPath(info.filename.replace("\\", "/")).parent.name
        try:
            with archive.open(info) as stream:
                size = image_size(stream.read(64 * 1024))
        except (zipfile.BadZipFile, OSError, zlib.error, EOFError):
            size = None
        kind, width, height = size or (None, None, None)
        rows.append((folder or None, kind, width, height, info.file_size, f"{info.CRC:08x}"))
    frame = pd.DataFrame(rows, columns=["folder", "file_type", "width", "height", "bytes", "checksum"])
    warnings = ["This archive holds pictures. Each row below describes one picture, read from its header."]
    if len(kept) < len(pictures):
        warnings.append(f"Only the first {len(kept):,} of {len(pictures):,} pictures were read.")
    complete = len(kept) == len(pictures)
    return Table(frame, "images", complete, len(pictures), warnings=warnings)


def _read_bytes(data: bytes, name: str, limits: Limits, truncated: bool) -> Table:
    kind = sniff(data[: 64 * 1024], name)
    if kind in {"zip", "gzip"}:
        raise ReadError("Nested archives are not opened.")
    if truncated:
        if kind not in {"csv", "jsonl", "arff"}:
            raise ReadError("The file is larger than the inspection limit and cannot be read in part.")
        data = data[: data.rfind(b"\n") + 1] or data
    if kind == "parquet":
        return _parquet(io.BytesIO(data), limits)
    if kind == "excel":
        return _excel(io.BytesIO(data), limits)
    reader = {"csv": _csv, "json": _json, "jsonl": _jsonl, "arff": _arff}[kind]
    table = reader(data, limits)
    if truncated:
        table.complete, table.total_rows = False, None
        table.warnings.append("The file is larger than the inspection limit. Only the first part was read.")
    return table


def _encoding(data: bytes) -> str | None:
    """The encoding `_decode` chooses, or None for UTF-8, which pandas expects."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return "latin-1"
    return "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else None


def _decode(data: bytes) -> tuple[str, list[str]]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace"), []
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(encoding), []
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), ["The text is not UTF-8, so some characters may look wrong."]


def _cap(
    frame: pd.DataFrame, limits: Limits, kind: str, warnings: list[str], total: int | None = None
) -> Table:
    if frame.shape[1] > limits.max_columns:
        raise ReadError(f"The table has more than {limits.max_columns:,} columns.")
    if frame.shape[1] == 0 or len(frame) == 0:
        raise ReadError("The file has no rows to inspect.")
    complete = (total is not None and total <= limits.max_rows) or (
        total is None and len(frame) <= limits.max_rows
    )
    if not complete:
        frame = frame.head(limits.max_rows)
        warnings.append(f"Only the first {limits.max_rows:,} rows were inspected.")
    frame.columns = [str(column) for column in frame.columns]
    known = total if total is not None else len(frame) if complete else None
    return Table(frame, kind, complete, known, warnings=warnings)


def _delimiter(text: str) -> str:
    sample = "\n".join(text[:20_000].splitlines()[:40])
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        first = sample.splitlines()[0] if sample else ""
        return max(",;\t|", key=first.count)


def _is_number(cell: str) -> bool:
    try:
        float(cell)
    except ValueError:
        return False
    return True


def _has_no_header(first: list[str], following: list[list[str]] | None = None) -> bool:
    """True when the first row already holds data, as in many classic ".data" files.

    Column names that are years or running numbers (1960, 1961 ... or 0, 1, 2 ...) are names. In mixed
    tables the rows below decide: a name rarely repeats as a value, and a name above numbers is text.
    """
    cells = [cell.strip() for cell in first]
    numbers = [float(cell) for cell in cells if _is_number(cell)]
    if not numbers and not following:
        return False
    whole = all(value.is_integer() for value in numbers)
    years = bool(numbers) and whole and all(1700 <= value <= 2200 for value in numbers)
    running = whole and len(numbers) > 1 and all(b - a == 1 for a, b in itertools.pairwise(numbers))
    if len(numbers) * 2 >= len(cells):
        return not (years or running)
    rows = [row for row in following or [] if len(row) == len(cells)]
    if len(rows) < 5 or years or running:
        return False
    names = values = 0
    for cell, column in zip(cells, zip(*rows, strict=True), strict=True):
        below = [value.strip() for value in column if value.strip() not in PLACEHOLDERS]
        if not below or not cell:
            continue
        numeric = sum(map(_is_number, below)) > 0.8 * len(below)
        if numeric and not _is_number(cell):
            names += 1
        elif numeric or below.count(cell) >= 2:
            values += 1
    return names == 0 and values * 2 >= len(cells)


def _first_rows(text: str, separator: str, count: int) -> list[list[str]]:
    """The first rows, for finding out whether there is a header. Stray line ends must not stop it."""
    rows: list[list[str]] = []
    try:
        for row in csv.reader(text.splitlines(), delimiter=separator, skipinitialspace=True):
            rows.append(row)
            if len(rows) == count:
                break
    except csv.Error:
        pass  # what was read so far is enough
    return rows


def _extra_columns(header: list[str], text: str, separator: str) -> list[str] | None:
    """Names for files whose rows have one value more than the header.

    R writes row names without a heading. Other programs end every row with a separator. pandas would
    silently use the first column as an index in both cases.
    """
    rows = [row for row in _first_rows(text, separator, 21)[1:] if row]
    if not rows or any(len(row) != len(header) + 1 for row in rows):
        return None
    if all(not row[-1].strip() for row in rows):
        return [*header, "Unnamed: extra"]
    return ["row_name", *header]


def _csv(data: bytes, limits: Limits) -> Table:
    text, warnings = _decode(data)
    lines = text.splitlines()
    if not lines:
        raise ReadError("The file has no rows to inspect.")
    reading: dict[str, Any] = {}
    options: dict[str, Any] = {
        "sep": _delimiter(text),
        "nrows": limits.max_rows + 1,
        "low_memory": False,
        "skipinitialspace": True,
    }
    # World Bank downloads start with a short preamble before the real header.
    if lines[0].startswith('"Data Source"'):
        options["skiprows"] = next(
            (i for i, line in enumerate(lines[:10]) if line.startswith('"Country Name"')), 0
        )
    else:
        start = _first_rows(text, options["sep"], 200)
        first = start[0] if start else []
        if _has_no_header(first, start[1:]):
            options |= {"header": None, "names": [f"column_{i + 1}" for i in range(len(first))]}
            reading["numbered"] = len(first)
            warnings.append("The file has no column names, so the columns were numbered.")
        elif names := _extra_columns(first, text, options["sep"]):
            options |= {"header": 0, "names": names, "index_col": False}
    try:
        frame = pd.read_csv(io.StringIO(text), **options)
    except pd.errors.EmptyDataError:
        raise ReadError("The file has no rows to inspect.") from None
    except (pd.errors.ParserError, ValueError):
        try:
            options["on_bad_lines"] = "skip"
            frame = pd.read_csv(io.StringIO(text), **options)
        except (pd.errors.ParserError, ValueError) as error:
            raise ReadError("The file is not a readable table.") from error
        warnings.append("Rows with the wrong number of values were skipped.")
    empty = [c for c in frame.columns if str(c).startswith("Unnamed:") and frame[c].isna().all()]
    table = _cap(frame.drop(columns=empty), limits, "csv", warnings)
    keep = {key: value for key, value in options.items() if key not in {"nrows", "low_memory"}}
    if keep["sep"] + " " not in text[:20_000]:
        del keep["skipinitialspace"]
    if keep["sep"] == ",":
        del keep["sep"]
    if reading:
        del keep["names"]
    if len(table.frame) > 50_000:
        keep["low_memory"] = False
    if encoding := _encoding(data):
        keep["encoding"] = encoding
    table.reading = reading | {"options": keep, "drop_empty": bool(empty)}
    return table


def _records(items: list[Any], limits: Limits, kind: str) -> Table:
    if not items or not isinstance(items[0], (dict, list)):
        raise ReadError("The JSON file is not a table of records.")
    kept = items[: limits.max_rows + 1]
    frame = pd.json_normalize(kept, max_level=1) if isinstance(items[0], dict) else pd.DataFrame(kept)
    table = _cap(frame, limits, kind, [], total=len(items))
    table.reading["flatten"] = isinstance(items[0], dict) and any(
        isinstance(value, dict) for item in kept[:200] if isinstance(item, dict) for value in item.values()
    )
    return table


def _json(data: bytes, limits: Limits) -> Table:
    try:
        value = json.loads(_decode(data)[0])
    except (ValueError, RecursionError) as error:
        raise ReadError("The JSON file is damaged.") from error
    if isinstance(value, dict):
        nested = [v for v in value.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if nested:
            items = max(nested, key=len)
            table = _records(items, limits, "json")
            table.reading["key"] = next(key for key, held in value.items() if held is items)
            return table
        elif value and all(isinstance(v, (list, dict)) for v in value.values()):
            try:
                return _cap(pd.DataFrame(value), limits, "json", [])
            except ValueError as error:
                raise ReadError("The JSON file is not a table of records.") from error
    if not isinstance(value, list):
        raise ReadError("The JSON file is not a table of records.")
    return _records(value, limits, "json")


def _jsonl(data: bytes, limits: Limits) -> Table:
    items, bad = [], 0
    # Only "\n" separates records. Other line separators are valid inside a JSON string.
    for line in _decode(data)[0].split("\n"):
        if line.strip():
            try:
                items.append(json.loads(line))
            except (ValueError, RecursionError):
                bad += 1
    table = _records(items, limits, "jsonl")
    if bad:
        table.warnings.append(f"{bad:,} unreadable lines were skipped.")
    return table


def _parquet(source: Path | io.BytesIO, limits: Limits) -> Table:
    try:
        file = pq.ParquetFile(source)
        meta = file.metadata
        if meta.num_columns > limits.max_columns:
            raise ReadError(f"The table has more than {limits.max_columns:,} columns.")
        groups = [meta.row_group(i) for i in range(meta.num_row_groups)]
        if sum(group.total_byte_size for group in groups) > limits.max_expanded * 4:
            raise ReadError("The file expands to an unsafe size, so it was not opened.")
        frames, count = [], 0
        for batch in file.iter_batches(batch_size=50_000):
            frames.append(batch.to_pandas())
            count += len(frames[-1])
            if count > limits.max_rows:
                break
    except ReadError:
        raise
    except Exception as error:
        raise ReadError("The Parquet file is damaged.") from error
    if not frames:
        raise ReadError("The file has no rows to inspect.")
    return _cap(pd.concat(frames, ignore_index=True), limits, "parquet", [], total=meta.num_rows)


def _excel(source: Path | io.BytesIO, limits: Limits) -> Table:
    try:
        with zipfile.ZipFile(source) as archive:
            check_archive(archive, limits)
            if any(info.filename.endswith("EncryptedPackage") for info in archive.infolist()):
                raise ReadError("The workbook is password-protected.")
        if isinstance(source, io.BytesIO):
            source.seek(0)
        book = pd.ExcelFile(source, engine="openpyxl")
        frame = book.parse(book.sheet_names[0], nrows=limits.max_rows + 1)
    except ReadError:
        raise
    except Exception as error:
        raise ReadError("The workbook is damaged or not supported.") from error
    warnings = (
        [f"The workbook has {len(book.sheet_names)} sheets. Only the first was inspected."]
        if len(book.sheet_names) > 1
        else []
    )
    return _cap(frame, limits, "excel", warnings)


_ATTRIBUTE = re.compile(r"""@attribute\s+('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|\S+)\s+(.+)""", re.I)


def _arff(data: bytes, limits: Limits) -> Table:
    text, warnings = _decode(data)
    names: list[str] = []
    lines = text.splitlines()
    start = None
    for number, line in enumerate(lines):
        stripped = line.strip()
        if stripped.lower().startswith("@data"):
            start = number + 1
            break
        match = _ATTRIBUTE.match(stripped)
        if match:
            names.append(match[1].strip("'\"").replace("\\'", "'"))
    if start is None or not names:
        raise ReadError("The ARFF file has no data section.")
    body = [line for line in lines[start:] if line.strip() and not line.lstrip().startswith("%")]
    if body and body[0].lstrip().startswith("{"):
        raise ReadError("Sparse ARFF files cannot be inspected.")
    quote = (
        "'"
        if sum(line.count("'") for line in body[:50]) > sum(line.count('"') for line in body[:50])
        else '"'
    )
    try:
        frame = pd.read_csv(
            io.StringIO("\n".join(body)),
            names=names,
            na_values=["?"],
            quotechar=quote,
            escapechar="\\",
            skipinitialspace=True,
            nrows=limits.max_rows + 1,
            low_memory=False,
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as error:
        raise ReadError("The ARFF file is damaged.") from error
    table = _cap(frame, limits, "arff", warnings, total=len(body))
    options: dict[str, Any] = {"skiprows": start, "header": None, "names": names, "na_values": ["?"]}
    options |= {"quotechar": quote, "escapechar": "\\", "skipinitialspace": True}
    if any(line.lstrip().startswith("%") for line in lines[start:]):
        options["comment"] = "%"
    table.reading["options"] = options
    return table
