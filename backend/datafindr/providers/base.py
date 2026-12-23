"""The contract every dataset source implements."""

import asyncio
import logging
from abc import ABC, abstractmethod
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar, Literal

from ..config import Settings
from ..schemas import DatasetRecord, SearchQuery
from .http import Fetched, ProviderError, ProviderHttp

log = logging.getLogger(__name__)
# Fetches made by the current search. A context variable keeps concurrent searches apart.
_fetches: ContextVar[list[Fetched] | None] = ContextVar("fetches", default=None)
RunStatus = Literal["success", "partial", "failed", "unavailable", "not_configured"]


@dataclass
class SearchResult:
    """What a provider returned for all queries, including which of them worked."""

    records: list[DatasetRecord] = field(default_factory=list)
    status: RunStatus = "success"
    queries_ok: int = 0
    queries_total: int = 0
    reported_total: int | None = None
    message: str | None = None
    from_cache: bool = False
    fetched_at: datetime | None = None


class Provider(ABC):
    id: ClassVar[str]
    label: ClassVar[str]
    homepage: ClassVar[str]
    docs: ClassVar[str]
    description: ClassVar[str]
    auth: ClassVar[Literal["none", "optional", "required"]] = "none"
    auth_hint: ClassVar[str | None] = None
    min_interval: ClassVar[float] = 0.0
    max_queries: ClassVar[int] = 4
    bundled: ClassVar[bool] = False

    def __init__(self, settings: Settings, http: ProviderHttp) -> None:
        self.settings, self.http = settings, http

    @property
    def configured(self) -> bool:
        return True

    @abstractmethod
    async def search_one(self, query: str, limit: int) -> tuple[list[DatasetRecord], int | None]:
        """Records for one query and the total the provider reports, if it reports one."""

    async def search(self, queries: list[SearchQuery], limit: int) -> SearchResult:
        """Runs the queries concurrently. A failed query never discards the others."""
        if not self.configured:
            return SearchResult(status="not_configured", message=self.auth_hint)
        chosen = queries[: self.max_queries]
        fetches: list[Fetched] = []
        _fetches.set(fetches)
        outcomes = await asyncio.gather(
            *(self.search_one(query.text, limit) for query in chosen), return_exceptions=True
        )
        result = SearchResult(queries_total=len(chosen))
        errors: list[ProviderError] = []
        found: dict[str, DatasetRecord] = {}
        for outcome in outcomes:
            if isinstance(outcome, ProviderError):
                errors.append(outcome)
            elif isinstance(outcome, asyncio.CancelledError):
                raise outcome
            elif isinstance(outcome, BaseException):
                log.exception("provider adapter failed", exc_info=outcome, extra={"provider": self.id})
                errors.append(ProviderError("The provider's answer had an unexpected shape.", "invalid"))
            else:
                records, total = outcome
                result.queries_ok += 1
                if total is not None:
                    result.reported_total = max(result.reported_total or 0, total)
                for record in records:
                    found.setdefault(record.external_id, record)
        result.records = list(found.values())
        if fetches:
            result.from_cache = all(item.from_cache for item in fetches)
            result.fetched_at = min(item.fetched_at for item in fetches)
        if errors:
            # The first real problem explains more than "paused", which only follows from it.
            cause = next((error for error in errors if error.kind != "circuit_open"), errors[0])
            result.message = str(cause)
            if result.queries_ok:
                result.status = "partial"
            else:
                result.status = "unavailable" if cause.kind == "circuit_open" else "failed"
        return result

    async def get(
        self, url: str, params: Any = None, headers: dict[str, str] | None = None, ttl: int | None = None
    ) -> Any:
        fetched = await self.http.get_json(
            url, params, headers, self.settings.cache_ttl_seconds if ttl is None else ttl
        )
        current = _fetches.get()
        if current is not None:
            current.append(fetched)
        return fetched.data

    async def details(self, record: DatasetRecord) -> DatasetRecord:
        """Adds facts that need an extra request (row counts, files). Default: nothing to add."""
        return record

    async def enrich(self, records: list[DatasetRecord], limit: int) -> list[DatasetRecord]:
        """Fetches details for the first `limit` records, keeping the originals on failure."""

        async def one(record: DatasetRecord) -> DatasetRecord:
            try:
                return await self.details(record)
            except ProviderError:
                return record

        head = await asyncio.gather(*(one(record) for record in records[:limit]))
        return [*head, *records[limit:]]
