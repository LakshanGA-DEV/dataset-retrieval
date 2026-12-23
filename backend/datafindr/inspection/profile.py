"""Column and table statistics for an inspected dataset."""

import math
from datetime import date, time
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd

PREVIEW_ROWS = 20
MAX_TEXT = 160


def clean(value: Any) -> Any:
    """JSON-safe value: no NaN, no NumPy types, long text shortened."""
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        return round(number, 6) if math.isfinite(number) else None
    if isinstance(value, bytes):
        return f"<{len(value):,} bytes>"
    if isinstance(value, dict) and "bytes" in value:
        return "<binary>"
    text = value.isoformat() if hasattr(value, "isoformat") else str(value)
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + "…"


def _kind(series: pd.Series, present: pd.Series) -> tuple[str, pd.Series, list[str]]:
    """Logical type, converted values and issues found while deciding."""
    issues: list[str] = []
    if len(present) == 0:
        return "empty", present, ["empty"]
    if pd.api.types.is_bool_dtype(series):
        return "boolean", present, issues
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime", present, issues
    if pd.api.types.is_numeric_dtype(series):
        whole = bool((present % 1 == 0).all()) if len(present) else False
        return "integer" if whole else "float", present, issues
    sample = present.head(5_000)
    if sample.map(lambda v: isinstance(v, Decimal)).all():
        numbers = pd.to_numeric(present.astype(str), errors="coerce")
        whole = bool((numbers.dropna() % 1 == 0).all())
        return "integer" if whole else "float", numbers, issues
    if sample.map(lambda v: isinstance(v, date)).all():
        return "datetime", pd.to_datetime(present.astype(str), errors="coerce", utc=True), issues
    if sample.map(lambda v: isinstance(v, time)).all():
        return "categorical", present.astype(str), issues
    if not sample.map(lambda v: isinstance(v, (str, int, float, bool))).all():
        return "nested", present, issues
    text = present.astype(str).str.strip()
    numbers = pd.to_numeric(text.str.replace(",", "", regex=False), errors="coerce")
    share = float(numbers.notna().mean())
    if share == 1:
        issues.append("numbers_as_text")
        return "float", numbers, issues
    if 0.5 <= share < 1:
        issues.append("mixed_types")
    lowered = set(text.str.lower().unique()[:3])
    if lowered <= {"true", "false"} or lowered <= {"yes", "no"}:
        return "boolean", text, issues
    head = text.head(200)
    if head.str.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}").mean() > 0.9:
        dates = pd.to_datetime(text, errors="coerce", format="mixed", utc=True)
        if dates.notna().mean() > 0.9:
            return "datetime", dates, issues
    if text.str.lower().nunique() < text.nunique():
        issues.append("inconsistent_case")
    unique = text.nunique()
    if text.str.len().mean() > 40:
        return "text", text, issues
    if unique == len(text) and len(text) > 50:
        return "identifier", text, issues
    return ("categorical" if unique <= max(50, 0.2 * len(text)) else "text"), text, issues


def _histogram(values: pd.Series) -> list[dict[str, float]]:
    data = values.to_numpy(dtype=float)
    data = data[np.isfinite(data)]
    if len(data) == 0 or data.min() == data.max():
        return []
    counts, edges = np.histogram(data, bins=min(16, max(4, int(math.sqrt(len(data))))))
    return [
        {"from": clean(edges[i]), "to": clean(edges[i + 1]), "count": int(n)} for i, n in enumerate(counts)
    ]


def profile_column(name: str, series: pd.Series) -> dict[str, Any]:
    missing = int(series.isna().sum())
    present = series.dropna()
    kind, values, issues = _kind(series, present)
    try:
        unique = int(present.nunique())
    except TypeError:
        unique = int(present.astype(str).nunique())
    if unique == 1 and "empty" not in issues:
        issues.append("constant")
    if missing / max(len(series), 1) > 0.4 and "empty" not in issues:
        issues.append("mostly_missing" if missing / len(series) > 0.7 else "many_missing")
    if (
        kind == "integer"
        and unique == len(present) == len(series)
        and len(present) > 50
        and present.is_monotonic_increasing
    ):
        kind = "identifier"
    out: dict[str, Any] = {
        "name": name,
        "type": kind,
        "missing": missing,
        "missing_share": round(missing / max(len(series), 1), 6),
        "unique": unique,
        "issues": issues,
        "stats": None,
        "histogram": [],
        "top_values": [],
        "outliers": None,
    }
    if kind in {"integer", "float"}:
        numbers = pd.to_numeric(values, errors="coerce").dropna().astype(float)
        numbers = numbers[np.isfinite(numbers)]
        if len(numbers):
            low, mid, high = (float(q) for q in numbers.quantile([0.25, 0.5, 0.75]))
            out["stats"] = {
                key: clean(value)
                for key, value in {
                    "min": numbers.min(),
                    "max": numbers.max(),
                    "mean": numbers.mean(),
                    "std": numbers.std(),
                    "q25": low,
                    "median": mid,
                    "q75": high,
                }.items()
            }
            spread = high - low
            if spread > 0:
                out["outliers"] = int(
                    ((numbers < low - 1.5 * spread) | (numbers > high + 1.5 * spread)).sum()
                )
            out["histogram"] = _histogram(numbers)
    elif kind == "datetime":
        out["stats"] = {"min": clean(values.min()), "max": clean(values.max())}
    if kind in {"categorical", "boolean"} or (kind == "integer" and unique <= 20):
        counts = present.astype(str).value_counts().head(10)
        out["top_values"] = [{"value": clean(v), "count": int(c)} for v, c in counts.items()]
    return out


def profile_frame(frame: pd.DataFrame) -> dict[str, Any]:
    columns = [profile_column(str(name), frame.iloc[:, i]) for i, name in enumerate(frame.columns)]
    try:
        duplicates = int(frame.duplicated().sum())
    except TypeError:
        duplicates = int(frame.astype(str).duplicated().sum())
    return {
        "rows": len(frame),
        "column_count": len(columns),
        "columns": columns,
        "missing_cells": int(sum(column["missing"] for column in columns)),
        "duplicate_rows": duplicates,
        "memory_bytes": int(frame.memory_usage(deep=True).sum()),
        "preview": {
            "columns": [c["name"] for c in columns],
            "rows": [
                [clean(value) for value in row]
                for row in frame.head(PREVIEW_ROWS).itertuples(index=False, name=None)
            ],
        },
    }
