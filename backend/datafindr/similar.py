"""Other datasets about the same thing, taken from the ones that searches have already found."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .intelligence.relevance import idf
from .models import Dataset
from .text import content_tokens

POOL = 250
SHOWN = 4
ENOUGH = 0.16


def _words(row: Dataset) -> dict[str, float]:
    """Distinctive words with their weight. The name says more about the subject than the text."""
    found = {word: idf(word) for word in content_tokens((row.record or {}).get("description"))[:120]}
    for word in content_tokens(row.name.replace("_", " ").replace("-", " ")):
        found[word] = 2.5 * idf(word)
    return {word: weight for word, weight in found.items() if weight > 1.5}


def similar_datasets(session: Session, dataset: Dataset, exclude: set[str] = frozenset()) -> list[Dataset]:  # type: ignore[assignment]
    mine = _words(dataset)
    if not mine:
        return []
    raw = [word for word in dataset.search_text.replace("_", " ").split() if word.isalpha() and len(word) > 3]
    weights = {word: mine[stem[0]] for word in raw if (stem := content_tokens(word)) and stem[0] in mine}
    rare = sorted(weights, key=lambda word: (-weights[word], word))[:8]
    if not rare:
        return []
    pool = session.scalars(
        select(Dataset)
        .where(
            Dataset.id != dataset.id,
            or_(*(Dataset.search_text.contains(word, autoescape=True) for word in rare)),
        )
        .order_by(Dataset.last_fetched_at.desc())
        .limit(POOL)
    )
    scored = []
    for row in pool:
        if (row.record or {}).get("url") in exclude:
            continue
        theirs = _words(row)
        shared = sum(min(mine[word], theirs[word]) for word in mine.keys() & theirs.keys())
        total = sum(max(mine.get(w, 0), theirs.get(w, 0)) for w in mine.keys() | theirs.keys())
        # A short description cannot share many words, so the smaller of the two sets the scale as well.
        smaller = min(sum(mine.values()), sum(theirs.values())) or 1
        score = 0.5 * shared / total + 0.5 * shared / smaller
        if row.modality and row.modality == dataset.modality:
            score *= 1.15
        if score >= ENOUGH:
            scored.append((-score, row.name.lower(), row.id, row))
    return [row for *_, row in sorted(scored, key=lambda item: item[:3])[:SHOWN]]
