"""HTTP API. Handlers stay thin: validation and access checks here, logic in the modules."""

import json
import re
import sys
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import __version__, reports
from ..ingest import Extracted, IngestError, extract_isolated
from ..inspection import InspectionError, inspect_upload, inspectable_files
from ..intelligence.combine import analyse_all
from ..intelligence.explain import preprocessing, target_balance, target_column
from ..intelligence.scoring import DEFAULT_WEIGHTS, SCORING_VERSION, matched_features, quality_from_profile
from ..jobs import ACTIVE
from ..models import (
    Collection,
    CollectionItem,
    Dataset,
    DatasetProfile,
    Job,
    Recommendation,
    Search,
    Workspace,
    now,
)
from ..notebook import file_notebook, starter_notebook
from ..pipeline import reweigh
from ..queries import build_queries
from ..schemas import DatasetRecord, Refinement, SearchRequest, Understanding, Weights, check_weights
from ..similar import similar_datasets
from ..snippets import loading_code
from ..understanding import understand
from . import views
from .deps import COOKIE, App, Heavy, KnownWorkspace, MaybeWorkspace, OwnWorkspace

router = APIRouter(prefix="/api")
Ident = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Facet = Annotated[str | None, Query(pattern=r"^[a-z_]{1,30}$")]
SearchText = Annotated[str, Query(max_length=100), AfterValidator(lambda text: text.replace("\x00", " "))]
NOT_FOUND = "This item does not exist or belongs to another workspace."


def own_search(session: Session, search_id: str, workspace_id: str | None) -> Search:
    search = session.get(Search, search_id)
    if not search or not workspace_id or search.workspace_id != workspace_id:
        raise HTTPException(404, NOT_FOUND)
    return search


def get_dataset(session: Session, dataset_id: str) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(404, "This dataset is not in the index.")
    return dataset


