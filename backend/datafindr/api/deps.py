"""Request-scoped helpers: services, anonymous workspace and rate limits."""

import hashlib
import secrets
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select

from ..config import Settings
from ..db import Database
from ..jobs import JobRunner
from ..models import Workspace, now
from ..providers import ProviderRegistry

COOKIE = "datafindr_workspace"


@dataclass
class Services:
    settings: Settings
    db: Database
    registry: ProviderRegistry
    jobs: JobRunner


def services(request: Request) -> Services:
    return request.app.state.services


App = Annotated[Services, Depends(services)]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def find_workspace(request: Request, app: App) -> str | None:
    """The caller's workspace id, or None for a browser that has saved nothing yet."""
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 100:
        return None
    with app.db.session() as session:
        row = session.scalar(select(Workspace).where(Workspace.token_hash == _hash(token)))
        if row and row.last_seen_at < now() - timedelta(hours=6):
            row.last_seen_at = now()
        return row.id if row else None


MaybeWorkspace = Annotated[str | None, Depends(find_workspace)]


def ensure_workspace(response: Response, app: App, existing: MaybeWorkspace) -> str:
    if existing:
        return existing
    token = secrets.token_urlsafe(32)
    with app.db.session() as session:
        row = Workspace(token_hash=_hash(token))
        session.add(row)
        session.flush()
        workspace_id = row.id
    response.set_cookie(
        COOKIE,
        token,
        max_age=app.settings.workspace_retention_days * 86400,
        httponly=True,
        samesite="lax",
        secure=app.settings.secure_cookies,
        path="/",
    )
    return workspace_id


OwnWorkspace = Annotated[str, Depends(ensure_workspace)]


def known_workspace(existing: MaybeWorkspace) -> str:
    """For changes to something that must already exist. A new browser cannot own it yet."""
    if not existing:
        raise HTTPException(404, "This item does not exist or belongs to another workspace.")
    return existing


KnownWorkspace = Annotated[str, Depends(known_workspace)]


class RateLimiter:
    """Sliding one-minute window per client, held in memory."""

    def __init__(self, limit: int, window: float = 60, max_clients: int = 20_000) -> None:
        self.limit, self.window, self.max_clients = limit, window, max_clients
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()

    def check(self, key: str) -> float | None:
        """Seconds to wait when the limit is reached, otherwise None."""
        current = time.monotonic()
        hits = self._hits.setdefault(key, deque())
        self._hits.move_to_end(key)
        while hits and hits[0] <= current - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window - (current - hits[0])
        hits.append(current)
        while len(self._hits) > self.max_clients:
            self._hits.popitem(last=False)
        return None


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_heavy(request: Request) -> None:
    """Tighter limit for requests that call providers, parse files or start jobs."""
    wait = request.app.state.heavy_limiter.check(client_key(request))
    if wait is not None:
        raise HTTPException(
            429,
            "Too many searches in a short time. Please wait a moment.",
            headers={"Retry-After": str(int(wait) + 1)},
        )


Heavy = Depends(limit_heavy)
