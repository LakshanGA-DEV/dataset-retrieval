"""Dataset suitability scoring. Deterministic, explainable and versioned.

Four numbers stay separate:

* project relevance    - does the documentation cover the project's subject?
* task compatibility   - can it support the intended task?
* data quality         - intrinsic quality, only from an actual file inspection
* overall suitability  - weighted combination for this particular project

Rules:
* No language model produces or changes a score.
* Missing evidence gives a dimension no score instead of a low one. The remaining weights are
  renormalised, and the evidence level shows how much was known.
* Sorting uses `rank_score`, which pulls thinly documented datasets toward a neutral 0.5 so a few
  known facts cannot outrank a well-evidenced dataset.
* Suitability says nothing about the accuracy a model would reach.
"""

import math
from datetime import datetime
from typing import Any

from ..models import now
from ..places import mentions_any
from ..schemas import DatasetRecord, DimensionScore, Evaluation, Understanding
from ..text import tokens
from .relevance import Relevance

SCORING_VERSION = "suitability-1.2"
DEFAULT_WEIGHTS: dict[str, float] = {
    "relevance": 0.25,
    "task": 0.20,
    "schema": 0.15,
    "quality": 0.15,
    "sufficiency": 0.10,
    "documentation": 0.05,
    "freshness": 0.05,
    "access": 0.05,
}
LABELS = {
    "relevance": "Project relevance",
    "task": "Task compatibility",
    "schema": "Schema and data type",
    "quality": "Data quality",
    "sufficiency": "Size and sufficiency",
    "documentation": "Documentation",
    "freshness": "Freshness and maintenance",
    "access": "Access and licence",
}
# Below this relevance the overall score is scaled down: a tidy dataset about something else is
# still about something else.
RELEVANCE_GATE = 0.6
# A table cannot stand in for the recordings or pictures a project works with, however well its words
# match. Neighbouring types, such as a table and a time series, are not affected.
WRONG_TYPE = {"stated": 0.6, "inferred": 0.8}
NEUTRAL = 0.5

# Rows at which size stops being a concern, by data type. These are working assumptions, shown to
# the user, not statistical guarantees.
COMFORTABLE_ROWS = {
    "tabular": 10_000,
    "time_series": 2_000,
    "text": 20_000,
    "image": 10_000,
    "audio": 5_000,
    "video": 2_000,
    "graph": 5_000,
    "geospatial": 5_000,
    "multimodal": 10_000,
}

_COMPATIBLE = {
    "classification": {"anomaly_detection"},
    "anomaly_detection": {"classification"},
    "forecasting": {"regression"},
    "regression": {"forecasting"},
    "clustering": {"classification", "regression"},
    "recommendation": {"classification", "regression"},
}
_TASK_MODALITY = {
    "object_detection": {"image", "video"},
    "image_segmentation": {"image", "video"},
    "summarization": {"text"},
    "translation": {"text"},
    "question_answering": {"text", "multimodal"},
    "named_entity_recognition": {"text"},
    "text_generation": {"text"},
    "speech_recognition": {"audio"},
}
_NEAR = {
    frozenset(pair)
    for pair in (
        ("tabular", "time_series"),
        ("tabular", "geospatial"),
        ("image", "video"),
        ("image", "multimodal"),
        ("text", "multimodal"),
        ("image", "geospatial"),
        ("audio", "multimodal"),
        ("video", "multimodal"),
        ("tabular", "graph"),
    )
}
_NUMERIC = {"numeric", "real", "integer", "continuous", "float", "int", "number"}
_NOMINAL = {"nominal", "categorical", "binary", "string", "boolean", "category"}


def normalise_weights(weights: dict[str, float] | None) -> dict[str, float]:
    chosen = {key: float((weights or {}).get(key, value)) for key, value in DEFAULT_WEIGHTS.items()}
    if any(value < 0 or not math.isfinite(value) for value in chosen.values()):
        raise ValueError("Scoring weights must be zero or positive.")
    total = sum(chosen.values())
    if total <= 0:
        raise ValueError("At least one scoring weight must be above zero.")
    return {key: value / total for key, value in chosen.items()}


