"""Builds a small, varied set of provider queries from the interpreted project."""

import re

from .schemas import SearchQuery, Understanding
from .text import METHOD_STEMS, STOPWORDS, stem
from .understanding.lexicon import TOPICS

MAX_QUERIES = 6


def subject_of(title: str) -> str:
    """The title without method and filler words: what the data itself must be about."""
    words = [
        word
        for word in re.findall(r"[A-Za-z0-9][\w.+#-]*", title)
        if word.lower() not in STOPWORDS and not {word.lower(), stem(word.lower())} & METHOD_STEMS
    ]
    return " ".join(words[:6])


def build_queries(project: Understanding) -> list[SearchQuery]:
    queries: list[SearchQuery] = []
    seen: set[str] = set()

    def add(text: str | None, kind: str) -> None:
        text = " ".join((text or "").lower().split())
        if text and text not in seen and len(queries) < MAX_QUERIES:
            seen.add(text)
            queries.append(SearchQuery(text=text, kind=kind))

    concepts = sorted(project.concepts, key=lambda c: -c.weight)
    main = concepts[0] if concepts else None
    if main:
        add(main.name, "keywords")
    subject = subject_of(project.title)
    if len(subject.split()) <= 5:
        add(subject, "title")
    if main:
        for term in main.terms[1:3]:
            add(term, "synonym")
        if project.geography.value:
            add(f"{main.name} {str(project.geography.value).split(',')[0]}", "entity")
        topic = next((topic for topic in TOPICS if topic.name == main.name), None)
        if topic:
            for term in topic.related[:1]:
                add(term, "related")
    for concept in concepts[1:3]:
        if concept.weight >= 0.8:
            add(concept.name, "keywords")
    if len(project.title.split()) <= 12:
        add(project.title, "title")
    return queries
