"""Open Library Catalogs: real dataset documentation bundled with the app.

Built by scripts/build_library_index.py from the metadata that ships with TensorFlow Datasets,
scikit-learn, statsmodels, vega_datasets, PMLB, torchvision, torchaudio and PyTorch Geometric. It needs
no network, so results stay available when every remote provider is down.
"""

import json
from functools import lru_cache

from ..config import PACKAGE_DIR
from ..intelligence.relevance import document, lexical
from ..normalize import format_from_name, parse_license
from ..schemas import DatasetFile, DatasetRecord, Feature
from ..text import content_tokens, readable_name
from .base import Provider


@lru_cache
def load_library() -> tuple[DatasetRecord, ...]:
    folder = PACKAGE_DIR / "data"
    data = json.loads((folder / "library.json").read_text(encoding="utf-8"))
    updates = json.loads((folder / "library_updates.json").read_text(encoding="utf-8"))
    return tuple(parse(entry, updates.get(entry["id"])) for entry in data["datasets"])


def parse(entry: dict, update: dict | None = None) -> DatasetRecord:
    """``update`` says how the linked copy differs from what its publisher offers today."""
    file = entry.get("file")
    current = (update or {}).get("file")
    kind = format_from_name(file) if file else None
    target = entry.get("target")
    return DatasetRecord(
        provider="library",
        external_id=entry["id"],
        name=readable_name(entry["name"]),
        url=entry["url"],
        description=entry.get("description"),
        publisher=entry["origin"],
        tags=entry.get("tags", []),
        tasks=entry.get("tasks", []),
        modalities=entry.get("modalities", []),
        rows=entry.get("rows"),
        feature_count=entry.get("feature_count"),
        features=[Feature(name=name) for name in entry.get("features", [])]
        + ([Feature(name=target, role="target")] if target else []),
        target=target,
        license=parse_license(entry.get("license")),
        citation=entry.get("citation"),
        has_missing_values=entry.get("has_missing_values"),
        documentation_url=entry["url"],
        formats=[kind] if kind else [],
        files=[
            DatasetFile(name=name, url=url, format=kind)
            for name, url in (
                (file.rsplit("/", 1)[-1] if file else "", file),
                (f"current/{current.rsplit('/', 1)[-1]}" if current else "", current),
            )
            if url
        ],
        notices=[update["note"]] if update else [],
        access="direct" if file else "metadata_only",
        access_note=entry.get("note") or (None if file else f"Load it with the {entry['origin']} package."),
        raw={key: entry[key] for key in ("id", "origin", "call") if key in entry},
    )


@lru_cache
def _documents():
    return tuple(document(record) for record in load_library())


class Library(Provider):
    id = "library"
    label = "Open Library Catalogs"
    homepage = "https://www.tensorflow.org/datasets/catalog/overview"
    docs = "https://github.com/tensorflow/datasets"
    description = (
        "Bundled index of datasets documented by TensorFlow Datasets, PMLB, PyTorch Geometric, torchvision, "
        "torchaudio, scikit-learn, statsmodels and Vega."
    )
    bundled = True
    max_queries = 6

    async def search_one(self, query, limit):
        words = content_tokens(query)
        scored = [(lexical(words, doc), i) for i, doc in enumerate(_documents())]
        hits = sorted((pair for pair in scored if pair[0] > 0.12), key=lambda pair: (-pair[0], pair[1]))
        return [load_library()[i] for _, i in hits[:limit]], len(hits)