def _dimension(key: str) -> DimensionScore:
    return DimensionScore(key=key, label=LABELS[key], weight=0)


def _relevance(relevance: Relevance) -> DimensionScore:
    out = _dimension("relevance")
    out.score, out.evidence_level = relevance.score, 1.0
    for match in relevance.matches:
        if match.score > 0:
            out.reasons.append(f"“{match.term}” appears in the {match.where}.")
        else:
            out.reasons.append(f"“{match.concept}” is not mentioned.")
    if relevance.semantic is not None:
        out.reasons.append(f"Semantic similarity to the project text: {relevance.semantic:.2f}.")
    return out


def _task(project: Understanding, record: DatasetRecord, profile: dict[str, Any] | None) -> DimensionScore:
    out = _dimension("task")
    wanted = project.task.value
    if not wanted:
        out.missing.append("The project's task is not known.")
        return out
    label = str(wanted).replace("_", " ")
    if project.task.confidence == "inferred":
        out.assumptions.append(f"The project task was assumed to be {label}.")
    target = next((f for f in record.features if f.role == "target"), None)
    options = {wanted, *project.alternative_tasks}

    if wanted in record.tasks:
        out.score, out.evidence_level = 1.0, 1.0
        out.reasons.append(f"The provider lists {label} as a task.")
    elif options & set(record.tasks):
        other = str(next(iter(options & set(record.tasks)))).replace("_", " ")
        out.score, out.evidence_level = 0.8, 0.9
        out.reasons.append(f"The provider lists {other}, which also fits the project.")
    elif record.tasks:
        listed = ", ".join(t.replace("_", " ") for t in record.tasks[:3])
        near = _COMPATIBLE.get(wanted, set()) & set(record.tasks)
        out.score, out.evidence_level = (0.6, 0.8) if near else (0.25, 0.8)
        out.reasons.append(f"The provider lists {listed}, not {label}.")
    elif target or record.target:
        kind = (target.type or "").lower() if target else ""
        if wanted in {"classification", "anomaly_detection"} and kind in _NUMERIC:
            out.score, out.evidence_level = 0.6, 0.6
            out.reasons.append("There is a numeric target, so classes would have to be derived.")
        elif wanted == "regression" and kind in _NOMINAL:
            out.score, out.evidence_level = 0.35, 0.6
            out.reasons.append("The declared target is categorical, not numeric.")
        else:
            out.score, out.evidence_level = 0.8, 0.6
            out.reasons.append(f"A target column is declared: {record.target or target.name}.")  # type: ignore[union-attr]
    elif wanted == "forecasting" and "time_series" in record.modalities:
        out.score, out.evidence_level = 0.8, 0.6
        out.reasons.append("The data is ordered in time.")
    elif _TASK_MODALITY.get(wanted) and record.modalities:
        fits = _TASK_MODALITY[wanted] & set(record.modalities)
        out.score, out.evidence_level = (0.55, 0.4) if fits else (0.1, 0.7)
        out.reasons.append(f"The data type {'suits' if fits else 'does not suit'} {label}.")
    else:
        out.missing.append("The provider gives no task or target column.")
        goal = _target_column(project, record, profile)
        if goal:
            out.missing.clear()
            out.score, out.evidence_level = 0.75, 0.6
            out.reasons.append(f"Column “{goal}” looks like the target you need.")
    if (
        out.score is not None
        and project.labels_required.value
        and not (target or record.target or record.tasks)
    ):
        out.missing.append("The presence of labels is not confirmed.")
    return out


def _target_column(
    project: Understanding, record: DatasetRecord, profile: dict[str, Any] | None
) -> str | None:
    wanted = set(tokens(str(project.target.value or "")))
    names = [f.name for f in record.features]
    if profile:
        names = [c["name"] for c in profile["columns"]]
    if not wanted:
        return None
    return next((n for n in names if wanted <= set(tokens(n.replace("_", " ")))), None)


