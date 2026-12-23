"""Turns a project title into structured data requirements.

The rule engine always runs and needs no network. When a language model is configured its answer
is validated against the same schema and merged in; anything invalid is discarded and the rule
result stands. Whatever the text does not support is left as "unknown".
"""

import logging
import re
from typing import cast

from ..config import Settings
from ..places import display
from ..schemas import Attribute, Concept, Refinement, SearchRequest, Task, Understanding
from ..text import METHOD_STEMS, RAW_WORD, clean_text, contains_phrase, content_tokens, fold, stem, tokens
from .lexicon import DOMAIN_WORDS, GRANULARITY, MODALITY_PATTERNS, PLACES, TASK_PATTERNS, TOPICS, Topic
from .llm import interpret_with_llm

log = logging.getLogger(__name__)

SUPERVISED = {
    "classification",
    "regression",
    "object_detection",
    "image_segmentation",
    "named_entity_recognition",
    "translation",
    "summarization",
    "speech_recognition",
    "question_answering",
}
# Words that name the kind of data, not its subject.
DATA_WORDS = {
    "image",
    "images",
    "text",
    "texts",
    "video",
    "videos",
    "audio",
    "tabular",
    "photos",
    "real-time",
    "time-series",
    "monitoring",
    "tool",
    "platform",
    "app",
    "website",
}


def _phrase(text: str) -> tuple[str, ...]:
    return tuple(tokens(text))


_TRIGGERS = [(topic, trigger, _phrase(trigger)) for topic in TOPICS for trigger in topic.triggers]


def _match_topics(words: list[str]) -> list[tuple[Topic, str, int]]:
    """Topics whose trigger phrase appears, longest phrase first, without overlapping words."""
    found = []
    for topic, trigger, phrase in _TRIGGERS:
        if contains_phrase(words, phrase):
            found.append((topic, trigger, len(phrase), words.index(phrase[0])))
    found.sort(key=lambda item: (-item[2], item[3]))
    used: set[str] = set()
    chosen: list[tuple[Topic, str, int]] = []
    for topic, trigger, size, _ in found:
        phrase_words = set(_phrase(trigger))
        if phrase_words <= used or any(topic is existing for existing, _, _ in chosen):
            continue
        used |= phrase_words
        chosen.append((topic, trigger, size))
    return chosen


