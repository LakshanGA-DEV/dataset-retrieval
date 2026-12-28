"""Turns a project title into structured data requirements.

The rule engine always runs and needs no network. When a language model is configured its answer
is validated against the same schema and merged in; anything invalid is discarded and the rule
result stands. Whatever the text does not support is left as "unknown".
"""

import logging
import re
from typing import cast

from ..config import Settings
from ..places import display, find_places
from ..schemas import Attribute, Concept, Confidence, Refinement, SearchRequest, Task, Understanding
from ..text import METHOD_STEMS, RAW_WORD, clean_text, contains_phrase, content_tokens, fold, stem, tokens
from .lexicon import (
    DOMAIN_WORDS,
    EVENT,
    GRANULARITY,
    LOCATED,
    METHOD_PATTERNS,
    MODALITY_PATTERNS,
    PLACES,
    QUANTITY,
    TASK_PATTERNS,
    TOPICS,
    Topic,
)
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
# "Counting cars" looks for things. "Country", "county" and "location" do not.
SPOTTING = (
    r"\b(?:(?:detect|recogni|identif)\w*|screen(?:s|ing)?|spot(?:s|ting)?|count(?:s|ing|er)?|"
    r"locat(?:e|es|ing)|locali[sz]\w*|sort(?:s|ing)?)\b"
)
PREDICTING = r"\b(?:predict|estimat|assess|analy[sz]|scor|optimi[sz]|project(?=ing))\w*"
# Named tasks that always work on written language, whatever the subject is.
WRITTEN = {"named_entity_recognition", "summarization", "translation", "question_answering"}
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
    "time",
    "series",
    "segmentation",
    "anomaly",
    "anomalies",
    "recommendation",
    "monitoring",
    "tool",
    "platform",
    "app",
    "website",
    "scan",
    "scans",
    "signal",
    "signals",
    "recording",
    "recordings",
    "engine",
    "record",
    "records",
    "level",
    "levels",
    "type",
    "types",
}


def _phrase(text: str) -> tuple[str, ...]:
    return tuple(tokens(text))


def _without_methods(text: str) -> tuple[str, str | None, str | None]:
    """The text without method names, and the data type and task those names give away."""
    modality = task = None
    for pattern, kind, goal in METHOD_PATTERNS:
        text, count = re.subn(pattern, " ", text, flags=re.I)
        if count:
            modality, task = modality or kind, task or goal
    return " ".join(text.split()), modality, task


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
        # "Disease prediction" adds nothing to "heart disease": only words about the subject count.
        about = phrase_words - METHOD_STEMS or phrase_words
        if about <= used or any(topic is existing for existing, _, _ in chosen):
            continue
        used |= phrase_words
        chosen.append((topic, trigger, size))
    # "Music recommendation" is about music, so the specific subject comes before a broad one.
    return sorted(chosen, key=lambda item: item[0].broad)


def _named_domain(title: str) -> tuple[str, str] | None:
    """The research area a word of the title belongs to, for subjects that match no specific topic."""
    lowered = fold(title).lower()
    for domain, cues in DOMAIN_WORDS.items():
        if hit := re.search(rf"\b(?:{'|'.join(cues)})\b", lowered):
            return domain, hit[0]
    return None


