"""Resilient HTTP access shared by every provider.

Order of protection for one request: cache, circuit breaker, concurrency limit, timeout, then
retries with exponential backoff and jitter. `Retry-After` is honoured.
"""

import asyncio
import hashlib
import json
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.exc import IntegrityError

from .. import __version__
from ..db import Database
from ..models import ProviderCache, now

log = logging.getLogger(__name__)
USER_AGENT = f"DataFindr/{__version__}"
RETRYABLE = {408, 425, 429, 500, 502, 503, 504}
MAX_RESPONSE_BYTES = 40 * 1024 * 1024


class ProviderError(Exception):
    """A provider problem with a message that is safe to show to users."""

    def __init__(self, message: str, kind: str = "error") -> None:
        super().__init__(message)
        self.kind = kind


class CircuitBreaker:
    """Pauses a provider that keeps failing. After the pause, the first new failure pauses it again."""

    def __init__(
        self, threshold: int, reset_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.threshold, self.reset_seconds, self._clock = threshold, reset_seconds, clock
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def state(self) -> str:
        if self.opened_at is None:
            return "closed"
        return "half_open" if self._clock() - self.opened_at >= self.reset_seconds else "open"

    def allow(self) -> bool:
        return self.state != "open"

    def allow_trial(self) -> None:
        """A person asked for another try, so the next request may go through now."""
        if self.opened_at is not None:
            self.opened_at = self._clock() - self.reset_seconds

    def success(self) -> None:
        self.failures, self.opened_at = 0, None

    def failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold or self.opened_at is not None:
            self.opened_at = self._clock()


@dataclass
class Health:
    """Recent behaviour of one provider, kept in memory for the status page."""

    requests: int = 0
    failures: int = 0
    retries: int = 0
    cache_hits: int = 0
    latencies: deque[float] = field(default_factory=lambda: deque(maxlen=200))
    last_success: datetime | None = None
    last_error: str | None = None
    last_error_at: datetime | None = None

    def snapshot(self) -> dict[str, Any]:
        ordered = sorted(self.latencies)

        def percentile(p: float) -> int | None:
            return round(ordered[min(len(ordered) - 1, int(p * len(ordered)))] * 1000) if ordered else None

        return {
            "requests": self.requests,
            "failures": self.failures,
            "retries": self.retries,
            "cache_hits": self.cache_hits,
            "failure_rate": round(self.failures / self.requests, 3) if self.requests else None,
            "latency_p50_ms": percentile(0.5),
            "latency_p95_ms": percentile(0.95),
            "last_success": self.last_success,
            "last_error": self.last_error,
            "last_error_at": self.last_error_at,
        }


@dataclass
class Fetched:
    data: Any
    from_cache: bool
    fetched_at: datetime


class ProviderHttp:
    def __init__(
        self,
        provider: str,
        client: httpx.AsyncClient,
        *,
        db: Database | None = None,
        concurrency: int = 4,
        max_retries: int = 2,
        breaker: CircuitBreaker | None = None,
        min_interval: float = 0.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.provider, self.client, self.db = provider, client, db
        self.max_retries, self.min_interval = max_retries, min_interval
        self.breaker = breaker or CircuitBreaker(4, 60)
        self.health = Health()
        self._semaphore = asyncio.Semaphore(concurrency)
        self._sleep = sleep
        self._next_slot = 0.0
        self._flights: dict[str, tuple[asyncio.Lock, int]] = {}

    # ------------------------------------------------------------------ cache
    def _cache_key(self, url: str, params: Any) -> str:
        text = json.dumps([self.provider, url, params], sort_keys=True, default=str)
        return hashlib.sha256(text.encode()).hexdigest()

    def _cache_get(self, key: str) -> ProviderCache | None:
        if not self.db:
            return None
        with self.db.session() as session:
            row = session.get(ProviderCache, key)
            return row if row and row.expires_at > now() else None

    def _cache_put(self, key: str, payload: Any, ttl: int) -> None:
        if not self.db or ttl <= 0:
            return
        entry = ProviderCache(
            key=key,
            provider=self.provider,
            payload=payload,
            fetched_at=now(),
            expires_at=now() + timedelta(seconds=ttl),
        )
        try:
            with self.db.session() as session:
                session.merge(entry)
        except IntegrityError:
            # Another process stored the same answer first. Losing a cache write is harmless.
            log.debug("cache entry already stored", extra={"provider": self.provider})

    # ------------------------------------------------------------------ requests
    async def get_json(
        self,
        url: str,
        params: Any = None,
        headers: dict[str, str] | None = None,
        ttl: int = 0,
        optional: bool = False,
    ) -> Fetched:
        """`optional` marks extra detail: tried once, and its failure never pauses the provider."""
        key = self._cache_key(url, params)
        # Single flight: identical requests made at the same time share one answer.
        lock, waiting = self._flights.get(key, (asyncio.Lock(), 0))
        self._flights[key] = (lock, waiting + 1)
        try:
            async with lock:
                cached = await asyncio.to_thread(self._cache_get, key)
                if cached:
                    self.health.cache_hits += 1
                    return Fetched(cached.payload, True, cached.fetched_at)
                async with self._semaphore:
                    data = await self._request(url, params, headers, optional)
                await asyncio.to_thread(self._cache_put, key, data, ttl)
                return Fetched(data, False, now())
        finally:
            lock, waiting = self._flights[key]
            if waiting <= 1:
                del self._flights[key]
            else:
                self._flights[key] = (lock, waiting - 1)

    async def _request(self, url: str, params: Any, headers: dict[str, str] | None, optional: bool) -> Any:
        previous: ProviderError | None = None
        retries = 0 if optional else self.max_retries
        for attempt in range(retries + 1):
            if not optional and not self.breaker.allow():
                # When the breaker opens between retries, report what actually went wrong.
                raise previous or ProviderError(
                    "Paused after repeated failures. It will be tried again shortly.", "circuit_open"
                )
            await self._pace()
            started = time.monotonic()
            self.health.requests += 1
            retry_after: float | None = None
            try:
                response = await self._get(url, params, headers)
                if response.status_code < 400:
                    data = self._decode(response)
                    self.health.latencies.append(time.monotonic() - started)
                    self.health.last_success = now()
                    if not optional:
                        self.breaker.success()
                    return data
                error, retryable = self._http_error(response)
                retry_after = _retry_after(response)
            except httpx.TimeoutException:
                error, retryable = ProviderError("The provider took too long to answer.", "timeout"), True
            except httpx.TransportError:
                error, retryable = ProviderError("The provider could not be reached.", "network"), True
            except ProviderError as problem:
                error, retryable = problem, False

            self.health.failures += 1
            self.health.last_error, self.health.last_error_at = str(error), now()
            # A rejected credential or a missing record says nothing about provider health.
            if not optional and error.kind not in {"auth", "not_found", "bad_request"}:
                self.breaker.failure()
            log.warning(
                "provider request failed",
                extra={"provider": self.provider, "kind": error.kind, "attempt": attempt + 1},
            )
            if not retryable or attempt == retries or (retry_after or 0) > 30:
                raise error
            previous = error
            self.health.retries += 1
            backoff = random.uniform(0, min(8.0, 0.5 * 2**attempt))  # noqa: S311
            await self._sleep(max(retry_after or 0, backoff))
        raise AssertionError("unreachable")

    async def _get(self, url: str, params: Any, headers: dict[str, str] | None) -> httpx.Response:
        """A GET that stops reading once the answer is larger than any catalogue page should be."""
        async with self.client.stream("GET", url, params=params, headers=headers) as response:
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_RESPONSE_BYTES:
                    raise ProviderError("The provider returned an unexpectedly large answer.", "invalid")
        kept = {k: v for k, v in response.headers.items() if k in {"retry-after", "content-type"}}
        return httpx.Response(response.status_code, headers=kept, content=bytes(body))

    async def _pace(self) -> None:
        if self.min_interval:
            current = time.monotonic()
            wait = self._next_slot - current
            self._next_slot = max(current, self._next_slot) + self.min_interval
            if wait > 0:
                await self._sleep(wait)

    @staticmethod
    def _decode(response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as error:
            raise ProviderError("The provider returned an unreadable answer.", "invalid") from error

    @staticmethod
    def _http_error(response: httpx.Response) -> tuple[ProviderError, bool]:
        code = response.status_code
        if code in (401, 403):
            return ProviderError("The provider rejected the credentials or access.", "auth"), False
        if code == 404:
            return ProviderError("The provider has no such record.", "not_found"), False
        if code == 429:
            return ProviderError("The provider's rate limit was reached.", "rate_limit"), True
        if code >= 500 or code in RETRYABLE:
            return ProviderError(f"The provider had a server problem (HTTP {code}).", "server"), True
        return ProviderError(f"The provider refused the request (HTTP {code}).", "bad_request"), False


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after", "")
    return float(value) if value.isdigit() else None