def matched_features(project: Understanding, names: list[str]) -> list[str]:
    """Expected inputs that share a distinctive word with one of the columns."""
    columns = [set(tokens(name.replace("_", " "))) for name in names]
    found = []
    for expected in project.input_features.value or []:
        words = set(tokens(expected)) - {"of", "per", "type", "level"}
        if words and any(words & column for column in columns):
            found.append(expected)
    return found


def _schema(project: Understanding, record: DatasetRecord, profile: dict[str, Any] | None) -> DimensionScore:
    out = _dimension("schema")
    parts: list[tuple[float, float]] = []  # (score, share)
    wanted = project.modality.value
    if wanted and record.modalities:
        shown = ", ".join(m.replace("_", " ") for m in record.modalities)
        if wanted in record.modalities:
            parts.append((1.0, 0.6))
            out.reasons.append(f"The data type matches: {shown}.")
        elif any(frozenset((wanted, m)) in _NEAR for m in record.modalities):
            parts.append((0.6, 0.6))
            out.reasons.append(f"The data type is close: {shown}.")
        else:
            parts.append((0.05, 0.6))
            out.reasons.append(f"The data type is {shown}, not {str(wanted).replace('_', ' ')}.")
        if project.modality.confidence == "inferred":
            out.assumptions.append(f"The project was assumed to need {str(wanted).replace('_', ' ')} data.")
    elif not record.modalities:
        out.missing.append("The provider does not state the data type.")
    else:
        out.missing.append("The project's data type is not known.")
    names = [c["name"] for c in profile["columns"]] if profile else [f.name for f in record.features]
    expected = project.input_features.value or []
    if names and expected and wanted in {None, "tabular", "time_series"}:
        found = matched_features(project, names)
        share = len(found) / len(expected)
        # Naming differs between datasets, so a column that is not recognised is weak evidence.
        parts.append((0.4 + 0.6 * min(1.0, share * 1.5), 0.4))
        out.reasons.append(
            f"{len(found)} of {len(expected)} typical inputs recognised by column name"
            + (f": {', '.join(found[:4])}." if found else ".")
        )
    elif not names:
        out.missing.append("Column names are not available.")
    if parts:
        weight = sum(share for _, share in parts)
        out.score = sum(score * share for score, share in parts) / weight
        out.evidence_level = min(1.0, weight)
    return out


def quality_from_profile(profile: dict[str, Any]) -> tuple[float, list[str]]:
    """Intrinsic quality of the inspected rows. The four parts are documented in docs/SCORING.md."""
    rows, columns = profile["rows"], profile["columns"]
    if not rows or not columns:
        return 0.0, ["The file has no usable rows."]
    completeness = 1 - profile["missing_cells"] / (rows * len(columns))
    uniqueness = 1 - profile["duplicate_rows"] / rows
    mixed = [c["name"] for c in columns if "mixed_types" in c["issues"]]
    empty = [c["name"] for c in columns if {"constant", "empty"} & set(c["issues"])]
    validity = 1 - len(mixed) / len(columns)
    informative = 1 - len(empty) / len(columns)
    score = 0.45 * completeness + 0.25 * uniqueness + 0.15 * validity + 0.15 * informative
    reasons = [
        f"{completeness:.1%} of cells have a value.",
        f"{profile['duplicate_rows']:,} duplicate rows ({1 - uniqueness:.1%}).",
    ]
    if mixed:
        reasons.append(f"{len(mixed)} columns mix numbers and text: {', '.join(mixed[:3])}.")
    if empty:
        reasons.append(f"{len(empty)} columns carry no information: {', '.join(empty[:3])}.")
    return max(0.0, min(1.0, score)), reasons


def _quality(record: DatasetRecord, profile: dict[str, Any] | None) -> DimensionScore:
    out = _dimension("quality")
    if profile:
        out.score, out.reasons = quality_from_profile(profile)
        out.evidence_level = 1.0 if profile["level"] == "full" else 0.7
        if profile["level"] == "partial":
            out.assumptions.append("Only part of the data was inspected.")
        return out
    # Provider-reported gaps are worth showing but are not an inspection, so they give no score.
    if record.missing_values is not None:
        out.reasons.append(f"The provider reports {record.missing_values:,} missing values.")
    elif record.has_missing_values is not None:
        out.reasons.append(
            "The provider reports "
            + ("missing values." if record.has_missing_values else "no missing values.")
        )
    out.missing.append("The file has not been inspected, so quality is unknown.")
    return out


