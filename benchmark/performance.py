"""Measures the parts of a search and an inspection that DataFindr itself controls.

    cd backend && uv run python ../benchmark/performance.py

Network time is excluded because it depends on the providers and the connection.
"""

import asyncio
import io
import platform
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

from datafindr.config import Settings
from datafindr.inspection.service import run_worker
from datafindr.intelligence.dedupe import group_duplicates
from datafindr.intelligence.relevance import score_relevance
from datafindr.intelligence.scoring import evaluate
from datafindr.providers.library import load_library
from datafindr.understanding.engine import rule_based


def timed(work, rounds: int = 7) -> str:
    samples = []
    for _ in range(rounds):
        started = time.perf_counter()
        work()
        samples.append((time.perf_counter() - started) * 1000)
    return f"median {statistics.median(samples):8.1f} ms   max {max(samples):8.1f} ms   ({rounds} runs)"


def table(rows: int) -> bytes:
    rng = np.random.default_rng(1)
    frame = pd.DataFrame({f"n{i}": rng.normal(size=rows).round(4) for i in range(12)})
    for i in range(6):
        frame[f"c{i}"] = rng.choice(["red", "green", "blue", None], rows)
    frame["id"] = np.arange(rows)
    frame["when"] = pd.date_range("2020-01-01", periods=rows, freq="min").astype(str)
    buffer = io.BytesIO()
    frame.to_csv(buffer, index=False)
    return buffer.getvalue()


def main() -> None:
    print(f"Python {platform.python_version()}, {platform.system()} {platform.machine()}\n")
    records = list(load_library())
    project = rule_based("House Price Prediction")
    score_relevance(project, records[0])  # load the word statistics once
    print(
        "interpret one title          ",
        timed(lambda: rule_based("Pneumonia Detection from Chest X-ray Images")),
    )
    print(
        f"score {len(records)} datasets           ",
        timed(lambda: [evaluate(project, r, score_relevance(project, r)) for r in records]),
    )
    print("deduplicate 150 datasets     ", timed(lambda: group_duplicates(records[:150])))
    settings = Settings(_env_file=None)
    with tempfile.TemporaryDirectory() as folder:
        for rows in (1_000, 100_000, 400_000):
            path = Path(folder) / f"{rows}.csv"
            path.write_bytes(table(rows))
            label = f"inspect {rows:>7,} x 20 ({path.stat().st_size / 1e6:5.1f} MB)"
            print(label, timed(lambda p=path: asyncio.run(run_worker(p, "x.csv", False, settings)), 3))
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(
        f"\npeak memory of an inspection process: {peak / (1e6 if sys.platform == 'darwin' else 1e3):.0f} MB"
    )


if __name__ == "__main__":
    main()
