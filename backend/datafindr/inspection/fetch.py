"""Downloads a dataset file without letting the URL reach anything it should not.

Checks on every hop, including redirects: HTTPS on port 443, no embedded credentials, an allowed
host, and only public IP addresses. The address that was checked is the address connected to, so a
DNS answer cannot change in between (DNS rebinding).
"""

import asyncio
import hashlib
import ipaddress
import socket
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.request import getproxies

import httpcore
import httpx

from ..config import Settings
from ..providers.http import USER_AGENT

MAX_REDIRECTS = 5
Resolver = Callable[[str, int], Awaitable[list[str]]]
Progress = Callable[[float], None]


class InspectionError(Exception):
    """An inspection problem with a message that is safe to show to users."""


async def resolve(host: str, port: int) -> list[str]:
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise InspectionError("The file's host could not be found.") from error
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inner is None and ip in ipaddress.ip_network("64:ff9b::/96"):
            inner = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if inner is not None:
            return is_public(str(inner))
    return ip.is_global and not ip.is_multicast


def host_allowed(host: str, allowed: Iterable[str]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == rule or (rule.startswith(".") and host.endswith(rule)) for rule in allowed)


def check_url(url: str, allowed: Iterable[str]) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as error:
        raise InspectionError("The file link is not a valid address.") from error
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or port not in (None, 443):
        raise InspectionError("Only standard HTTPS file links can be inspected.")
    if parts.username or parts.password:
        raise InspectionError("File links that contain credentials are not used.")
    if not host_allowed(host, allowed):
        raise InspectionError(
            f"Files from {host or 'this address'} are not on the list of trusted "
            "dataset hosts. Open the source page to download it yourself."
        )
    return host


class PinnedBackend(httpcore.AsyncNetworkBackend):
    """Resolves the host once, refuses private addresses and connects to the checked address."""

    def __init__(self, resolver: Resolver = resolve) -> None:
        self._resolver = resolver
        self._inner = httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        addresses = await self._resolver(host, port)
        if not addresses or not all(is_public(address) for address in addresses):
            raise InspectionError("The file link points to a private or reserved address.")
        return await self._inner.connect_tcp(addresses[0], port, timeout, local_address, socket_options)

    async def connect_unix_socket(self, *_: Any, **__: Any) -> httpcore.AsyncNetworkStream:
        raise InspectionError("Local sockets are not allowed.")

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


def guarded_transport(resolver: Resolver = resolve) -> httpx.AsyncHTTPTransport:
    # Behind a mandatory outbound proxy the proxy resolves names, so the host allowlist and the
    # proxy's own policy are the controls there.
    proxy = getproxies().get("https")
    if proxy:
        return httpx.AsyncHTTPTransport(proxy=proxy)
    transport = httpx.AsyncHTTPTransport()
    transport._pool = httpcore.AsyncConnectionPool(
        ssl_context=httpx.create_ssl_context(), network_backend=PinnedBackend(resolver), max_connections=4
    )
    return transport


@dataclass
class Download:
    path: Path
    size: int
    sha256: str
    truncated: bool
    final_url: str


async def download(
    url: str,
    target: Path,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
    progress: Progress | None = None,
) -> Download:
    limit = settings.inspect_max_download_bytes
    deadline = time.monotonic() + settings.inspect_timeout_seconds
    async with httpx.AsyncClient(
        transport=transport or guarded_transport(),
        trust_env=False,
        timeout=httpx.Timeout(settings.http_timeout_seconds),
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url, settings.download_hosts)
            try:
                async with client.stream("GET", url) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    if response.status_code in (401, 403):
                        raise InspectionError("The source asks for sign-in before this download.")
                    if response.status_code != 200:
                        raise InspectionError(
                            f"The source did not return the file (HTTP {response.status_code})."
                        )
                    return await _save(response, url, target, limit, deadline, progress)
            except httpx.TimeoutException as error:
                raise InspectionError("The download took too long.") from error
            except httpx.TransportError as error:
                raise InspectionError("The file could not be downloaded.") from error
        raise InspectionError("The file link redirects too many times.")


async def _save(
    response: httpx.Response, url: str, target: Path, limit: int, deadline: float, progress: Progress | None
) -> Download:
    declared = response.headers.get("content-length", "")
    expected = int(declared) if declared.isdigit() else None
    digest, size, truncated = hashlib.sha256(), 0, False
    with target.open("wb") as file:
        async for chunk in response.aiter_bytes(64 * 1024):
            if size + len(chunk) > limit:
                chunk = chunk[: limit - size]
                truncated = True
            file.write(chunk)
            digest.update(chunk)
            size += len(chunk)
            if truncated:
                break
            if time.monotonic() > deadline:
                raise InspectionError("The download took too long.")
            if progress and expected:
                progress(min(1.0, size / min(expected, limit)))
    if size == 0:
        raise InspectionError("The source returned an empty file.")
    return Download(target, size, digest.hexdigest(), truncated, url)