def _sufficiency(
    project: Understanding, record: DatasetRecord, profile: dict[str, Any] | None
) -> DimensionScore:
    out = _dimension("sufficiency")
    rows = profile["rows"] if profile and profile["level"] == "full" else record.rows
    parts: list[tuple[float, float]] = []
    if rows is None:
        out.missing.append("The number of records is not published.")
    else:
        modality = project.modality.value or next(iter(record.modalities), "tabular")
        if project.min_rows.value:
            wanted = int(project.min_rows.value)
            share = min(1.0, rows / wanted)
            out.reasons.append(f"{rows:,} records against the {wanted:,} you asked for.")
        else:
            wanted = COMFORTABLE_ROWS.get(str(modality), 10_000)
            share = min(1.0, math.log10(max(rows, 1)) / math.log10(wanted))
            out.reasons.append(f"{rows:,} records.")
            out.assumptions.append(f"About {wanted:,} records was assumed comfortable for this data type.")
        parts.append((share, 0.7))
        columns = record.feature_count or len(record.features)
        if columns and rows / columns < 10:
            parts.append((0.2, 0.2))
            out.reasons.append(f"Only {rows / columns:.1f} records per column.")
    place = project.geography
    if place.confidence == "stated" and place.value:
        text = " ".join(filter(None, [record.name, record.description, record.geography]))
        if mentions_any(text, str(place.value)):
            parts.append((1.0, 0.3))
            out.reasons.append(f"Covers {place.value}.")
        elif record.geography and "worldwide" in record.geography.lower():
            parts.append((0.6, 0.2))
            out.reasons.append("Covers countries worldwide, so check the level of detail.")
        elif record.geography:
            parts.append((0.1, 0.3))
            out.reasons.append(f"Covers {record.geography}, not {place.value}.")
        else:
            out.missing.append(f"Coverage of {place.value} is not confirmed.")
    if project.time_period.confidence == "stated" and not record.time_coverage:
        out.missing.append("The time period covered is not published.")
    if parts:
        weight = sum(share for _, share in parts)
        out.score = sum(score * share for score, share in parts) / weight
        out.evidence_level = min(1.0, weight + 0.3 if rows is not None else weight)
    return out


def _documentation(record: DatasetRecord) -> DimensionScore:
    out = _dimension("documentation")
    length = len(record.description or "")
    checks = [
        (
            "a substantial description" if length >= 300 else "a short description",
            0.3 if length >= 300 else 0.15 if length >= 60 else 0,
            0.3,
        ),
        (
            "documented columns",
            0.25 if any(f.description for f in record.features) else 0.15 if record.features else 0,
            0.25,
        ),
        ("a stated licence", 0.15 if record.license.name else 0, 0.15),
        ("a citation or DOI", 0.15 if record.citation or record.doi else 0, 0.15),
        ("a named publisher", 0.1 if record.publisher else 0, 0.1),
        ("tags", 0.05 if record.tags else 0, 0.05),
    ]
    out.score = round(sum(value for _, value, _ in checks), 4)
    out.evidence_level = 1.0
    present = [label for label, value, _ in checks if value]
    out.reasons.append(f"Has {', '.join(present)}." if present else "No documentation was found.")
    out.missing += [
        f"No {label.removeprefix('a ').removeprefix('substantial ').removeprefix('short ')}."
        for label, value, _ in checks
        if not value
    ]
    return out


