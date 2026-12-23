"""Every dataset source the product knows about, including those not integrated yet."""

from dataclasses import dataclass
from typing import Any

import httpx

from ..config import Settings
from ..db import Database
from .base import Provider
from .datagov import DataGov
from .http import USER_AGENT, CircuitBreaker, ProviderHttp
from .huggingface import HuggingFace
from .kaggle import Kaggle
from .library import Library
from .openml import OpenML
from .uci import UCI
from .worldbank import WorldBank
from .zenodo import Zenodo

# To add a source: write a Provider subclass and list it here. Nothing else has to change.
PROVIDERS: tuple[type[Provider], ...] = (
    Kaggle,
    UCI,
    WorldBank,
    DataGov,
    HuggingFace,
    OpenML,
    Zenodo,
    Library,
)


@dataclass(frozen=True)
class Planned:
    id: str
    label: str
    homepage: str
    reason: str


PLANNED = (
    Planned(
        "datagovin",
        "Data.gov.in",
        "https://www.data.gov.in",
        "The documented API reads one resource at a time and offers no catalogue search, so it is not "
        "integrated yet.",
    ),
)


class ProviderRegistry:
    def __init__(self, providers: list[Provider], client: httpx.AsyncClient) -> None:
        self._providers = {provider.id: provider for provider in providers}
        self._client = client

    def all(self) -> list[Provider]:
        return list(self._providers.values())

    def get(self, provider_id: str) -> Provider | None:
        return self._providers.get(provider_id)

    def label(self, provider_id: str) -> str:
        provider = self.get(provider_id)
        return provider.label if provider else provider_id

    def status(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for provider in self.all():
            health = provider.http.health.snapshot()
            if provider.bundled:
                state = "bundled"
            elif not provider.configured:
                state = "needs_configuration"
            elif provider.http.breaker.state == "open":
                state = "temporarily_unavailable"
            elif health["last_success"]:
                state = "queried"
            else:
                state = "configured"
            out.append(
                {
                    "id": provider.id,
                    "label": provider.label,
                    "homepage": provider.homepage,
                    "docs": provider.docs,
                    "description": provider.description,
                    "state": state,
                    "auth": provider.auth,
                    "hint": provider.auth_hint,
                    "health": health,
                }
            )
        out += [
            {
                "id": p.id,
                "label": p.label,
                "homepage": p.homepage,
                "docs": None,
                "description": p.reason,
                "state": "not_implemented",
                "auth": "none",
                "hint": None,
                "health": None,
            }
            for p in PLANNED
        ]
        return out

    async def close(self) -> None:
        await self._client.aclose()


def build_registry(
    settings: Settings, db: Database | None, transport: httpx.AsyncBaseTransport | None = None
) -> ProviderRegistry:
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.http_timeout_seconds, connect=10),
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        follow_redirects=True,
        transport=transport,
        limits=httpx.Limits(max_connections=40, max_keepalive_connections=20),
    )
    providers = [
        cls(
            settings,
            ProviderHttp(
                cls.id,
                client,
                db=db,
                concurrency=settings.provider_max_concurrency,
                max_retries=settings.http_max_retries,
                min_interval=cls.min_interval,
                breaker=CircuitBreaker(settings.breaker_failure_threshold, settings.breaker_reset_seconds),
            ),
        )
        for cls in PROVIDERS
    ]
    return ProviderRegistry(providers, client)
