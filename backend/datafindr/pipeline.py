"""The search workflow: understand, query, collect, deduplicate, evaluate, explain, store."""

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import Settings
from .db import Database
from .intelligence.dedupe import group_duplicates
from .intelligence.explain import explain
from .intelligence.gaps import USEFUL, find_gaps
from .intelligence.relevance import RANKER_VERSION, score_relevance
from .intelligence.scoring import SCORING_VERSION, combine, evaluate, normalise_weights
from .intelligence.semantic import similarities
from .models import (
    CollectionItem,
    Dataset,
    DatasetProfile,
    Job,
    ProviderCache,
    ProviderRun,
    Recommendation,
    Search,
    Workspace,
    now,
)
from .providers import ProviderRegistry
from .providers.base import Provider, SearchResult
from .queries import build_queries
from .schemas import DatasetRecord, Evaluation, ProviderRunOut, SearchQuery, SearchRequest, Understanding
from .text import clean_text
from .understanding import understand

log = logging.getLogger(__name__)
Report = Callable[[float, str], None]
KEEP = 60  # recommendations stored per search
MIN_RELEVANCE = 0.12
STRONG = 0.7
ENRICH = 6
DONE = {"success", "partial"}


async def run_search(
    search_id: str, db: Database, registry: ProviderRegistry, settings: Settings, report: Report
) -> None:
    """Safe to run again after a crash: providers that already answered are not asked twice."""
    with db.session() as session:
        search = session.get(Search, search_id)
        if search is None:
            return
        search.status = "running"
        request = SearchRequest.model_validate(search.request)
    report(0.05, "Understanding your project")
    project = await understand(request, settings)
    queries = build_queries(project)
    providers = [p for p in registry.all() if not request.providers or p.id in request.providers]
    with db.session() as session:
        search = session.get(Search, search_id)
        assert search is not None
        search.understanding = project.model_dump(mode="json")
        search.queries = [q.model_dump() for q in queries]
        existing = {
            run.provider: run
            for run in session.scalars(select(ProviderRun).where(ProviderRun.search_id == search_id))
        }
        for provider in providers:
            if provider.id not in existing:
                session.add(ProviderRun(search_id=search_id, provider=provider.id, detail={}))
        finished = {name for name, run in existing.items() if run.status in DONE}

    report(0.15, "Searching dataset sources")
    waiting = [p for p in providers if p.id not in finished]
    done = 0

    async def ask(provider: Provider) -> None:
        nonlocal done
        await _run_provider(provider, queries, project, search_id, db, settings)
        done += 1
        report(0.15 + 0.6 * done / len(waiting), f"{done} of {len(waiting)} sources answered")

    await asyncio.gather(*(ask(provider) for provider in waiting))
    report(0.8, "Removing duplicates and scoring")
    await asyncio.to_thread(_finish, search_id, project, db, registry, settings)


async def _run_provider(
    provider: Provider,
    queries: list[SearchQuery],
    project: Understanding,
    search_id: str,
    db: Database,
    settings: Settings,
) -> None:
    _save_run(db, search_id, provider.id, "running", {})
    started = time.monotonic()
    try:
        result = await provider.search(
            queries, settings.provider_result_limit, settings.provider_search_timeout_seconds
        )
        if result.records and result.status in DONE:
            # Only the most promising records are worth an extra request each.
            result.records.sort(key=lambda r: -score_relevance(project, r).score)
            result.records = await provider.enrich(result.records, ENRICH)
    except Exception:
        log.exception("provider search crashed", extra={"provider": provider.id})
        result = SearchResult(
            status="failed",
            queries_total=len(queries),
            message="The provider's answer could not be processed.",
        )
    elapsed = round((time.monotonic() - started) * 1000)
    log.info(
        "provider finished",
        extra={
            "provider": provider.id,
            "status": result.status,
            "results": len(result.records),
            "latency_ms": elapsed,
        },
    )
    # Saved at once, so another provider's failure or a restart cannot lose these results.
    _save_run(
        db,
        search_id,
        provider.id,
        result.status,
        {
            "queries_ok": result.queries_ok,
            "queries_total": result.queries_total,
            "result_count": len(result.records),
            "reported_total": result.reported_total,
            "latency_ms": elapsed,
            "from_cache": result.from_cache,
            "message": result.message,
            "fetched_at": result.fetched_at.isoformat() if result.fetched_at else None,
        },
        [r.model_dump(mode="json") for r in result.records],
    )


def _save_run(
    db: Database,
    search_id: str,
    provider: str,
    status: str,
    detail: dict[str, Any],
    records: list[Any] | None = None,
) -> None:
    with db.session() as session:
        run = session.scalar(
            select(ProviderRun).where(ProviderRun.search_id == search_id, ProviderRun.provider == provider)
        )
        if run:
            run.status, run.detail = status, detail
            if records is not None:
                run.records = records


def run_out(run: ProviderRun, label: str) -> ProviderRunOut:
    return ProviderRunOut(
        provider=run.provider,
        label=label,
        status=run.status,
        **(run.detail or {}),
    )