def _freshness(project: Understanding, record: DatasetRecord, today: datetime) -> DimensionScore:
    out = _dimension("freshness")
    date = record.updated_at or record.published_at
    if not date:
        out.missing.append("No publication or update date is given.")
        return out
    years = max(0.0, (today - date).days / 365.25)
    timely = project.task.value == "forecasting" or project.modality.value == "time_series"
    half_life, floor = (3, 0.0) if timely else (10, 0.4)
    out.score = max(floor, 0.5 ** (years / half_life))
    out.evidence_level = 1.0 if record.updated_at else 0.7
    verb = "Updated" if record.updated_at else "Published"
    out.reasons.append(f"{verb} in {date:%B %Y}." if record.updated_at else f"{verb} in {date:%Y}.")
    if not timely:
        out.assumptions.append("Age counts little because this topic is not time-critical.")
    return out


_ACCESS = {
    "direct": (1.0, "Can be downloaded directly."),
    "auth_required": (0.7, "Needs a free account or accepted terms."),
    "metadata_only": (0.4, "Only metadata is available; the files are on the source site."),
    "restricted": (0.1, "Access is restricted."),
}
_LICENSE = {"open": 1.0, "attribution": 1.0, "share_alike": 0.8, "non_commercial": 0.6, "restricted": 0.2}


def _access(record: DatasetRecord) -> DimensionScore:
    out = _dimension("access")
    parts = []
    if record.access in _ACCESS:
        score, reason = _ACCESS[record.access]
        parts.append(score)
        out.reasons.append(reason)
    else:
        out.missing.append("The download link has not been checked.")
    if record.license.category in _LICENSE:
        parts.append(_LICENSE[record.license.category])
        out.reasons.append(f"Licence: {record.license.name}.")
    else:
        out.missing.append(
            f"Licence “{record.license.name}” is not recognised."
            if record.license.name
            else "No licence is stated."
        )
    if parts:
        out.score, out.evidence_level = sum(parts) / len(parts), len(parts) / 2
    return out


def evaluate(
    project: Understanding,
    record: DatasetRecord,
    relevance: Relevance,
    profile: dict[str, Any] | None = None,
    weights: dict[str, float] | None = None,
    today: datetime | None = None,
) -> Evaluation:
    dimensions = [
        _relevance(relevance),
        _task(project, record, profile),
        _schema(project, record, profile),
        _quality(record, profile),
        _sufficiency(project, record, profile),
        _documentation(record),
        _freshness(project, record, today or now()),
        _access(record),
    ]
    share = normalise_weights(weights)
    for item in dimensions:
        item.weight = round(share[item.key], 4)
        if item.score is not None:
            item.score = round(max(0.0, min(1.0, item.score)), 4)
    overall, rank, evidence = combine(dimensions, share, relevance.score, _type_factor(project, record))
    by_key = {item.key: item for item in dimensions}
    return Evaluation(
        version=SCORING_VERSION,
        overall=overall,
        rank_score=rank,
        evidence=evidence,
        relevance=relevance.score,
        task_compatibility=by_key["task"].score,
        quality=by_key["quality"].score,
        type_factor=_type_factor(project, record),
        dimensions=dimensions,
    )


def _type_factor(project: Understanding, record: DatasetRecord) -> float:
    wanted = project.modality.value
    if not wanted or not record.modalities or wanted in record.modalities:
        return 1.0
    if any(frozenset((wanted, kind)) in _NEAR for kind in record.modalities):
        return 1.0
    return WRONG_TYPE.get(project.modality.confidence, 1.0)


def combine(
    dimensions: list[DimensionScore], share: dict[str, float], relevance: float, type_factor: float = 1.0
) -> tuple[float, float, float]:
    """Overall suitability, ranking score and evidence level, each between 0 and 1."""
    known = [d for d in dimensions if d.score is not None]
    known_weight = sum(share[d.key] for d in known)
    weighted = sum(share[d.key] * (d.score or 0) for d in known)
    mean = weighted / known_weight if known_weight else 0.0
    evidence = sum(share[d.key] * d.evidence_level for d in known)
    gate = min(1.0, relevance / RELEVANCE_GATE) * type_factor
    overall = mean * gate
    rank = (mean * evidence + NEUTRAL * (1 - evidence)) * gate
    return round(overall, 4), round(rank, 4), round(evidence, 4)
