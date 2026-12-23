"""Optional semantic similarity from a small static embedding model (Model2Vec).

Disabled unless DATAFINDR_EMBEDDING_MODEL is set and the "semantic" extra is installed. The app
works the same without it; the ranker then uses its two deterministic signals only.
"""

import logging
from functools import lru_cache

from ..schemas import DatasetRecord, Understanding

log = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _load(name: str):
    try:
        from model2vec import StaticModel

        return StaticModel.from_pretrained(name)
    except Exception as error:
        log.warning("embedding model unavailable", extra={"model": name, "reason": type(error).__name__})
        return None


def similarities(
    project: Understanding, records: list[DatasetRecord], model_name: str | None
) -> list[float] | None:
    if not model_name or not records:
        return None
    model = _load(model_name)
    if model is None:
        return None
    import numpy as np

    texts = [f"{project.title}. {', '.join(c.name for c in project.concepts)}"]
    texts += [f"{r.name}. {(r.description or '')[:600]}" for r in records]
    vectors = np.asarray(model.encode(texts), dtype=float)
    norms = np.linalg.norm(vectors, axis=1)
    norms[norms == 0] = 1
    vectors /= norms[:, None]
    return [round(float(value), 4) for value in vectors[1:] @ vectors[0]]
