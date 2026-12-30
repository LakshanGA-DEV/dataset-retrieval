"""Application factory: wiring, middleware and static files."""

import asyncio
import contextlib
import logging
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import update

from . import __version__
from .api import router
from .api.deps import RateLimiter, Services, client_key
from .config import Settings, get_settings
from .db import Database
from .inspection import InspectionError, inspect_dataset
from .jobs import JobFailed, JobRunner, Report
from .logs import request_id, setup_logging
from .models import Dataset, DatasetProfile, Job, Search
from .pipeline import close_runs, purge_expired, rescore_dataset, run_search, upsert_dataset
from .providers import build_registry
from .schemas import DatasetRecord

log = logging.getLogger(__name__)
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
# The landing page loads two typefaces from Fontshare. No other page may contact another host.
LANDING_CSP = CSP.replace("style-src 'self'", "style-src 'self' https://api.fontshare.com").replace(
    "font-src 'self'", "font-src 'self' https://cdn.fontshare.com"
)


def create_app(
    settings: Settings | None = None,
    *,
    provider_transport: httpx.AsyncBaseTransport | None = None,
    file_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    if settings.demo_mode and provider_transport is None:
        from .demo import demo_settings, demo_transport

        settings, provider_transport = demo_settings(settings), demo_transport()
    db = Database(settings.database_url)
    registry = build_registry(settings, db, provider_transport)

    async def search_job(search_id: str, report: Report, _options: dict[str, Any]) -> None:
        await run_search(search_id, db, registry, settings, report)

    async def inspect_job(dataset_id: str, report: Report, options: dict[str, Any]) -> None:
        with db.session() as session:
            row = session.get(Dataset, dataset_id)
            if not row:
                raise JobFailed("This dataset is not in the index.")
            record = DatasetRecord.model_validate(row.record)
        provider = registry.get(record.provider)
        if provider and not record.files:
            with contextlib.suppress(Exception):
                record = await provider.details(record)
        try:
            result = await inspect_dataset(record, settings, file_transport, report, options.get("url"))
        except InspectionError as error:
            raise JobFailed(str(error)) from error
        report(0.95, "Saving the profile")
        with db.session() as session:
            row = session.get(Dataset, dataset_id)
            if not row:
                return
            profile = row.profile or DatasetProfile(dataset_id=dataset_id)
            profile.level, profile.sha256, profile.profile = result.level, result.sha256, result.profile
            profile.file_name, profile.file_url = result.file.name[:300], result.file.url
            row.profile = profile
            session.flush()
            if record.files and not (row.record or {}).get("files"):
                row = upsert_dataset(session, record)  # the details were fetched for this inspection
            rescore_dataset(session, row, settings.embedding_model)

    jobs = JobRunner(db, settings, {"search": search_job, "inspect": inspect_job})

    def failed(job: Job) -> None:
        if job.kind == "search":
            with db.session() as session:
                session.execute(
                    update(Search)
                    .where(Search.id == job.subject_id)
                    .values(status="cancelled" if job.status == "cancelled" else "failed")
                )
                close_runs(session, job.subject_id)

    def after_failure(job: Job) -> None:
        # Runs after the job row is committed, because SQLite allows one writer at a time.
        asyncio.get_running_loop().call_soon(failed, job)

    jobs.on_failure = after_failure

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        jobs.start()

        async def housekeeping() -> None:
            while True:
                try:
                    removed = await asyncio.to_thread(purge_expired, db, settings)
                    log.info("retention applied", extra=removed)
                except Exception:
                    log.exception("retention failed")
                await asyncio.sleep(6 * 3600)

        cleaner = asyncio.create_task(housekeeping())
        yield
        cleaner.cancel()
        await jobs.stop()
        await registry.close()
        db.dispose()

    app = FastAPI(
        title="DataFindr API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.state.services = Services(settings, db, registry, jobs)
    app.state.heavy_limiter = RateLimiter(settings.search_limit_per_minute)
    limiter = RateLimiter(settings.rate_limit_per_minute)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        if first["loc"] and first["loc"][0] == "path":
            return JSONResponse(
                {"detail": "Nothing was found at this address. The link may be incomplete."}, 404
            )
        field = str(first["loc"][-1]).replace("_", " ") if first["loc"] else "request"
        message = str(first["msg"]).removeprefix("Value error, ")
        return JSONResponse({"detail": f"{field}: {message}"}, 422)

    @app.exception_handler(Exception)
    async def crashed(_: Request, error: Exception) -> JSONResponse:
        # Details go to the log only; clients get a reference they can report.
        log.error("unhandled error", exc_info=error)
        return JSONResponse(
            {"detail": "Something went wrong on the server.", "reference": request_id.get()}, 500
        )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        token = request_id.set(uuid.uuid4().hex[:12])
        started = time.monotonic()
        api = request.url.path.startswith("/api/")
        try:
            response: Response | None = None
            if api and (wait := limiter.check(client_key(request))) is not None:
                response = JSONResponse(
                    {"detail": "Too many requests. Please slow down."},
                    429,
                    headers={"Retry-After": str(int(wait) + 1)},
                )
            elif not _origin_ok(request, settings):
                response = JSONResponse({"detail": "Requests from this site are not allowed."}, 403)
            elif _too_large(request, settings):
                response = JSONResponse({"detail": "The request is too large."}, 413)
            else:
                response = await call_next(request)
            headers = response.headers
            headers["X-Request-ID"] = request_id.get() or ""
            headers["X-Content-Type-Options"] = "nosniff"
            headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if request.url.path != "/api/docs":  # the interactive docs load assets from a CDN
                headers["Content-Security-Policy"] = (
                    LANDING_CSP if request.url.path == "/landing.html" else CSP
                )
            if settings.secure_cookies:
                headers["Strict-Transport-Security"] = "max-age=31536000"
            if api:
                headers.setdefault("Cache-Control", "no-store")
                log.info(
                    "request",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status": response.status_code,
                        "ms": round((time.monotonic() - started) * 1000),
                    },
                )
            return response
        finally:
            request_id.reset(token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(router)
    if settings.static_dir and settings.static_dir.is_dir():
        _serve_frontend(app, settings.static_dir.resolve())
    return app


def _origin_ok(request: Request, settings: Settings) -> bool:
    """Blocks cross-site writes. Browsers always send Origin with them."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return True
    origin = request.headers.get("origin")
    if not origin:
        return request.headers.get("sec-fetch-site", "same-origin") in {"same-origin", "none"}
    return urlsplit(origin).netloc == request.headers.get("host") or origin in settings.cors_origins


def _too_large(request: Request, settings: Settings) -> bool:
    if request.method in {"GET", "HEAD", "OPTIONS", "DELETE"}:
        return False
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        # Bodies of unknown size are refused; browsers always send a length for these requests.
        return "transfer-encoding" in request.headers
    upload = request.url.path in {"/api/documents", "/api/check"}
    return int(length) > (settings.max_upload_bytes + 64 * 1024 if upload else 256 * 1024)


def _serve_frontend(app: FastAPI, folder: Path) -> None:
    if (folder / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=folder / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> Response:
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found."}, 404)
        file = (folder / path).resolve()
        if path and file.is_file() and file.is_relative_to(folder):
            return FileResponse(file)
        return FileResponse(folder / "index.html", headers={"Cache-Control": "no-cache"})
