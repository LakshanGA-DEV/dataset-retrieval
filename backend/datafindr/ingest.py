"""Reads a project title and description from an uploaded document.

The upload is processed in memory and discarded. Neither the file nor its full text is stored; only
the title and description the user then submits are saved with the search.
"""

import csv
import io
import json
import re
import sys
import zipfile

from pydantic import BaseModel

from .sandbox import SandboxError, apply_limits, run_isolated
from .text import clean_text

ALLOWED = {".pdf", ".docx", ".txt", ".md", ".markdown", ".csv"}
MAX_PAGES = 15
MAX_CHARS = 60_000
MAX_DOCX_EXPANDED = 60 * 1024 * 1024
MEMORY = 1024 * 1024 * 1024
SECONDS = 25


class IngestError(Exception):
    """An upload problem with a message that is safe to show to users."""


class Extracted(BaseModel):
    title: str | None = None
    description: str | None = None
    confidence: str = "low"  # high | medium | low
    warnings: list[str] = []
    file_type: str


async def extract_isolated(name: str, data: bytes) -> Extracted:
    """Reads the document in a separate process, so a hostile file cannot slow down or stop the app."""
    if not data:
        raise IngestError("The file is empty.")
    try:
        answer = json.loads(await run_isolated("datafindr.ingest", {"name": name[-200:]}, SECONDS, data))
    except (SandboxError, ValueError) as error:
        if isinstance(error, SandboxError) and error.reason == "timeout":
            raise IngestError("The document took too long to read. Please type the title.") from error
        raise IngestError("The document is damaged and could not be read.") from error
    if message := answer.get("error"):
        raise IngestError(message)
    return Extracted.model_validate(answer)


def main() -> int:
    apply_limits(MEMORY, SECONDS)
    data, out = sys.stdin.buffer.read(), sys.stdout
    sys.stdout = sys.stderr  # libraries must not write into the answer
    try:
        answer = extract(json.loads(sys.argv[1])["name"], data).model_dump()
    except IngestError as error:
        answer = {"error": str(error)}
    except Exception:
        answer = {"error": "The document is damaged and could not be read."}
    out.write(json.dumps(answer))
    return 0


def extract(name: str, data: bytes) -> Extracted:
    ending = "." + name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ending not in ALLOWED:
        raise IngestError("This file type is not supported. Use PDF, DOCX, TXT, Markdown or CSV.")
    if not data:
        raise IngestError("The file is empty.")
    if ending == ".pdf":
        return _pdf(data)
    if ending == ".docx":
        return _docx(data)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16, written by some Windows programs
        data = data.decode("utf-16", errors="replace").encode()
    if data.startswith((b"%PDF", b"PK\x03\x04", b"\x7fELF", b"MZ")) or b"\x00" in data[:4096]:
        raise IngestError("The file's content does not match its name.")
    warnings = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
        warnings.append("The text is not UTF-8, so some characters may be wrong.")
    if ending == ".csv":
        return _csv(text, warnings)
    kind = "markdown" if ending in {".md", ".markdown"} else "text"
    if kind == "markdown":
        heading = re.search(r"^#\s+(.+)$", text, re.M)
        if heading:
            body = text[heading.end() :]
            return _result(heading[1], body[:MAX_CHARS], "high", warnings, kind)
    return _from_lines(text, warnings, kind)


def _result(
    title: str | None, body: str | None, confidence: str, warnings: list[str], kind: str
) -> Extracted:
    title = clean_text(title, 300)
    if not title:
        warnings.append("No title was found. Please type it in.")
        confidence = "low"
    elif confidence != "high":
        warnings.append("Please check the title. It was guessed from the layout.")
    return Extracted(
        title=title, description=_abstract(body), confidence=confidence, warnings=warnings, file_type=kind
    )


