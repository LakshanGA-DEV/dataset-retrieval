"""Runs a parser for untrusted files in a separate process with hard limits and no secrets."""

import asyncio
import contextlib
import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    import resource
except ImportError:  # Windows has no rlimits; the wall-clock limit still applies
    resource = None  # type: ignore[assignment]


class SandboxError(Exception):
    """The process was stopped or ended without an answer."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason  # "timeout" or "crash"


def apply_limits(memory: int, cpu_seconds: int, largest_file: int = 64 * 1024 * 1024) -> None:
    """Called first inside the child process."""
    if not resource:
        return
    for kind, value in (
        (resource.RLIMIT_AS, memory),
        (resource.RLIMIT_CPU, cpu_seconds),
        (resource.RLIMIT_FSIZE, largest_file),
    ):
        with contextlib.suppress(ValueError, OSError):
            resource.setrlimit(kind, (value, value))


async def run_isolated(
    module: str, options: dict[str, Any], seconds: float, data: bytes | None = None, cwd: Path | None = None
) -> bytes:
    """Starts `python -m module '<options>'`, feeds it `data` and returns what it prints."""
    # Only harmless variables are passed on: the child never sees API keys or the database URL.
    env = {
        key: os.environ[key]
        for key in ("PATH", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR")
        if key in os.environ
    }
    env |= {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "ARROW_NUM_THREADS": "1"}
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-m",
        module,
        json.dumps(options),
        env=env,
        cwd=cwd,
        stdin=asyncio.subprocess.PIPE if data is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(process.communicate(data), seconds)
    except TimeoutError:
        raise SandboxError("timeout") from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode != 0:
        raise SandboxError("crash")
    return out
