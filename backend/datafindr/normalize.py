"""Converts provider vocabulary (licences, formats, tasks, dates) into the shared vocabulary."""

import re
from datetime import UTC, datetime
from typing import Any

from .schemas import License, LicenseCategory, Modality, Task

_LICENSES: tuple[tuple[str, str, LicenseCategory], ...] = (
    (r"by[- ]nc[- ]nd", "CC BY-NC-ND", "non_commercial"),
    (r"by[- ]nc[- ]sa", "CC BY-NC-SA", "non_commercial"),
    (r"by[- ]nc", "CC BY-NC", "non_commercial"),
    (r"non[- ]?commercial", "", "non_commercial"),
    (r"by[- ]nd", "CC BY-ND", "restricted"),
    (r"by[- ]sa|share[- ]?alike", "CC BY-SA", "share_alike"),
    (r"cc[- ]?0|cc[- ]zero|publicdomain/zero|zero/1\.0", "CC0", "open"),
    (r"\bcc[- ]by\b|creativecommons\.org/licenses/by/|attribution 4\.0", "CC BY", "attribution"),
    (r"public[- _]?domain|^public$|pddl|us[- ]pd|government[- ]work|usa\.gov", "Public domain", "open"),
    (r"odbl|open database|dbcl|database contents", "ODbL", "share_alike"),
    (r"odc[- ]by|open data commons attribution|opendatacommons\.org/licenses/by", "ODC-By", "attribution"),
    (r"\bmit\b|apache|bsd|\bisc\b|unlicense|wtfpl|\bzlib|cdla-permissive|\bafl\b|academic free", "", "open"),
    (r"[al]gpl|\bmpl\b|\beupl\b|cdla-sharing", "", "share_alike"),
    (r"\bgpl|gnu", "GPL", "share_alike"),
    (r"open government|\bogl\b|world bank|etalab|licence ouverte", "", "attribution"),
    (r"research[- ]only|academic", "", "non_commercial"),
    (r"propriet|all rights reserved|copyright|restricted|authors", "", "restricted"),
)


def parse_license(value: Any) -> License:
    """Classifies a licence label. Unrecognised labels stay "unknown" and keep their wording."""
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("id") or value.get("name") or value.get("title") or value.get("url")
    text = str(value or "").strip()
    if not text or text.lower() in {
        "unknown",
        "other",
        "none",
        "not specified",
        "notspecified",
        "other-at",
        "other-open",
        "other (specified in description)",
    }:
        return License(name=text or None)
    url = text if text.startswith("http") else None
    for pattern, label, category in _LICENSES:
        if re.search(pattern, text.lower()):
            version = re.search(r"(?<!\d)([1-4]\.0)(?!\d)", text)
            name = label or (text if not url else "See licence link")
            if label.startswith("CC BY") and version:
                name = f"{label} {version[1]}"
            return License(name=name, category=category, url=url)
    return License(name="See licence link" if url else text[:80], url=url)


FORMAT_ALIASES = {
    "text/csv": "csv",
    "application/json": "json",
    "application/x-parquet": "parquet",
    "xls": "excel",
    "xlsx": "excel",
    "application/zip": "zip",
    "jsonl": "jsonl",
    "ndjson": "jsonl",
    "tsv": "csv",
    "txt": "text",
    "jpg": "image",
    "jpeg": "image",
    "png": "image",
    "tif": "image",
    "tiff": "image",
    "mp3": "audio",
    "wav": "audio",
    "flac": "audio",
    "mp4": "video",
    "comma separated values file": "csv",
    "excel spreadsheet": "excel",
}
KNOWN_FORMATS = {
    "csv",
    "json",
    "jsonl",
    "parquet",
    "excel",
    "zip",
    "arff",
    "text",
    "image",
    "audio",
    "video",
    "netcdf",
    "hdf5",
    "xml",
    "pdf",
    "geojson",
    "shp",
    "kml",
    "gz",
}


def parse_format(value: str | None) -> str | None:
    text = (value or "").strip().lower().lstrip(".")
    text = FORMAT_ALIASES.get(text, text)
    return text if text in KNOWN_FORMATS else None