def rule_based(title: str, description: str | None = None) -> Understanding:
    text = f"{title}. {description or ''}".strip()
    lowered = fold(text).lower()
    subject, method_modality, method_task = _without_methods(re.sub(r"[’']s\b", "", title))
    title_words = tokens(subject)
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
        weight = 1.0 if index == 0 else 0.8
        result.concepts.append(Concept(name=topic.name, terms=terms[:24], weight=weight))
    leftovers = [
        word
        for word in RAW_WORD.findall(subject)
        if word[0].isalpha()
        and len(word) > 1
        and not set(tokens(word)) <= covered
        and content_tokens(word)
        and word.lower() not in DATA_WORDS
        and not {word.lower(), stem(word.lower())} & METHOD_STEMS
    ]
    places = find_places(text, PLACES)
    leftovers = [word for word in leftovers if not find_places(word, PLACES)]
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
    # "Medical chatbot" belongs to medicine: a chatbot only says what is built.
    if (not main or main.broad) and (hit := _named_domain(title)):
        result.domain = Attribute(value=hit[0], confidence="inferred", evidence=f"“{hit[1]}” in the title")

    plain = _without_methods(lowered)[0]
    _infer_task(result, subject.lower(), plain, topics, method_task)
    _infer_modality(result, subject.lower(), lowered, topics, method_modality)

    if places:
        result.geography = Attribute(
            value=", ".join(display(p) for p in places[:3]),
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


def _infer_task(
    result: Understanding,
    title: str,
    text: str,
    topics: list[tuple[Topic, str, int]],
    method_task: str | None,
) -> None:
    """Named task, then the method, then what the title wants to know, then the topic's usual task."""
    named = [
        (task, m[0])
        for source in (title, text)
        for pattern, task in TASK_PATTERNS
        if (m := re.search(pattern, source))
    ]
    usual = next((t.task for t, _, _ in topics if t.task), None)
    topic = next((t.name for t, _, _ in topics if t.task), "")
    implied: list[tuple[str, str]] = []
    if spotting := re.search(SPOTTING, title):
        place = re.search(LOCATED, title)
        image = method_task == "object_detection" or not re.search(r"\bfrom (?:voice|audio|text)\b", title)
        if place and image:
            implied.append(("object_detection", place[0]))
        implied.append(("classification", spotting[0]))
    if predicting := re.search(PREDICTING, title):
        quantity, event = re.search(QUANTITY, title), re.search(EVENT, title)
        # In "stroke risk score" and "price", the last word names what comes out.
        if quantity and event:
            order = [("regression", quantity), ("classification", event)]
            order.sort(key=lambda item: -item[1].start())
            implied += [(task, hit[0]) for task, hit in order]
        elif quantity:
            implied.append(("regression", quantity[0]))
        elif event:
            implied.append(("classification", event[0]))
        elif not usual and predicting[0].startswith("predict"):
            result.alternative_tasks = ["classification", "regression"]

    others: list[str] = []
    # "Crop recommendation" is one subject whose task is not a recommendation system.
    owner = next((t for t, trigger, _ in topics if named and named[0][1] in trigger and not t.broad), None)
    if owner and owner.task and owner.task != named[0][0]:
        result.task = Attribute(
            value=owner.task, confidence="inferred", evidence=f"usual task for {owner.name}"
        )
        others = [task for task, _ in named]
    elif named:
        task, hit = named[0]
        result.task = Attribute(value=task, confidence="stated", evidence=f"“{hit}”")
        others = [other for other, _ in named[1:]]
    elif method_task:
        result.task = Attribute(value=method_task, confidence="inferred", evidence="implied by the method")
        others = [other for other, _ in implied]
    elif usual and not (implied and _overrides(implied[0][0], usual)):
        result.task = Attribute(value=usual, confidence="inferred", evidence=f"usual task for {topic}")
        others = [other for other, _ in implied]
        # A numeric or categorical target is often a free choice, so keep the other option open.
        tabular = next((t.modality for t, _, _ in topics if t.modality), None) == "tabular"
        if (usual == "classification" and tabular) or usual == "forecasting":
            others.append("regression")
        elif usual == "anomaly_detection":
            others.append("classification")
    elif implied:
        task, hit = implied[0]
        result.task = Attribute(value=task, confidence="inferred", evidence=f"“{hit}”")
        others = [other for other, _ in implied[1:]]
        if usual:
            others.append(usual)
    else:
        others = list(result.alternative_tasks)
    result.alternative_tasks = [cast(Task, t) for t in dict.fromkeys(others) if t != result.task.value]


def _overrides(implied: str, usual: str) -> bool:
    """Whether the wording of the title is stronger than what is usual for its topic.

    "Wildfire detection" asks for a class although fire data is mostly used for regression. A price that
    changes over time can be predicted as a number or as a forecast, so there the topic decides.
    """
    if implied == usual:
        return False
    if implied == "regression":
        return usual in {"classification", "clustering"}
    if implied == "object_detection":
        return usual in {"classification", "regression"}
    return usual in {"regression", "forecasting", "clustering"}


def _infer_modality(
    result: Understanding,
    title: str,
    text: str,
    topics: list[tuple[Topic, str, int]],
    method_modality: str | None,
) -> None:
    def set_to(value: str, confidence: Confidence, evidence: str) -> None:
        result.modality = Attribute(value=value, confidence=confidence, evidence=evidence)

    # A second specific subject says little about the kind of data; a broad one, such as medical images, does.
    usual = next(((t, g) for i, (t, g, _) in enumerate(topics) if t.modality and (i == 0 or t.broad)), None)
    for source, label in ((title, "title"), (text, "description")):
        for pattern, modality in MODALITY_PATTERNS:
            match = re.search(pattern, source)
            if not match:
                continue
            # In "scene text detection" the word "text" belongs to the topic, which knows better.
            if usual and usual[0].modality != modality and match[0] in usual[1] and label == "title":
                break
            return set_to(modality, "stated", f"“{match[0]}” in the {label}")
        if method_modality and method_modality != "text":
            return set_to(method_modality, "inferred", "implied by the method")
        if result.task.value in WRITTEN and result.task.confidence == "stated":
            return set_to("text", "inferred", "implied by task")
        if result.task.value == "recommendation":
            return set_to("tabular", "inferred", "recommendations are learned from ratings and purchases")
        if usual:
            return set_to(str(usual[0].modality), "inferred", f"usual data type for {usual[0].name}")
    if method_modality:
        return set_to(method_modality, "inferred", "implied by the method")
    by_task = {
        "object_detection": "image",
        "image_segmentation": "image",
        "summarization": "text",
        "translation": "text",
        "question_answering": "text",
        "text_generation": "text",
        "named_entity_recognition": "text",
        "speech_recognition": "audio",
        "forecasting": "time_series",
        "clustering": "tabular",
        "recommendation": "tabular",
        "regression": "tabular",
    }.get(str(result.task.value))
    if by_task:
        return set_to(by_task, "inferred", "implied by task")
    if re.search(r"\b(?:predict|assess)\w*", title):
        set_to("tabular", "inferred", "predictions are mostly made from tables")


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
