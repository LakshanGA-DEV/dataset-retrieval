"""Project relevance: how well a dataset's documentation covers the project's subject.

Two deterministic signals are combined, each between 0 and 1:

* concept coverage - weighted share of project concepts found in the title, tags, columns or
  description. A match in the title counts more than one deep in the description.
* lexical match - BM25F-style score of the project's words, saturated to 0..1.

An optional static embedding model adds a third signal. The evidence behind the score is returned
so the interface can show why a dataset matched.
"""

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from ..config import PACKAGE_DIR
from ..schemas import Concept, DatasetRecord, Understanding
from ..text import contains_phrase, content_tokens, stem, tokens
from ..understanding.lexicon import TOPICS

RANKER_VERSION = "hybrid-1.2"
FIELD_WEIGHT = {"title": 1.0, "tags": 0.85, "columns": 0.75, "description": 0.7}
SYNONYM, RELATED, SCATTERED, PARTIAL = 0.92, 0.5, 0.65, 0.3
COVERAGE_SHARE = 0.5
WORD_CURVE = 0.6  # lifts partial word matches, because no document repeats every word of a title
K1, B = 1.2, 0.6
LEAD_WORDS = 60  # the opening of a description says what the dataset is about


@dataclass
class Document:
    title: list[str]
    tags: list[str]
    columns: list[str]
    description: list[str]
    lead: list[str] = field(init=False)
    bag: Counter[str] = field(init=False)

    def __post_init__(self) -> None:
        self.lead = self.description[:LEAD_WORDS]
        self.bag = Counter()
        for words, weight in ((self.title, 3), (self.tags, 2), (self.columns, 1), (self.description, 1)):
            for word in words:
                self.bag[word] += weight

    @property
    def length(self) -> int:
        return sum(self.bag.values())


def document(record: DatasetRecord) -> Document:
    return Document(
        title=tokens(record.name.replace("_", " ").replace("-", " ")),
        tags=tokens(" ".join([*record.tags, record.domain or ""]).replace("-", " ")),
        columns=tokens(" ".join(f.name for f in record.features[:80]).replace("_", " ")),
        description=tokens(record.description)[:400],
    )


@lru_cache
def background() -> tuple[dict[str, float], int, float]:
    """Document frequencies from the bundled catalogue, used so rare words count for more."""
    data = json.loads((PACKAGE_DIR / "data" / "library.json").read_text(encoding="utf-8"))
    counts: Counter[str] = Counter()
    lengths = []
    for entry in data["datasets"]:
        words = tokens(f"{entry['name']} {entry['description']}")
        lengths.append(len(words))
        counts.update(set(words))
    return dict(counts), len(lengths), sum(lengths) / len(lengths)


def idf(word: str) -> float:
    counts, total, _ = background()
    seen = counts.get(word, 0)
    return math.log(1 + (total - seen + 0.5) / (seen + 0.5))


@dataclass
class ConceptMatch:
    concept: str
    score: float
    where: str | None = None
    term: str | None = None


def match_term(phrase: tuple[str, ...], doc: Document) -> tuple[float, str | None]:
    if not phrase:
        return 0.0, None
    for name, words in (
        ("title", doc.title),
        ("tags", doc.tags),
        ("columns", doc.columns),
        ("description", doc.lead),
    ):
        if contains_phrase(words, phrase):
            return FIELD_WEIGHT[name], name
    if contains_phrase(doc.description, phrase):
        return FIELD_WEIGHT["description"] * 0.7, "description"
    if len(phrase) > 1:
        heading = set(doc.title) | set(doc.tags)
        if set(phrase) <= heading:
            return FIELD_WEIGHT["title"] * SCATTERED, "title"
        if set(phrase) <= heading | set(doc.lead):
            return FIELD_WEIGHT["description"] * SCATTERED, "description"
        # Part of a phrase in the title is a weak hint, and only if the word is distinctive.
        hits = [w for w in phrase if w in doc.title and idf(w) > 3]
        if hits:
            return PARTIAL * len(hits) / len(phrase), "title"
    return 0.0, None


_RELATED = {topic.name: topic.related for topic in TOPICS}


def match_concept(concept: Concept, doc: Document) -> ConceptMatch:
    best = ConceptMatch(concept.name, 0.0)
    options = [(concept.name, 1.0)]
    options += [(term, 1.0 if i == 0 else SYNONYM) for i, term in enumerate(concept.terms)]
    options += [(term, RELATED) for term in _RELATED.get(concept.name, ())]
    for term, factor in options:
        score, where = match_term(tuple(tokens(term)), doc)
        if score * factor > best.score:
            best = ConceptMatch(concept.name, score * factor, where, term)
    return best


def lexical(query: list[str], doc: Document) -> float:
    _, _, average = background()
    length = doc.length / (average * 1.3)
    total = reachable = 0.0
    for word in dict.fromkeys(query):
        weight = idf(word)
        reachable += weight
        count = doc.bag.get(word, 0)
        if count:
            total += weight * count * (K1 + 1) / (count + K1 * (1 - B + B * length)) / (K1 + 1)
    return total / reachable if reachable else 0.0


@dataclass
class Relevance:
    score: float
    coverage: float
    lexical: float
    semantic: float | None
    matches: list[ConceptMatch]


def query_words(project: Understanding) -> list[str]:
    words = [w for concept in project.concepts for w in content_tokens(concept.name)]
    words += [stem(w) for w in content_tokens(project.title)]
    return list(dict.fromkeys(words))


def score_relevance(
    project: Understanding, record: DatasetRecord, semantic: float | None = None
) -> Relevance:
    doc = document(record)
    matches = [match_concept(concept, doc) for concept in project.concepts]
    weights = [concept.weight for concept in project.concepts]
    total = sum(weights)
    coverage = sum(m.score * w for m, w in zip(matches, weights, strict=True)) / total if total else 0.0
    # Without its main subject a dataset cannot be a strong match, whatever else it mentions.
    if matches and matches[0].score == 0:
        coverage *= 0.5
    words = lexical(query_words(project), doc)
    score = COVERAGE_SHARE * coverage + (1 - COVERAGE_SHARE) * words**WORD_CURVE
    if semantic is not None:
        score = 0.7 * score + 0.3 * max(0.0, semantic)
    return Relevance(round(min(1.0, score), 4), round(coverage, 4), round(words, 4), semantic, matches)