# Facts that need an extra request. A plain search answer does not repeat them.
DETAIL_FIELDS = ("rows", "feature_count", "features", "files", "size_bytes", "formats")


def keep_details(record: DatasetRecord, stored: dict[str, Any]) -> DatasetRecord:
    """Carries details over from an earlier visit unless the dataset has changed since."""
    if not stored:
        return record
    before = DatasetRecord.model_validate(stored)
    if before.updated_at != record.updated_at:
        return record
    update = {key: getattr(before, key) for key in DETAIL_FIELDS if not getattr(record, key)}
    if record.access == "unverified" and before.files:
        update["access"] = before.access
    return record.model_copy(update=update)


def upsert_dataset(session: Session, record: DatasetRecord) -> Dataset:
    lookup = select(Dataset).where(
        Dataset.provider == record.provider, Dataset.external_id == record.external_id
    )
    row = session.scalar(lookup)
    if row is None:
        try:
            with session.begin_nested():
                row = Dataset(provider=record.provider, external_id=record.external_id, name="", record={})
                session.add(row)
        except IntegrityError:
            # Another search stored the same dataset at this moment.
            row = session.scalars(lookup).one()
    record = keep_details(record, row.record)
    row.name = record.name[:500]
    row.search_text = " ".join(
        [record.name, clean_text(record.description, 1500) or "", " ".join(record.tags)]
    ).lower()
    row.license_category = record.license.category
    row.modality = record.modalities[0] if record.modalities else None
    row.rows = record.rows
    row.record = record.model_dump(mode="json")
    row.last_fetched_at = now()
    session.flush()
    return row


def _finish(
    search_id: str, project: Understanding, db: Database, registry: ProviderRegistry, settings: Settings
) -> None:
    with db.session() as session:
        search = session.get(Search, search_id)
        assert search is not None
        runs = list(session.scalars(select(ProviderRun).where(ProviderRun.search_id == search_id)))
        records = [DatasetRecord.model_validate(item) for run in runs for item in run.records or []]
        known = (
            {
                (d.provider, d.external_id): d
                for d in session.scalars(
                    select(Dataset).where(Dataset.external_id.in_([r.external_id for r in records]))
                )
            }
            if records
            else {}
        )
        profiles = {key: d.profile for key, d in known.items() if d.profile}
        records = [
            keep_details(r, d.record) if (d := known.get((r.provider, r.external_id))) else r for r in records
        ]
        hashes = [p.sha256 if (p := profiles.get((r.provider, r.external_id))) else None for r in records]

        groups = group_duplicates(records, hashes)
        primaries = [records[group.primary] for group in groups]
        semantic = similarities(project, primaries, settings.embedding_model)
        scored = []
        for index, group in enumerate(groups):
            record = records[group.primary]
            relevance = score_relevance(project, record, semantic[index] if semantic else None)
            if relevance.score < MIN_RELEVANCE:
                continue
            profile = profiles.get((record.provider, record.external_id))
            evaluation = evaluate(
                project, record, relevance, profile.profile if profile else None, search_weights(search)
            )
            scored.append((group, record, evaluation, profile))
        scored.sort(key=lambda item: (-item[2].rank_score, item[1].name.lower(), item[1].provider))

        session.execute(delete(Recommendation).where(Recommendation.search_id == search_id))
        for rank, (group, record, evaluation, profile) in enumerate(scored[:KEEP], start=1):
            row = upsert_dataset(session, record)
            duplicates = [
                {
                    "provider": records[i].provider,
                    "label": registry.label(records[i].provider),
                    "name": records[i].name,
                    "url": records[i].url,
                    "reason": reason,
                }
                for i, reason in group.members
            ]
            session.add(
                Recommendation(
                    search_id=search_id,
                    dataset_id=row.id,
                    rank=rank,
                    overall=evaluation.overall,
                    evaluation=evaluation.model_dump(mode="json"),
                    duplicates=duplicates,
                    explanation=explain(project, record, evaluation, profile.profile if profile else None),
                )
            )
        outs = [run_out(run, registry.label(run.provider)) for run in runs]
        search.insights = _insights(records, groups, scored, outs)
        search.gaps = find_gaps(project, [(r, e) for _, r, e, _ in scored], outs)
        search.scoring_version = f"{SCORING_VERSION}/{RANKER_VERSION}"
        search.status = "completed"
        search.completed_at = now()


def _insights(
    records: list[DatasetRecord], groups: list[Any], scored: list[Any], runs: list[ProviderRunOut]
) -> dict[str, Any]:
    """Counts of what actually happened. Nothing here is estimated."""
    matches = [(r, e) for _, r, e, _ in scored if e.relevance >= USEFUL]
    modalities: dict[str, int] = {}
    providers: dict[str, int] = {}
    for record, _ in matches:
        providers[record.provider] = providers.get(record.provider, 0) + 1
        for modality in record.modalities[:1] or ["not stated"]:
            modalities[modality] = modalities.get(modality, 0) + 1
    return {
        "retrieved": len(records),
        "unique": len(groups),
        "duplicates": len(records) - len(groups),
        "relevant": len(matches),
        "strong": sum(e.overall >= STRONG for _, e in matches),
        "sources_ok": sum(run.status in DONE for run in runs),
        "sources_total": len(runs),
        "downloadable": sum(r.access == "direct" for r, _ in matches),
        "open_license": sum(r.license.category in {"open", "attribution", "share_alike"} for r, _ in matches),
        "average_relevance": round(sum(e.relevance for _, e in matches) / len(matches), 3)
        if matches
        else None,
        "by_modality": modalities,
        "by_provider": providers,
    }


