"""Shared data contracts used between every module and exposed by the API."""

import re
from datetime import datetime
from typing import Annotated, Any, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

Confidence = Literal["stated", "inferred", "unknown"]
Modality = Literal[
    "tabular", "text", "image", "audio", "video", "time_series", "geospatial", "graph", "multimodal"
]
Task = Literal[
    "classification",
    "regression",
    "forecasting",
    "clustering",
    "anomaly_detection",
    "recommendation",
    "object_detection",
    "image_segmentation",
    "text_generation",
    "summarization",
    "translation",
    "question_answering",
    "named_entity_recognition",
    "speech_recognition",
    "reinforcement_learning",
]
Access = Literal["direct", "metadata_only", "auth_required", "restricted", "unverified"]
LicenseCategory = Literal["open", "attribution", "share_alike", "non_commercial", "restricted", "unknown"]


# ---------------------------------------------------------------- project understanding
class Attribute(BaseModel):
    """One interpreted requirement. `unknown` means the project text gave no evidence."""

    value: Any = None
    confidence: Confidence = "unknown"
    evidence: str | None = None


class Concept(BaseModel):
    name: str
    terms: list[str] = Field(default_factory=list, max_length=24)
    weight: float = Field(1.0, ge=0, le=1)


class Understanding(BaseModel):
    title: str
    engine: str = "rules-v1"
    problem_statement: Attribute = Attribute()
    objective: Attribute = Attribute()
    domain: Attribute = Attribute()
    task: Attribute = Attribute()
    alternative_tasks: list[Task] = []
    modality: Attribute = Attribute()
    concepts: list[Concept] = []
    input_features: Attribute = Attribute()
    target: Attribute = Attribute()
    geography: Attribute = Attribute()
    time_period: Attribute = Attribute()
    granularity: Attribute = Attribute()
    min_rows: Attribute = Attribute()
    labels_required: Attribute = Attribute()
    sensitivity: Attribute = Attribute()
    assumptions: list[str] = []
    hint: str | None = None


class Refinement(BaseModel):
    """Optional user corrections. Only the fields that are set replace the interpretation."""

    model_config = ConfigDict(extra="forbid")
    domain: str | None = Field(None, max_length=80)
    task: Task | None = None
    target: str | None = Field(None, max_length=120)
    modality: Modality | None = None
    geography: str | None = Field(None, max_length=120)
    time_period: str | None = Field(None, max_length=60)
    min_rows: int | None = Field(None, ge=1, le=10_000_000_000)
    objective: str | None = Field(None, max_length=500)
    keywords: list[Annotated[str, Field(min_length=2, max_length=60)]] | None = Field(None, max_length=6)


WeightKey = Literal[
    "relevance", "task", "schema", "quality", "sufficiency", "documentation", "freshness", "access"
]
Weights = dict[WeightKey, Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]]


def check_weights(value: Weights | None) -> Weights | None:
    """Completes a partial choice: parts that are left out count for nothing."""
    if value is None:
        return None
    if not any(value.values()):
        raise ValueError("At least one priority must be above zero.")
    return {key: value.get(key, 0.0) for key in get_args(WeightKey)}


def _printable(value: str | None) -> str | None:
    """PostgreSQL cannot store NUL, and control characters never belong in a title."""
    return None if value is None else re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", value)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=300)
    description: str | None = Field(None, max_length=8000)
    refinement: Refinement | None = None
    providers: list[str] | None = Field(None, max_length=12)
    weights: Annotated[Weights | None, AfterValidator(check_weights)] = None

    @field_validator("title", "description", mode="before")
    @classmethod
    def _clean(cls, value: Any) -> Any:
        return _printable(value) if isinstance(value, str) else value

    @field_validator("title")
    @classmethod
    def _has_words(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value):
            raise ValueError("The title needs at least one word.")
        return " ".join(value.split())


class SearchQuery(BaseModel):
    text: str
    kind: Literal["title", "keywords", "synonym", "related", "entity"]


# ---------------------------------------------------------------- normalised dataset
class DatasetFile(BaseModel):
    name: str
    url: str
    size_bytes: int | None = None
    format: str | None = None


class Feature(BaseModel):
    name: str
    type: str | None = None
    description: str | None = None
    role: Literal["feature", "target", "id", "other"] = "feature"


class License(BaseModel):
    name: str | None = None
    category: LicenseCategory = "unknown"
    url: str | None = None


class DatasetRecord(BaseModel):
    """Provider metadata in one shape. A field is None when the provider did not supply it."""

    provider: str
    external_id: str
    name: str
    url: str
    description: str | None = None
    publisher: str | None = None
    domain: str | None = None
    tags: list[str] = []
    tasks: list[Task] = []
    modalities: list[Modality] = []
    formats: list[str] = []
    rows: int | None = None
    feature_count: int | None = None
    features: list[Feature] = []
    target: str | None = None
    license: License = License()
    published_at: datetime | None = None
    updated_at: datetime | None = None
    documentation_url: str | None = None
    citation: str | None = None
    doi: str | None = None
    files: list[DatasetFile] = []
    size_bytes: int | None = None
    access: Access = "unverified"
    access_note: str | None = None
    #: What to know before using this copy, for example that its publisher has corrected it since.
    notices: list[str] = []
    missing_values: int | None = None
    has_missing_values: bool | None = None
    geography: str | None = None
    time_coverage: str | None = None
    popularity: int | None = None
    source_urls: list[str] = []
    raw: dict[str, Any] = {}


# ---------------------------------------------------------------- scoring
class DimensionScore(BaseModel):
    key: str
    label: str
    weight: float
    score: float | None = Field(None, ge=0, le=1)
    evidence_level: float = Field(0, ge=0, le=1)
    reasons: list[str] = []
    missing: list[str] = []
    assumptions: list[str] = []


class Evaluation(BaseModel):
    version: str
    overall: float
    rank_score: float
    evidence: float
    relevance: float
    task_compatibility: float | None
    quality: float | None
    type_factor: float = 1.0  # below 1 when the data type cannot stand in for the one the project needs
    dimensions: list[DimensionScore]


class ProviderRunOut(BaseModel):
    provider: str
    label: str
    status: Literal[
        "pending", "running", "success", "partial", "failed", "unavailable", "not_configured", "cancelled"
    ]
    queries_ok: int = 0
    queries_total: int = 0
    result_count: int = 0
    reported_total: int | None = None
    latency_ms: int | None = None
    from_cache: bool = False
    fetched_at: datetime | None = None
    message: str | None = None