def _abstract(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(
        r"\babstract\b[\s:.—-]*(.{80,}?)(?=\n\s*(?:keywords?|index terms|1\.?\s+introduction|"
        r"introduction)\b|\Z)",
        text,
        re.I | re.S,
    )
    return clean_text(match[1] if match else text, 2000)


_LABEL = re.compile(r"^\s*(?:project\s+|research\s+|paper\s+)?(?:title|topic)\s*[:\-–]\s*(.+)$", re.I | re.M)


def _from_lines(text: str, warnings: list[str], kind: str) -> Extracted:
    text = text[:MAX_CHARS]
    labelled = _LABEL.search(text)
    if labelled:
        return _result(labelled[1], text[labelled.end() :], "high", warnings, kind)
    lines = [line.strip() for line in text.splitlines()]
    for index, line in enumerate(lines[:40]):
        words = line.split()
        if (
            3 <= len(words) <= 30
            and not re.match(r"(?i)(page|doi|http|www|vol|issn|arxiv|received)\b", line)
            and sum(c.isalpha() for c in line) > 0.6 * len(line.replace(" ", ""))
        ):
            title = line
            # Titles often wrap: join the next line when this one clearly continues.
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if (
                following
                and len(words) >= 5
                and len(following.split()) <= 10
                and (
                    words[-1].lower() in {"of", "for", "and", "the", "using", "in", "with", "on", "a", "to"}
                    or line.endswith((",", ":", "-"))
                )
            ):
                title = f"{line} {following}"
                index += 1
            return _result(title, "\n".join(lines[index + 1 :]), "medium", warnings, kind)
    return _result(None, text, "low", warnings, kind)


def _csv(text: str, warnings: list[str]) -> Extracted:
    text = text[:MAX_CHARS]
    first = text.split("\n", 1)[0]
    separator = max(",;\t", key=first.count)
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=separator))[:200]
    except csv.Error as error:
        raise IngestError("The CSV file is damaged and could not be read.") from error
    if not rows:
        raise IngestError("The CSV file has no rows.")
    header = [cell.strip().lower() for cell in rows[0]]
    column = next(
        (i for i, h in enumerate(header) if h in {"title", "project title", "project", "topic"}), None
    )
    if column is None or len(rows) < 2 or len(rows[1]) <= column:
        raise IngestError("The CSV needs a “title” column with at least one project.")
    if len(rows) > 2:
        warnings.append("The CSV has several projects. Only the first was used.")
    about = next((i for i, h in enumerate(header) if h in {"description", "abstract", "summary"}), None)
    body = rows[1][about] if about is not None and len(rows[1]) > about else None
    return _result(rows[1][column], body, "high", warnings, "csv")


def _pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise IngestError("The file's content does not match its name.")
    warnings: list[str] = []
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise IngestError("The PDF is password-protected. Remove the password or type the title.")
        pages = len(reader.pages)
        parts, length = [], 0
        for page in reader.pages[:MAX_PAGES]:
            parts.append(page.extract_text() or "")
            length += len(parts[-1])
            if length > MAX_CHARS:
                break
        meta = str(reader.metadata.title or "") if reader.metadata else ""
    except IngestError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError) as error:
        raise IngestError("The PDF is damaged and could not be read.") from error
    text = "\n".join(parts)
    if len(text.strip()) < 20:
        raise IngestError("The PDF has no readable text. It may be a scan. Please type the title.")
    if pages > MAX_PAGES:
        warnings.append(f"Only the first {MAX_PAGES} of {pages} pages were read.")
    if (
        len(meta.split()) >= 3
        and not re.search(r"(?i)untitled|microsoft word|\.(docx?|tex|pdf)\b", meta)
        and re.sub(r"\W+", "", meta.lower())[:25] in re.sub(r"\W+", "", text.lower())
    ):
        return _result(meta, text, "high", warnings, "pdf")
    return _from_lines(text, warnings, "pdf")


def _docx(data: bytes) -> Extracted:
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise IngestError("The document is password-protected or in the old DOC format.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_DOCX_EXPANDED:
                raise IngestError("The document expands to an unsafe size, so it was not opened.")
            if any(
                re.search(rb"<!(DOCTYPE|ENTITY)", archive.read(i)[:4096])
                for i in infos
                if i.filename.endswith(".xml")
            ):
                raise IngestError("The document contains unsupported XML and was not opened.")
        document = Document(io.BytesIO(data))
    except IngestError:
        raise
    except (zipfile.BadZipFile, PackageNotFoundError, KeyError, ValueError) as error:
        raise IngestError("The document is damaged and could not be read.") from error
    paragraphs = [
        (p.style.name if p.style else "", p.text.strip())
        for p in document.paragraphs[:2000]
        if p.text.strip()
    ]
    if not paragraphs:
        raise IngestError("The document has no readable text.")
    for wanted in ("Title", "Heading 1"):
        for index, (style, text) in enumerate(paragraphs[:30]):
            if style == wanted and len(text.split()) >= 2:
                body = "\n".join(t for _, t in paragraphs[index + 1 :])
                return _result(text, body, "high" if wanted == "Title" else "medium", [], "docx")
    return _from_lines("\n".join(t for _, t in paragraphs), [], "docx")


if __name__ == "__main__":
    sys.exit(main())