def rule_based(title: str, description: str | None = None) -> Understanding:
    text = f"{title}. {description or ''}".strip()
    lowered = fold(text).lower()
    title_words = tokens(title)
    topics = _match_topics(title_words)
    from_description = False
    if not topics and description:
        topics = _match_topics(tokens(description))[:2]
        from_description = bool(topics)
    result = Understanding(title=title)
    result.problem_statement = Attribute(
        value=clean_text(description, 600) or title,
        confidence="stated",
        evidence="project description" if description else "project title",
    )

    # Concepts: matched topics first, then remaining subject words nobody planned for.
    covered: set[str] = set()
    for index, (topic, trigger, _) in enumerate(topics[:3]):
        covered |= {
            word
            for phrase in topic.triggers
            if contains_phrase(title_words, _phrase(phrase))
            for word in _phrase(phrase)
        }
        terms = list(dict.fromkeys([trigger, topic.name, *topic.synonyms]))
        result.concepts.append(Concept(name=topic.name, terms=terms[:24], weight=1.0 if index == 0 else 0.8))
    leftovers = [
        word
        for word in RAW_WORD.findall(title)
        if word[0].isalpha()
        and not set(tokens(word)) <= covered
        and content_tokens(word)
        and word.lower() not in DATA_WORDS
        and not {word.lower(), stem(word.lower())} & METHOD_STEMS
    ]
    places = [place for place in PLACES if re.search(rf"\b{re.escape(place)}\b", lowered)]
    place_words = {word for place in places for word in place.split()}
    leftovers = [word for word in leftovers if fold(word).lower() not in place_words]
    if topics:
        for word in leftovers[:4]:
            result.concepts.append(Concept(name=word.lower(), terms=[word.lower()], weight=0.5))
    elif leftovers:
        phrase_text = " ".join(word.lower() for word in leftovers[:4])
        if len(leftovers) > 1:
            result.concepts.append(Concept(name=phrase_text, terms=[phrase_text], weight=1.0))
        for word in leftovers[:5]:
            result.concepts.append(Concept(name=word.lower(), terms=[word.lower()], weight=0.8))
    elif not result.concepts:
        result.concepts.append(Concept(name=title.lower(), terms=[title.lower()], weight=1.0))

    main = topics[0][0] if topics else None
    trigger = topics[0][1] if topics else ""
    where = "description" if from_description else "title"
    if main:
        result.domain = Attribute(
            value=main.domain, confidence="inferred", evidence=f"“{trigger}” in the {where}"
        )
        if main.features:
            result.input_features = Attribute(
                value=list(main.features), confidence="inferred", evidence=f"typical inputs for {main.name}"
            )
        if main.targets:
            result.target = Attribute(
                value=main.targets[0], confidence="inferred", evidence=f"typical target for {main.name}"
            )
        if main.sensitive:
            result.sensitivity = Attribute(
                value=main.sensitive, confidence="inferred", evidence=f"topic: {main.name}"
            )
    else:
        for domain, cues in DOMAIN_WORDS.items():
            hit = next((cue for cue in cues if re.search(rf"\b{cue}\b", lowered)), None)
            if hit:
                result.domain = Attribute(
                    value=domain, confidence="inferred", evidence=f"“{hit}” in the text"
                )
                break

    _infer_task(result, title.lower(), lowered, main)
    _infer_modality(result, title.lower(), lowered, main)

    if places:
        result.geography = Attribute(
            value=", ".join(list(dict.fromkeys(display(p) for p in places))[:3]),
            confidence="stated",
            evidence="place named in the text",
        )
    period = re.search(r"\b((?:19|20)\d{2})\s*(?:-|–|to|and)\s*((?:19|20)\d{2})\b", text)
    single = re.search(r"\b(?:since|from|after|in)\s+((?:19|20)\d{2})\b", lowered)
    if period:
        result.time_period = Attribute(
            value=f"{period[1]}–{period[2]}", confidence="stated", evidence=period[0]
        )
    elif single:
        result.time_period = Attribute(value=single[1], confidence="stated", evidence=single[0])
    size = re.search(
        r"\b(?:at least|minimum(?: of)?|more than|over)\s+([\d,]+)\s*(k|m|thousand|"
        r"million)?\b(?:\s+[a-z-]+){0,2}?\s*(?:rows|records|samples|images|examples|instances)\b",
        lowered,
    )
    if size and size[1].strip(","):
        factor = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get(size[2] or "", 1)
        result.min_rows = Attribute(
            value=int(int(size[1].replace(",", "")) * factor), confidence="stated", evidence=size[0]
        )
    for pattern, label in GRANULARITY:
        match = re.search(pattern, lowered)
        if match:
            result.granularity = Attribute(value=label, confidence="stated", evidence=match[0])
            break
    return finalise(result)


def _infer_task(result: Understanding, title: str, text: str, main: Topic | None) -> None:
    explicit = [
        (task, m[0])
        for source in (title, text)
        for pattern, task, sure in TASK_PATTERNS
        if sure and (m := re.search(pattern, source))
    ]
    implied = [
        (task, m[0]) for pattern, task, sure in TASK_PATTERNS if not sure and (m := re.search(pattern, title))
    ]
    if explicit:
        task, hit = explicit[0]
        result.task = Attribute(value=task, confidence="stated", evidence=f"“{hit}”")
        others: list[str] = [other for other, _ in explicit[1:]]
    elif main and main.task:
        result.task = Attribute(
            value=main.task, confidence="inferred", evidence=f"usual task for {main.name}"
        )
        others = [task for task, _ in implied]
        # A numeric or categorical target is often a free choice, so keep the other option open.
        if (main.task == "classification" and main.modality == "tabular") or main.task == "forecasting":
            others.append("regression")
        elif main.task == "anomaly_detection":
            others.append("classification")
    elif implied:
        task, hit = implied[0]
        result.task = Attribute(value=task, confidence="inferred", evidence=f"“{hit}”")
        others = [other for other, _ in implied[1:]]
    else:
        others = []
    result.alternative_tasks = [cast(Task, t) for t in dict.fromkeys(others) if t != result.task.value]