def format_from_name(name: str) -> str | None:
    name = name.lower().split("?")[0]
    for ending in (".gz", ".bz2"):
        if name.endswith(ending):
            name = name[: -len(ending)]
    return parse_format(name.rsplit(".", 1)[-1]) if "." in name else None


_TASKS: tuple[tuple[str, Task], ...] = (
    (r"object[- _]detection", "object_detection"),
    (r"segmentation(?! of customers)", "image_segmentation"),
    (r"summari[sz]ation", "summarization"),
    (r"translation", "translation"),
    (
        r"question[- _]answering|reading[- _]comprehension|conversational|multiple[- _]choice",
        "question_answering",
    ),
    (r"token[- _]classification|named[- _]entity", "named_entity_recognition"),
    (r"speech[- _]recognition|speech[- _]to[- _]text", "speech_recognition"),
    (r"text[- _]generation|language[- _]model|fill[- _]mask|text2text", "text_generation"),
    (r"reinforcement[- _]learning|robotics", "reinforcement_learning"),
    (r"recommend|collaborative", "recommendation"),
    (r"anomaly|outlier", "anomaly_detection"),
    (r"cluster", "clustering"),
    (r"forecast|time[- _]series(?!.*(classif|regress))", "forecasting"),
    (r"\bregression", "regression"),
    (r"classification|natural[- _]language[- _]inference|entailment|sentiment", "classification"),
)


def parse_tasks(values: list[str]) -> list[Task]:
    found: list[Task] = []
    for value in values:
        for pattern, task in _TASKS:
            if re.search(pattern, value.lower()):
                if task not in found:
                    found.append(task)
                break
    return found


_MODALITIES: tuple[tuple[str, Modality], ...] = (
    (r"time[- _]?series|sequential|timeseries", "time_series"),
    (r"tabular|multivariate|table\b", "tabular"),
    (r"\b(images?|vision|photo)", "image"),
    (r"\bvideo", "video"),
    (r"\b(audio|speech|sound|music)", "audio"),
    (r"geospatial|spatial|satellite", "geospatial"),
    (r"\bgraph\b", "graph"),
    (r"\b(text|nlp|language|document)", "text"),
)


def parse_modalities(values: list[str]) -> list[Modality]:
    found: list[Modality] = []
    for value in values:
        for pattern, modality in _MODALITIES:
            if re.search(pattern, value.lower()):
                if modality not in found:
                    found.append(modality)
                break
    return found


def parse_doi(value: Any) -> str | None:
    """The bare identifier, whether the source gives a link, a "doi:" prefix or the number itself."""
    match = re.search(r"10\.\d{4,9}/\S+", str(value or ""))
    return match[0].rstrip(".,;)") if match else None


def parse_date(value: Any) -> datetime | None:
    """None for anything that cannot be a real publication date, such as the year 1 or 9999."""
    date = _parse_date(value)
    return date if date and 1600 <= date.year <= datetime.now(UTC).year + 1 else None


def _parse_date(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    if re.fullmatch(r"(1[89]|20)\d{2}(\.0)?", text):
        return datetime(int(text[:4]), 1, 1, tzinfo=UTC)
    if month := re.fullmatch(r"((?:19|20)\d{2})-(0[1-9]|1[0-2])", text):
        return datetime(int(month[1]), int(month[2]), 1, tzinfo=UTC)
    # RFC 2822 style, e.g. "Thu Mar 07 2024"
    match = re.fullmatch(r"\w{3} (\w{3} \d{1,2} \d{4}).*", text)
    try:
        if match:
            return datetime.strptime(match[1], "%b %d %Y").replace(tzinfo=UTC)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        match = re.match(r"((?:19|20)\d{2})[-/](\d{2})[-/](\d{2})", text)
        if not match:
            return None
        try:
            parsed = datetime(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def to_int(value: Any) -> int | None:
    """Whole numbers only; provider strings such as "150.0" are accepted, junk becomes None."""
    if isinstance(value, bool) or value in (None, ""):
        return None
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return int(number) if number >= 0 and number < 1e15 else None
