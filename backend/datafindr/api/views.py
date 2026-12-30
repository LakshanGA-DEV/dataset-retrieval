"""Turns database rows into the JSON the interface uses."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..intelligence.explain import target_balance, target_column
from ..models import (
    Collection,
    CollectionItem,
    Dataset,
    DatasetProfile,
    Job,
    ProviderRun,
    Recommendation,
    Search,
)
from ..pipeline import run_out
from ..providers import ProviderRegistry
from ..schemas import Understanding

SUMMARY_FIELDS = (
    "provider",
    "external_id",
    "name",
    "url",
    "description",
    "publisher",
    "domain",
    "tags",
    "tasks",
    "modalities",
    "formats",
    "rows",
    "feature_count",
    "target",
    "license",
    "published_at",
    "updated_at",
    "access",
    "access_note",
    "notices",
    "size_bytes",
    "geography",
    "time_coverage",
    "popularity",
    "missing_values",
    "doi",
)


def dataset_summary(
    row: Dataset,
    registry: ProviderRegistry,
    saved: set[str] = frozenset(),  # type: ignore[assignment]
) -> dict[str, Any]:
    record = row.record
    profile = row.profile
    out = {key: record.get(key) for key in SUMMARY_FIELDS}
    out |= {
        "id": row.id,
        "provider_label": registry.label(row.provider),
        "last_fetched_at": row.last_fetched_at,
        "saved": row.id in saved,
        "inspection": profile.level if profile else "metadata_only",
    }
    if profile:
        verified = profile.profile.get("verified_rows")
        out["verified_rows"] = verified
        out["rows"] = out["rows"] if verified is None else verified
        out["feature_count"] = profile.profile["column_count"]
    return out


def dataset_detail(row: Dataset, registry: ProviderRegistry, saved: set[str]) -> dict[str, Any]:
    record = row.record
    return (
        dataset_summary(row, registry, saved)
        | {
            key: record.get(key)
            for key in (
                "features",
                "files",
                "documentation_url",
                "citation",
                "source_urls",
                "raw",
                "has_missing_values",
            )
        }
        | {"provider_rows": record.get("rows"), "first_seen_at": row.first_seen_at}
    )


def profile_view(
    profile: DatasetProfile | None, project: Understanding | None = None, declared: str | None = None
) -> dict[str, Any] | None:
    if not profile:
        return None
    return profile.profile | {
        "file_name": profile.file_name,
        "file_url": profile.file_url,
        "sha256": profile.sha256,
        "inspected_at": profile.created_at,
        "balance": target_balance(project, profile.profile, declared),
        "target_column": target_column(project, profile.profile, declared),
    }


def job_view(job: Job | None) -> dict[str, Any] | None:
    if not job:
        return None
    return {
        key: getattr(job, key)
        for key in (
            "id",
            "kind",
            "subject_id",
            "label",
            "status",
            "progress",
            "stage",
            "error",
            "attempts",
            "created_at",
            "finished_at",
            "seen",
        )
    }


def latest_job(session: Session, kind: str, subject_id: str) -> Job | None:
    return session.scalar(
        select(Job)
        .where(Job.kind == kind, Job.subject_id == subject_id)
        .order_by(Job.created_at.desc())
        .limit(1)
    )


def search_view(session: Session, search: Search, registry: ProviderRegistry) -> dict[str, Any]:
    order = {provider.id: i for i, provider in enumerate(registry.all())}
    runs = sorted(
        session.scalars(select(ProviderRun).where(ProviderRun.search_id == search.id)),
        key=lambda run: order.get(run.provider, 99),
    )
    return {
        "id": search.id,
        "parent_id": search.parent_id,
        "title": search.title,
        "status": search.status,
        "request": search.request,
        "understanding": search.understanding,
        "queries": search.queries or [],
        "insights": search.insights,
        "gaps": search.gaps,
        "scoring_version": search.scoring_version,
        "demo": search.demo,
        "created_at": search.created_at,
        "completed_at": search.completed_at,
        "providers": [run_out(run, registry.label(run.provider)).model_dump() for run in runs],
        "job": job_view(latest_job(session, "search", search.id)),
    }


def search_results(
    session: Session, search_id: str, registry: ProviderRegistry, saved: set[str]
) -> list[dict[str, Any]]:
    rows = session.execute(
        select(Recommendation, Dataset)
        .join(Dataset, Dataset.id == Recommendation.dataset_id)
        .where(Recommendation.search_id == search_id)
        .order_by(Recommendation.rank)
    ).all()
    return [
        {
            "rank": rec.rank,
            "evaluation": rec.evaluation,
            "explanation": rec.explanation,
            "duplicates": rec.duplicates,
            "dataset": dataset_summary(dataset, registry, saved),
        }
        for rec, dataset in rows
    ]


def saved_ids(session: Session, workspace_id: str | None) -> set[str]:
    if not workspace_id:
        return set()
    return set(
        session.scalars(
            select(CollectionItem.dataset_id)
            .join(Collection, Collection.id == CollectionItem.collection_id)
            .where(Collection.workspace_id == workspace_id)
        )
    )


def collection_view(row: Collection, registry: ProviderRegistry, saved: set[str]) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "created_at": row.created_at,
        "items": [
            {
                "note": item.note,
                "added_at": item.added_at,
                "search_id": item.search_id,
                "dataset": dataset_summary(item.dataset, registry, saved),
            }
            for item in row.items
        ],
    }


def comparison(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Comparison rows. Values nobody published stay None and are shown as such."""

    def score(item: dict[str, Any], key: str) -> str | None:
        evaluation = item["evaluation"]
        value = evaluation.get(key) if evaluation else None
        return None if value is None else f"{value:.0%}"

    def number(value: Any) -> str | None:
        return None if value is None else f"{value:,}"

    def words(value: list[str] | None) -> str | None:
        return ", ".join(v.replace("_", " ") for v in value) if value else None

    def first(item: dict[str, Any], key: str) -> str | None:
        return (
            (item["explanation"] or {}).get(key, [None])[0] if (item["explanation"] or {}).get(key) else None
        )

    spec: list[tuple[str, Any]] = [
        ("Overall suitability", lambda i: score(i, "overall")),
        ("Project relevance", lambda i: score(i, "relevance")),
        ("Task compatibility", lambda i: score(i, "task_compatibility")),
        ("Data quality (inspected)", lambda i: score(i, "quality")),
        ("Evidence level", lambda i: score(i, "evidence")),
        ("Records", lambda i: number(i["dataset"]["rows"])),
        ("Features", lambda i: number(i["dataset"]["feature_count"])),
        ("Target", lambda i: i["dataset"]["target"]),
        ("Data type", lambda i: words(i["dataset"]["modalities"])),
        ("Formats", lambda i: words(i["dataset"]["formats"])),
        ("Licence", lambda i: i["dataset"]["license"]["name"]),
        ("Access", lambda i: i["dataset"]["access"].replace("_", " ")),
        ("Updated", lambda i: (i["dataset"]["updated_at"] or "")[:10] or None),
        ("Inspection", lambda i: i["dataset"]["inspection"].replace("_", " ")),
        ("Main limitation", lambda i: first(i, "limitations")),
    ]
    return [{"label": label, "values": [get(item) for item in items]} for label, get in spec]
