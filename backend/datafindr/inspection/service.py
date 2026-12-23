"""Chooses a file, downloads it safely, profiles it in isolation and cleans up."""

import asyncio
import json
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..config import Settings
from ..schemas import DatasetFile, DatasetRecord
from .fetch import InspectionError, check_url, download
from .readers import SUPPORTED

Report = Callable[[float, str], None]


@dataclass
class Inspection:
    profile: dict[str, Any]
    file: DatasetFile
    sha256: str
    level: str


def choose_file(record: DatasetRecord, settings: Settings) -> DatasetFile:
    """The best inspectable file: supported format, trusted host, sensible name, within limits."""
    if record.access in {"restricted", "auth_required"}:
        raise InspectionError(record.access_note or "Access to this dataset is restricted.")
    if not record.files:
        raise InspectionError("The provider does not publish a direct file link.")
    problem: InspectionError | None = None
    ranked = []
    for index, file in enumerate(record.files):
        if file.format not in SUPPORTED and file.format != "zip":
            continue
        try:
            check_url(file.url, settings.download_hosts)
        except InspectionError as error:
            problem = error
            continue
        size = file.size_bytes or 0
        too_big = size > settings.inspect_max_download_bytes and file.format not in {"csv", "jsonl"}
        name = file.name.lower()
        dull = any(word in name for word in ("readme", "metadata", "codebook", "license", "dictionary"))
        rank = SUPPORTED.index(file.format) if file.format in SUPPORTED else len(SUPPORTED)
        if not too_big:
            ranked.append(((dull, rank, "train" not in name, index), file))
    if not ranked:
        raise problem or InspectionError(
            "None of the published files is a table within the inspection limits."
        )
    return min(ranked, key=lambda pair: pair[0])[1]


async def run_worker(path: Path, name: str, truncated: bool, settings: Settings) -> dict[str, Any]:
    out = path.with_suffix(".json")
    options = {
        "path": str(path),
        "name": name,
        "out": str(out),
        "truncated": truncated,
        "memory": settings.inspect_memory_bytes,
        "timeout": settings.inspect_timeout_seconds,
        "limits": {
            "max_rows": settings.inspect_max_rows,
            "max_columns": settings.inspect_max_columns,
            "max_expanded": settings.inspect_max_expanded_bytes,
            "max_ratio": settings.inspect_max_ratio,
        },
    }
    # Only harmless variables are passed on: the worker never sees API keys or the database URL.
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
        "datafindr.inspection.worker",
        json.dumps(options),
        env=env,
        cwd=path.parent,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        await asyncio.wait_for(process.wait(), settings.inspect_timeout_seconds)
    except TimeoutError:
        raise InspectionError("The inspection took too long and was stopped.") from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if not out.exists():
        raise InspectionError("The file could not be processed within the memory and time limits.")
    result = json.loads(out.read_text(encoding="utf-8"))
    if not result["ok"]:
        raise InspectionError(result["message"])
    return result["profile"]


async def inspect_dataset(
    record: DatasetRecord,
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
    report: Report = lambda _share, _stage: None,
) -> Inspection:
    file = choose_file(record, settings)
    # The temporary folder and everything in it disappears on success, error or cancellation.
    with tempfile.TemporaryDirectory(prefix="datafindr-") as folder:
        report(0.1, f"Downloading {file.name[:80]}")
        fetched = await download(
            file.url,
            Path(folder) / "source.bin",
            settings,
            transport,
            lambda share: report(0.1 + 0.5 * share, "Downloading"),
        )
        report(0.65, "Reading and profiling the file")
        profile = await run_worker(fetched.path, file.name.rsplit("/", 1)[-1], fetched.truncated, settings)
    profile["file_bytes"] = fetched.size
    return Inspection(profile, file, fetched.sha256, profile["level"])