def _infer_modality(result: Understanding, title: str, text: str, main: Topic | None) -> None:
    for source, label in ((title, "title"), (text, "description")):
        for pattern, modality in MODALITY_PATTERNS:
            match = re.search(pattern, source)
            if match:
                result.modality = Attribute(
                    value=modality, confidence="stated", evidence=f"“{match[0]}” in the {label}"
                )
                return
        if main and main.modality:
            result.modality = Attribute(
                value=main.modality, confidence="inferred", evidence=f"usual data type for {main.name}"
            )
            return
    vision = {"object_detection", "image_segmentation"}
    language = {
        "summarization",
        "translation",
        "question_answering",
        "text_generation",
        "named_entity_recognition",
    }
    if result.task.value in vision:
        result.modality = Attribute(value="image", confidence="inferred", evidence="implied by task")
    elif result.task.value in language:
        result.modality = Attribute(value="text", confidence="inferred", evidence="implied by task")
    elif result.task.value == "speech_recognition":
        result.modality = Attribute(value="audio", confidence="inferred", evidence="implied by task")


def finalise(result: Understanding) -> Understanding:
    """Derived attributes and the plain-language list of assumptions."""
    if result.task.value in SUPERVISED:
        result.labels_required = Attribute(value=True, confidence="inferred", evidence="supervised task")
    elif result.task.value in {"clustering", "text_generation"}:
        result.labels_required = Attribute(
            value=False, confidence="inferred", evidence="task does not need labels"
        )
    if result.objective.confidence == "unknown" and result.task.value:
        subject = result.concepts[0].name if result.concepts else result.title
        task = str(result.task.value).replace("_", " ")
        result.objective = Attribute(
            value=f"{task.capitalize()} for {subject}", confidence="inferred", evidence="task and main topic"
        )
    assumptions = []
    for label, attribute in (
        ("domain", result.domain),
        ("task", result.task),
        ("data type", result.modality),
        ("target", result.target),
    ):
        if attribute.confidence == "inferred":
            value = str(attribute.value).replace("_", " ")
            assumptions.append(f"Assumed {label}: {value} ({attribute.evidence}).")
        elif attribute.confidence == "unknown":
            assumptions.append(f"The {label} is not clear from the text, so it was not used.")
    result.assumptions = assumptions
    letters = [ch for ch in " ".join(c.name for c in result.concepts) if ch.isalpha()]
    foreign = sum(ch > "\u024f" for ch in letters) > len(letters) / 2
    result.hint = (
        "Most sources describe their data in English. Add English keywords under Refine to find more."
        if foreign
        else None
    )
    return result


def concepts_from(keywords: list[str]) -> list[Concept]:
    """Search subjects chosen by the user. Known topics still bring their synonyms."""
    out: list[Concept] = []
    for keyword in dict.fromkeys(" ".join(word.lower().split()) for word in keywords):
        topic = next((t for t, _, _ in _match_topics(tokens(keyword))), None)
        same = topic and any(_phrase(keyword) == _phrase(trigger) for trigger in topic.triggers)
        terms = [keyword, *(topic.synonyms if topic and same else ())]
        out.append(
            Concept(name=keyword, terms=list(dict.fromkeys(terms))[:24], weight=1.0 if not out else 0.8)
        )
    return out


def apply_refinement(result: Understanding, change: Refinement | None) -> Understanding:
    if not change:
        return result
    for field in (
        "domain",
        "task",
        "target",
        "modality",
        "geography",
        "time_period",
        "min_rows",
        "objective",
    ):
        value = getattr(change, field)
        if value not in (None, ""):
            setattr(result, field, Attribute(value=value, confidence="stated", evidence="set by you"))
    if change.keywords:
        result.concepts = concepts_from(change.keywords)
        result.engine = f"{result.engine} + your keywords"
        if not change.objective:
            result.objective = Attribute()
    if change.task:
        result.alternative_tasks = []
        result.labels_required = Attribute()
    return finalise(result)


async def understand(request: SearchRequest, settings: Settings) -> Understanding:
    result = rule_based(request.title, request.description)
    if settings.llm_enabled:
        enriched = await interpret_with_llm(request, result, settings)
        if enriched:
            result = finalise(enriched)
    return apply_refinement(result, request.refinement)