def search_weights(search: Search) -> dict[str, float] | None:
    return (search.request or {}).get("weights")


def reweigh(session: Session, search: Search, weights: dict[str, float] | None) -> None:
    """Orders the stored results by new priorities. The evidence behind each part stays the same."""
    search.request = {**(search.request or {}), "weights": weights}
    share = normalise_weights(weights)
    rows = list(session.scalars(select(Recommendation).where(Recommendation.search_id == search.id)))
    scored = []
    for row in rows:
        evaluation = Evaluation.model_validate(row.evaluation)
        for item in evaluation.dimensions:
            item.weight = round(share[item.key], 4)
        evaluation.overall, evaluation.rank_score, evaluation.evidence = combine(
            evaluation.dimensions, share, evaluation.relevance, evaluation.type_factor
        )
        row.evaluation, row.overall = evaluation.model_dump(mode="json"), evaluation.overall
        scored.append((-evaluation.rank_score, row.rank, row, evaluation))
    for position, (_, _, row, _) in enumerate(sorted(scored, key=lambda item: item[:2]), start=1):
        row.rank = position
    _count_strong(search, [e for _, _, _, e in scored])


def _count_strong(search: Search, evaluations: list[Evaluation]) -> None:
    if search.insights:
        strong = sum(e.overall >= STRONG and e.relevance >= USEFUL for e in evaluations)
        search.insights = {**search.insights, "strong": strong}


def close_runs(session: Session, search_id: str) -> None:
    """Sources that were still waiting when a search stopped did not answer."""
    session.execute(
        update(ProviderRun)
        .where(ProviderRun.search_id == search_id, ProviderRun.status.in_(["pending", "running"]))
        .values(status="cancelled")
    )


def rescore_dataset(session: Session, dataset: Dataset, embedding_model: str | None = None) -> int:
    """After an inspection, refreshes this dataset's scores and the order of affected searches."""
    record = DatasetRecord.model_validate(dataset.record)
    profile = dataset.profile.profile if dataset.profile else None
    rows = list(session.scalars(select(Recommendation).where(Recommendation.dataset_id == dataset.id)))
    for row in rows:
        search = session.get(Search, row.search_id)
        if not search or not search.understanding:
            continue
        project = Understanding.model_validate(search.understanding)
        semantic = similarities(project, [record], embedding_model)
        relevance = score_relevance(project, record, semantic[0] if semantic else None)
        evaluation = evaluate(project, record, relevance, profile, search_weights(search))
        row.evaluation = evaluation.model_dump(mode="json")
        row.overall = evaluation.overall
        row.explanation = explain(project, record, evaluation, profile)
        session.flush()
        ranked = sorted(
            session.scalars(select(Recommendation).where(Recommendation.search_id == row.search_id)),
            key=lambda r: (-r.evaluation["rank_score"], r.rank),
        )
        for position, item in enumerate(ranked, start=1):
            item.rank = position
        _count_strong(search, [Evaluation.model_validate(item.evaluation) for item in ranked])
    return len(rows)


def purge_expired(db: Database, settings: Settings) -> dict[str, int]:
    """Applies the retention policy. Datasets a user saved are always kept."""
    with db.session() as session:

        def count(statement: Any) -> int:
            return cast(CursorResult[Any], session.execute(statement)).rowcount

        searches = count(
            delete(Search).where(Search.created_at < now() - timedelta(days=settings.search_retention_days))
        )
        workspaces = count(
            delete(Workspace).where(
                Workspace.last_seen_at < now() - timedelta(days=settings.workspace_retention_days)
            )
        )
        # Finished jobs carry the title as their label, so they follow the same period.
        jobs = count(
            delete(Job).where(Job.finished_at < now() - timedelta(days=settings.search_retention_days))
        )
        cache = count(delete(ProviderCache).where(ProviderCache.expires_at < now()))
        datasets = count(
            delete(Dataset).where(
                Dataset.last_fetched_at < now() - timedelta(days=settings.search_retention_days),
                Dataset.id.not_in(select(CollectionItem.dataset_id)),
                Dataset.id.not_in(select(Recommendation.dataset_id)),
                Dataset.id.not_in(
                    select(DatasetProfile.dataset_id).where(
                        DatasetProfile.created_at >= now() - timedelta(days=settings.search_retention_days)
                    )
                ),
            )
        )
    return {
        "searches": searches,
        "workspaces": workspaces,
        "jobs": jobs,
        "cache": cache,
        "datasets": datasets,
    }