# ---------------------------------------------------------------- service
@router.get("/health", tags=["service"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/ready", tags=["service"])
def ready(app: App) -> dict[str, str]:
    with app.db.session() as session:
        session.execute(text("SELECT 1"))
    return {"status": "ready"}


@router.get("/config", tags=["service"])
def config(app: App) -> dict[str, Any]:
    s = app.settings
    return {
        "version": __version__,
        "demo": s.demo_mode,
        "scoring_version": SCORING_VERSION,
        "weights": DEFAULT_WEIGHTS,
        "engine": s.llm_model if s.llm_enabled else "rules-v1",
        "semantic_model": s.embedding_model,
        "max_upload_bytes": s.max_upload_bytes,
        "max_inspect_bytes": s.inspect_max_download_bytes,
        "search_retention_days": s.search_retention_days,
    }


@router.get("/providers", tags=["service"])
def providers(app: App) -> list[dict[str, Any]]:
    return app.registry.status()


@router.get("/status", tags=["service"])
def status(app: App) -> dict[str, Any]:
    """Operational view: jobs, durations and memory. Holds no user content."""
    since = now() - timedelta(hours=24)
    with app.db.session() as session:
        jobs = session.execute(
            select(Job.kind, Job.status, func.count())
            .where(Job.created_at >= since)
            .group_by(Job.kind, Job.status)
        ).all()
        done = session.execute(
            select(Job.kind, Job.started_at, Job.finished_at).where(
                Job.status == "completed", Job.finished_at >= since
            )
        ).all()
    durations: dict[str, list[float]] = {}
    for kind, started, finished in done:
        if started and finished:
            durations.setdefault(kind, []).append((finished - started).total_seconds())
    return {
        "jobs_24h": [{"kind": k, "status": st, "count": n} for k, st, n in jobs],
        "duration_seconds": {
            k: {"count": len(v), "median": sorted(v)[len(v) // 2], "max": max(v)}
            for k, v in durations.items()
        },
        "max_memory_mb": _memory_mb(),
        "providers": {p["id"]: p["health"] for p in app.registry.status() if p["health"]},
    }


def _memory_mb() -> float | None:
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


# ---------------------------------------------------------------- project input
@router.post("/understand", tags=["search"], dependencies=[Heavy])
async def preview(body: SearchRequest, app: App) -> dict[str, Any]:
    """Interprets a project without searching."""
    project = await understand(body, app.settings)
    return {"understanding": project, "queries": build_queries(project)}


@router.post("/documents", tags=["search"], dependencies=[Heavy])
async def read_document(file: UploadFile, app: App) -> Extracted:
    """Extracts a title and description. The file is discarded after this request."""
    limit = app.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {limit // (1024 * 1024)} MB.")
    try:
        return await extract_isolated(file.filename or "", data)
    except IngestError as error:
        raise HTTPException(422, str(error)) from error


@router.post("/check", tags=["datasets"], dependencies=[Heavy])
async def check_file(
    file: UploadFile, app: App, title: Annotated[str, Form(max_length=300)] = ""
) -> dict[str, Any]:
    """Inspects a table the caller already has. Nothing about it is stored."""
    limit = app.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {limit // (1024 * 1024)} MB.")
    try:
        result = await inspect_upload(file.filename or "file", data, app.settings)
    except InspectionError as error:
        raise HTTPException(422, str(error)) from error
    wanted = " ".join(title.split())
    project = None
    if len(wanted) >= 3 and any(ch.isalpha() for ch in wanted):
        project = await understand(SearchRequest(title=wanted), app.settings)
    score, reasons = quality_from_profile(result.profile)
    return {
        "notebook": file_notebook(result.file.name, project, result.profile),
        "profile": result.profile
        | {
            "file_name": result.file.name,
            "file_url": "",
            "sha256": result.sha256,
            "inspected_at": now(),
            "balance": target_balance(project, result.profile),
            "target_column": target_column(project, result.profile),
        },
        "quality": round(score, 4),
        "reasons": reasons,
        "preprocessing": preprocessing(project, result.profile),
        "expected": (project.input_features.value or []) if project else [],
        "recognised": matched_features(project, [c["name"] for c in result.profile["columns"]])
        if project
        else [],
    }


# ---------------------------------------------------------------- searches
def _create(app: App, workspace_id: str, body: SearchRequest, parent: str | None = None) -> dict[str, Any]:
    unknown = set(body.providers or []) - {p.id for p in app.registry.all()}
    if unknown:
        raise HTTPException(422, f"Unknown source: {', '.join(sorted(unknown))}.")
    with app.db.session() as session:
        search = Search(
            workspace_id=workspace_id,
            parent_id=parent,
            title=body.title,
            request=body.model_dump(mode="json"),
            demo=app.settings.demo_mode,
        )
        session.add(search)
        session.flush()
        search_id = search.id
    app.jobs.enqueue("search", search_id, workspace_id, body.title)
    with app.db.session() as session:
        return views.search_view(session, session.get_one(Search, search_id), app.registry)


@router.post("/searches", status_code=202, tags=["search"], dependencies=[Heavy])
async def create_search(body: SearchRequest, app: App, workspace: OwnWorkspace) -> dict[str, Any]:
    return _create(app, workspace, body)


@router.get("/searches", tags=["search"])
def list_searches(
    app: App,
    workspace: MaybeWorkspace,
    q: SearchText = "",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    if not workspace:
        return {"total": 0, "items": []}
    where = [Search.workspace_id == workspace]
    if q.strip():
        where.append(Search.title.icontains(q.strip(), autoescape=True))
    with app.db.session() as session:
        total = session.scalar(select(func.count()).select_from(Search).where(*where)) or 0
        rows = session.scalars(
            select(Search)
            .where(*where)
            .order_by(Search.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        ).all()
        best: dict[str, dict[str, Any]] = {}
        for rec, name in session.execute(
            select(Recommendation, Dataset.name)
            .join(Dataset)
            .where(Recommendation.search_id.in_([r.id for r in rows]), Recommendation.rank <= 3)
            .order_by(Recommendation.rank)
        ):
            best.setdefault(rec.search_id, {"names": [], "score": rec.overall})["names"].append(name)
        return {
            "total": total,
            "items": [
                {
                    "id": r.id,
                    "title": r.title,
                    "status": r.status,
                    "demo": r.demo,
                    "created_at": r.created_at,
                    "parent_id": r.parent_id,
                    "relevant": (r.insights or {}).get("relevant"),
                    "sources_ok": (r.insights or {}).get("sources_ok"),
                    "sources_total": (r.insights or {}).get("sources_total"),
                    "domain": ((r.understanding or {}).get("domain") or {}).get("value"),
                    "outcome": (r.gaps or {}).get("headline"),
                    "top": best.get(r.id, {}).get("names", []),
                    "top_score": best.get(r.id, {}).get("score"),
                }
                for r in rows
            ],
        }


@router.get("/searches/{search_id}", tags=["search"])
def read_search(search_id: Ident, app: App, workspace: MaybeWorkspace) -> dict[str, Any]:
    with app.db.session() as session:
        return views.search_view(session, own_search(session, search_id, workspace), app.registry)


@router.get("/searches/{search_id}/results", tags=["search"])
def read_results(search_id: Ident, app: App, workspace: MaybeWorkspace) -> list[dict[str, Any]]:
    with app.db.session() as session:
        own_search(session, search_id, workspace)
        return views.search_results(session, search_id, app.registry, views.saved_ids(session, workspace))


@router.post("/searches/{search_id}/refine", status_code=202, tags=["search"], dependencies=[Heavy])
async def refine(search_id: Ident, body: Refinement, app: App, workspace: KnownWorkspace) -> dict[str, Any]:
    """Starts a linked search with corrected requirements. Cached provider answers are reused."""
    with app.db.session() as session:
        search = own_search(session, search_id, workspace)
        request = SearchRequest.model_validate(search.request)
    before = request.refinement.model_dump(exclude_none=True) if request.refinement else {}
    request.refinement = Refinement(**(before | body.model_dump(exclude_none=True)))
    return _create(app, workspace, request, parent=search_id)


@router.post("/searches/{search_id}/retry", status_code=202, tags=["search"], dependencies=[Heavy])
async def retry(search_id: Ident, app: App, workspace: KnownWorkspace) -> dict[str, Any]:
    """Asks the sources that failed again. Successful answers are kept."""
    with app.db.session() as session:
        search = own_search(session, search_id, workspace)
        job = views.latest_job(session, "search", search_id)
        if not job or job.status not in ACTIVE:
            search.status = "queued"  # a search that is still running keeps its status
        title = search.title
    for provider in app.registry.all():
        provider.http.breaker.allow_trial()
    app.jobs.enqueue("search", search_id, workspace, title)
    with app.db.session() as session:
        return views.search_view(session, session.get_one(Search, search_id), app.registry)


class WeightsBody(BaseModel):
    """`null` restores the standard weights."""

    model_config = ConfigDict(extra="forbid")
    weights: Annotated[Weights | None, AfterValidator(check_weights)]


@router.put("/searches/{search_id}/weights", tags=["search"])
def set_weights(
    search_id: Ident, body: WeightsBody, app: App, workspace: KnownWorkspace
) -> list[dict[str, Any]]:
    """Reorders the results by the caller's priorities. No source is asked again."""
    with app.db.session() as session:
        search = own_search(session, search_id, workspace)
        if search.status != "completed":
            raise HTTPException(409, "The search is not finished yet.")
        reweigh(session, search, dict(body.weights) if body.weights else None)  # type: ignore[arg-type]
        session.flush()
        return views.search_results(session, search_id, app.registry, views.saved_ids(session, workspace))


@router.post("/searches/{search_id}/cancel", tags=["search"])
async def cancel_search(search_id: Ident, app: App, workspace: KnownWorkspace) -> dict[str, bool]:
    with app.db.session() as session:
        search = own_search(session, search_id, workspace)
        job = views.latest_job(session, "search", search_id)
        job_id = job.id if job else None
    cancelled = bool(job_id and app.jobs.cancel(job_id))
    if cancelled:
        with app.db.session() as session:
            search = own_search(session, search_id, workspace)
            search.status = "cancelled"
    return {"cancelled": cancelled}


@router.delete("/searches/{search_id}", status_code=204, tags=["search"])
async def delete_search(search_id: Ident, app: App, workspace: KnownWorkspace) -> None:
    with app.db.session() as session:
        own_search(session, search_id, workspace)
        job = views.latest_job(session, "search", search_id)
        job_id = job.id if job else None
    if job_id:
        app.jobs.cancel(job_id)
    with app.db.session() as session:
        session.execute(delete(Job).where(Job.kind == "search", Job.subject_id == search_id))
        session.execute(delete(Search).where(Search.id == search_id))


def _attachment(body: str, name: str, kind: str) -> Response:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "report"
    types = {
        "md": "text/markdown",
        "csv": "text/csv",
        "json": "application/json",
        "bib": "application/x-bibtex",
        "ipynb": "application/x-ipynb+json",
    }
    return Response(
        body,
        media_type=f"{types[kind]}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="datafindr-{slug}.{kind}"'},
    )


@router.get("/searches/{search_id}/report", tags=["reports"])
def search_report(
    search_id: Ident, app: App, workspace: MaybeWorkspace, format: Literal["md", "csv", "json"] = "md"
) -> Response:
    with app.db.session() as session:
        search = views.search_view(session, own_search(session, search_id, workspace), app.registry)
        results = views.search_results(session, search_id, app.registry, set())
    if format == "csv":
        return _attachment(reports.results_csv(results), search["title"], "csv")
    if format == "json":
        body = json.dumps({"search": search, "results": results, "note": reports.NOTE}, default=str, indent=2)
        return _attachment(body, search["title"], "json")
    return _attachment(reports.search_markdown(search, results), search["title"], "md")


# ---------------------------------------------------------------- datasets
@router.get("/datasets", tags=["datasets"])
def list_datasets(
    app: App,
    workspace: MaybeWorkspace,
    q: SearchText = "",
    provider: Facet = None,
    modality: Facet = None,
    license: Facet = None,
    inspected: bool = False,
    sort: Literal["recent", "name", "rows"] = "recent",
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    size: Annotated[int, Query(ge=1, le=60)] = 24,
) -> dict[str, Any]:
    """Everything discovered so far by any search on this server. Provider metadata is public."""
    where: list[Any] = []
    for word in q.lower().split()[:6]:
        where.append(Dataset.search_text.contains(word, autoescape=True))
    if provider:
        where.append(Dataset.provider == provider)
    if modality:
        where.append(Dataset.modality == modality)
    if license:
        where.append(Dataset.license_category == license)
    if inspected:
        where.append(Dataset.id.in_(select(DatasetProfile.dataset_id)))
    order = {
        "recent": Dataset.last_fetched_at.desc(),
        "name": func.lower(Dataset.name),
        "rows": Dataset.rows.desc().nulls_last(),
    }[sort]
    with app.db.session() as session:
        total = session.scalar(select(func.count()).select_from(Dataset).where(*where)) or 0
        rows = session.scalars(
            select(Dataset).where(*where).order_by(order, Dataset.id).offset((page - 1) * size).limit(size)
        ).all()
        saved = views.saved_ids(session, workspace)
        return {
            "total": total,
            "page": page,
            "size": size,
            "items": [views.dataset_summary(r, app.registry, saved) for r in rows],
            "facets": _facets(session),
        }


def _facets(session: Session) -> dict[str, Any]:
    def group(column: Any) -> dict[str, int]:
        return {
            str(key or "not_stated"): count
            for key, count in session.execute(select(column, func.count()).group_by(column)).all()
        }

    return {
        "provider": group(Dataset.provider),
        "modality": group(Dataset.modality),
        "license": group(Dataset.license_category),
        "total": session.scalar(select(func.count()).select_from(Dataset)) or 0,
        "inspected": session.scalar(select(func.count()).select_from(DatasetProfile)) or 0,
    }


def _context(
    session: Session, dataset: Dataset, search_id: str | None, workspace: str | None
) -> tuple[Recommendation | None, Search | None]:
    """Scores exist only for a search the caller owns."""
    if not search_id or not workspace:
        return None, None
    search = session.get(Search, search_id)
    if not search or search.workspace_id != workspace:
        return None, None
    return session.scalar(
        select(Recommendation).where(
            Recommendation.search_id == search_id, Recommendation.dataset_id == dataset.id
        )
    ), search


def _detail(
    session: Session, app: App, dataset: Dataset, search_id: str | None, workspace: str | None
) -> dict[str, Any]:
    rec, search = _context(session, dataset, search_id, workspace)
    project = Understanding.model_validate(search.understanding) if search and search.understanding else None
    record = DatasetRecord.model_validate(dataset.record)
    saved = views.saved_ids(session, workspace)
    return {
        "dataset": views.dataset_detail(dataset, app.registry, saved),
        "profile": views.profile_view(dataset.profile, project, dataset.record.get("target")),
        "evaluation": rec.evaluation if rec else None,
        "explanation": rec.explanation if rec else None,
        "duplicates": rec.duplicates if rec else [],
        "rank": rec.rank if rec else None,
        "search": {"id": search.id, "title": search.title} if search and rec else None,
        "job": views.job_view(views.latest_job(session, "inspect", dataset.id)),
        "loading_code": loading_code(record, views.profile_view(dataset.profile)),
        "inspectable": _inspectable(record, app),
    }


def _inspectable(record: DatasetRecord, app: App) -> list[dict[str, Any]]:
    try:
        files = inspectable_files(record, app.settings)
    except InspectionError:
        return []
    return [{"name": f.name, "url": f.url, "size_bytes": f.size_bytes} for f in files[:50]]


class InspectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str | None = Field(None, max_length=2000)


@router.get("/datasets/{dataset_id}", tags=["datasets"])
def read_dataset(
    dataset_id: Ident, app: App, workspace: MaybeWorkspace, search_id: Ident | None = None
) -> dict[str, Any]:
    with app.db.session() as session:
        row = get_dataset(session, dataset_id)
        detail = _detail(session, app, row, search_id, workspace)
        copies = {copy["url"] for copy in detail["duplicates"] or []}
        detail["similar"] = [
            {
                "id": other.id,
                "name": other.name,
                "provider": other.provider,
                "provider_label": app.registry.label(other.provider),
                "rows": other.rows,
                "modality": other.modality,
            }
            for other in similar_datasets(session, row, copies)
        ]
        return detail


@router.post("/datasets/{dataset_id}/inspect", status_code=202, tags=["datasets"], dependencies=[Heavy])
async def inspect(
    dataset_id: Ident, app: App, workspace: OwnWorkspace, body: InspectBody | None = None
) -> dict[str, Any]:
    """Inspects the most promising file, or the listed file whose address is given."""
    wanted = body.url if body else None
    with app.db.session() as session:
        row = get_dataset(session, dataset_id)
        name = row.name
        if wanted and wanted not in {f["url"] for f in row.record.get("files") or []}:
            raise HTTPException(422, "This dataset does not list that file.")
    job = app.jobs.enqueue("inspect", dataset_id, workspace, name, {"url": wanted} if wanted else None)
    return views.job_view(job) or {}


@router.get("/datasets/{dataset_id}/report", tags=["reports"])
def dataset_report(dataset_id: Ident, app: App, format: Literal["md", "bib"] = "md") -> Response:
    with app.db.session() as session:
        item = _detail(session, app, get_dataset(session, dataset_id), None, None)
    if format == "bib":
        return _attachment(reports.bibtex(item["dataset"]), item["dataset"]["name"], "bib")
    return _attachment(reports.dataset_markdown(item), item["dataset"]["name"], "md")


@router.get("/datasets/{dataset_id}/notebook", tags=["reports"])
def dataset_notebook(
    dataset_id: Ident, app: App, workspace: MaybeWorkspace, search_id: Ident | None = None
) -> Response:
    """A Jupyter notebook that loads the dataset and compares a first model with a trivial baseline."""
    with app.db.session() as session:
        row = get_dataset(session, dataset_id)
        rec, search = _context(session, row, search_id, workspace)
        project = Understanding.model_validate(search.understanding) if search and rec else None
        book = starter_notebook(
            DatasetRecord.model_validate(row.record),
            app.registry.label(row.provider),
            project,
            views.profile_view(row.profile),
            (rec.explanation or {}).get("models") if rec else None,
        )
        name = row.name
    if book is None:
        raise HTTPException(404, "No loading code is known for this dataset, so there is no notebook.")
    return _attachment(book, name, "ipynb")


@router.get("/jobs/{job_id}", tags=["jobs"])
def read_job(job_id: Ident, app: App) -> dict[str, Any]:
    with app.db.session() as session:
        job = session.get(Job, job_id)
        if not job:
            raise HTTPException(404, NOT_FOUND)
        # Inspections are shared by everyone who asked for the same dataset, so hide other details.
        return {
            k: v
            for k, v in (views.job_view(job) or {}).items()
            if k in {"id", "kind", "status", "progress", "stage", "error"}
        }


@router.post("/jobs/{job_id}/cancel", tags=["jobs"])
async def cancel_job(job_id: Ident, app: App, workspace: KnownWorkspace) -> dict[str, bool]:
    with app.db.session() as session:
        job = session.get(Job, job_id)
        if not job or job.workspace_id != workspace:
            raise HTTPException(404, NOT_FOUND)
    return {"cancelled": app.jobs.cancel(job_id)}


# ---------------------------------------------------------------- comparison
class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_ids: list[Ident] = Field(min_length=2, max_length=5)
    search_id: Ident | None = None


def _compare(body: CompareRequest, app: App, workspace: str | None) -> dict[str, Any]:
    ids = list(dict.fromkeys(body.dataset_ids))
    if len(ids) < 2:
        raise HTTPException(422, "Choose at least two different datasets.")
    with app.db.session() as session:
        rows = [get_dataset(session, dataset_id) for dataset_id in ids]
        details = [_detail(session, app, row, body.search_id, workspace) for row in rows]
        pairs = analyse_all(
            [
                (DatasetRecord.model_validate(row.record), row.profile.profile if row.profile else None)
                for row in rows
            ]
        )
    items = [{k: d[k] for k in ("dataset", "evaluation", "explanation")} for d in details]
    return {
        "datasets": items,
        "rows": views.comparison(items),
        "combinations": pairs,
        "search": next((d["search"] for d in details if d["search"]), None),
    }


@router.post("/compare", tags=["compare"])
def compare(body: CompareRequest, app: App, workspace: MaybeWorkspace) -> dict[str, Any]:
    return _compare(body, app, workspace)


@router.post("/compare/report", tags=["reports"])
def compare_report(body: CompareRequest, app: App, workspace: MaybeWorkspace) -> Response:
    return _attachment(reports.comparison_markdown(_compare(body, app, workspace)), "comparison", "md")


# ---------------------------------------------------------------- collections
class CollectionBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)


class ItemBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str | None = Field(None, max_length=500)
    search_id: Ident | None = None


def own_collection(session: Session, collection_id: str, workspace_id: str) -> Collection:
    row = session.get(Collection, collection_id)
    if not row or row.workspace_id != workspace_id:
        raise HTTPException(404, NOT_FOUND)
    return row


@router.get("/collections", tags=["collections"])
def list_collections(app: App, workspace: MaybeWorkspace) -> list[dict[str, Any]]:
    if not workspace:
        return []
    with app.db.session() as session:
        saved = views.saved_ids(session, workspace)
        return [
            views.collection_view(c, app.registry, saved)
            for c in session.scalars(
                select(Collection).where(Collection.workspace_id == workspace).order_by(Collection.created_at)
            )
        ]


@router.get("/collections/{collection_id}/report", tags=["reports"])
def collection_report(
    collection_id: Ident, app: App, workspace: KnownWorkspace, format: Literal["md", "csv", "bib"] = "md"
) -> Response:
    with app.db.session() as session:
        row = own_collection(session, collection_id, workspace)
        data = views.collection_view(row, app.registry, set())
    if format == "bib":
        body = reports.bibliography([item["dataset"] for item in data["items"]])
    elif format == "csv":
        body = reports.collection_csv(data)
    else:
        body = reports.collection_markdown(data)
    return _attachment(body, data["name"], format)


@router.post("/collections", status_code=201, tags=["collections"])
def create_collection(body: CollectionBody, app: App, workspace: OwnWorkspace) -> dict[str, Any]:
    try:
        with app.db.session() as session:
            row = Collection(workspace_id=workspace, name=body.name)
            session.add(row)
            session.flush()
            return {"id": row.id, "name": row.name, "created_at": row.created_at, "items": []}
    except IntegrityError as error:
        raise HTTPException(409, "You already have a collection with this name.") from error


@router.patch("/collections/{collection_id}", tags=["collections"])
def rename_collection(
    collection_id: Ident, body: CollectionBody, app: App, workspace: KnownWorkspace
) -> dict[str, Any]:
    try:
        with app.db.session() as session:
            row = own_collection(session, collection_id, workspace)
            row.name = body.name
            session.flush()
            return {"id": row.id, "name": row.name}
    except IntegrityError as error:
        raise HTTPException(409, "You already have a collection with this name.") from error


@router.delete("/collections/{collection_id}", status_code=204, tags=["collections"])
def delete_collection(collection_id: Ident, app: App, workspace: KnownWorkspace) -> None:
    with app.db.session() as session:
        session.delete(own_collection(session, collection_id, workspace))


@router.put("/collections/{collection_id}/items/{dataset_id}", tags=["collections"])
def save_item(
    collection_id: Ident, dataset_id: Ident, body: ItemBody, app: App, workspace: KnownWorkspace
) -> dict[str, bool]:
    with app.db.session() as session:
        own_collection(session, collection_id, workspace)
        get_dataset(session, dataset_id)
        if body.search_id:
            own_search(session, body.search_id, workspace)
        item = session.get(CollectionItem, (collection_id, dataset_id))
        if not item:
            item = CollectionItem(
                collection_id=collection_id, dataset_id=dataset_id, search_id=body.search_id
            )
            session.add(item)
        if body.note is not None:
            item.note = body.note
    return {"saved": True}


@router.delete("/collections/{collection_id}/items/{dataset_id}", status_code=204, tags=["collections"])
def remove_item(collection_id: Ident, dataset_id: Ident, app: App, workspace: KnownWorkspace) -> None:
    with app.db.session() as session:
        own_collection(session, collection_id, workspace)
        session.execute(
            delete(CollectionItem).where(
                CollectionItem.collection_id == collection_id, CollectionItem.dataset_id == dataset_id
            )
        )


# ---------------------------------------------------------------- notifications and workspace
@router.get("/notifications", tags=["workspace"])
def notifications(app: App, workspace: MaybeWorkspace) -> dict[str, Any]:
    """Finished background work for this workspace, newest first."""
    if not workspace:
        return {"unseen": 0, "items": []}
    with app.db.session() as session:
        rows = session.scalars(
            select(Job)
            .where(Job.workspace_id == workspace, or_(Job.status == "completed", Job.status == "failed"))
            .order_by(Job.finished_at.desc())
            .limit(15)
        ).all()
        return {"unseen": sum(not r.seen for r in rows), "items": [views.job_view(r) for r in rows]}


@router.post("/notifications/seen", status_code=204, tags=["workspace"])
def mark_seen(app: App, workspace: MaybeWorkspace) -> None:
    if not workspace:
        return
    with app.db.session() as session:
        session.execute(
            update(Job).where(Job.workspace_id == workspace, Job.finished_at.is_not(None)).values(seen=True)
        )


@router.get("/workspace", tags=["workspace"])
def workspace_info(app: App, workspace: MaybeWorkspace) -> dict[str, Any]:
    if not workspace:
        return {"exists": False, "searches": 0, "collections": 0, "saved": 0}
    with app.db.session() as session:

        def count(model: Any) -> int:
            return (
                session.scalar(select(func.count()).select_from(model).where(model.workspace_id == workspace))
                or 0
            )

        return {
            "exists": True,
            "searches": count(Search),
            "collections": count(Collection),
            "saved": len(views.saved_ids(session, workspace)),
        }


@router.delete("/workspace", status_code=204, tags=["workspace"])
async def delete_workspace(app: App, workspace: MaybeWorkspace, request: Request, response: Response) -> None:
    """Deletes every search, collection and job of this browser."""
    if workspace:
        with app.db.session() as session:
            live = session.scalars(
                select(Job.id).where(Job.workspace_id == workspace, Job.status.in_(["queued", "running"]))
            ).all()
        for job_id in live:
            app.jobs.cancel(job_id)
        with app.db.session() as session:
            session.execute(delete(Workspace).where(Workspace.id == workspace))
    response.delete_cookie(COOKIE, path="/")
