"""How strongly the columns of an inspected table go together, on one scale from 0 to 1.

* two numbers: Spearman's rank correlation, so curved but steady relations count and outliers do not
  dominate. The sign is dropped.
* two categories: Cramer's V with the usual correction for small samples.
* a category and a number: the correlation ratio on ranks, corrected for the number of groups.

Whole numbers with few different values are often codes, such as 9 for "bachelor". Their order may mean
nothing, so they are compared both as numbers and as categories, and the stronger result counts.

A strong relation is not a cause. Missing values are left out pair by pair.
"""

import math
from typing import Any

import numpy as np
import pandas as pd

from .numbers import to_numbers

MAX_COLUMNS = 30
MAX_ROWS = 20_000
MAX_GROUPS = 50
MIN_PAIRS = 20


def _codes(series: pd.Series) -> np.ndarray:
    codes, _ = pd.factorize(series)
    return np.asarray(codes)


def _spearman(a: np.ndarray, b: np.ndarray) -> float | None:
    x, y = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    if x.std() == 0 or y.std() == 0:
        return None
    return abs(float(np.corrcoef(x, y)[0, 1]))


def _cramer(a: np.ndarray, b: np.ndarray) -> float | None:
    table = np.zeros((a.max() + 1, b.max() + 1))
    np.add.at(table, (a, b), 1)
    table = table[table.sum(axis=1) > 0][:, table.sum(axis=0) > 0]
    n, (rows, columns) = table.sum(), table.shape
    if min(rows, columns) < 2:
        return None
    expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / n
    phi = float(((table - expected) ** 2 / expected).sum() / n)
    phi = max(0.0, phi - (rows - 1) * (columns - 1) / (n - 1))
    rows_fixed = rows - (rows - 1) ** 2 / (n - 1)
    columns_fixed = columns - (columns - 1) ** 2 / (n - 1)
    smallest = min(rows_fixed, columns_fixed) - 1
    return min(1.0, math.sqrt(phi / smallest)) if smallest > 0 else None


def _ratio(groups: np.ndarray, numbers: np.ndarray) -> float | None:
    ranks = pd.Series(numbers).rank().to_numpy()
    total = float(((ranks - ranks.mean()) ** 2).sum())
    if total == 0:
        return None
    sizes = np.bincount(groups)
    used = sizes > 0
    if used.sum() < 2 or len(ranks) <= used.sum():
        return None
    means = np.bincount(groups, weights=ranks)[used] / sizes[used]
    between = float((sizes[used] * (means - ranks.mean()) ** 2).sum())
    k, n = int(used.sum()), len(ranks)
    corrected = 1 - (1 - between / total) * (n - 1) / (n - k)  # epsilon squared
    return math.sqrt(max(0.0, min(1.0, corrected)))


def relations(frame: pd.DataFrame, columns: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A symmetric table of strengths for the columns that can be compared, or None when there are too few."""
    usable: list[tuple[str, str, pd.Series]] = []
    rows = frame if len(frame) <= MAX_ROWS else frame.sample(MAX_ROWS, random_state=7)
    for position, column in enumerate(columns):
        if len(usable) == MAX_COLUMNS:
            break
        if column["type"] in {"identifier", "text", "nested", "empty"} or column["unique"] < 2:
            continue
        series = rows.iloc[:, position]
        marks = column.get("placeholders") or {}
        if marks:
            text = series.map(lambda value: value.strip() if isinstance(value, str) else value)
            series = series.mask(text.isin([*marks, ""]))
        if column["type"] in {"integer", "float"}:
            if not pd.api.types.is_numeric_dtype(series):
                series = to_numbers(series).values
            series = series.astype(float).replace([np.inf, -np.inf], np.nan)
            code = column.get("code_for_unknown")
            if code is not None:
                series = series.mask(series == code)
            code_like = column["type"] == "integer" and 2 < column["unique"] <= MAX_GROUPS
            kind = "either" if code_like else "number"
        elif column["type"] == "datetime":
            dates = pd.to_datetime(series.astype(str), errors="coerce", format="mixed", utc=True)
            series = dates.map(lambda value: value.timestamp() if pd.notna(value) else np.nan).astype(float)
            kind = "number"
        elif column["unique"] <= MAX_GROUPS:
            series, kind = series.astype("string"), "group"
        else:
            continue
        usable.append((column["name"], kind, series.reset_index(drop=True)))
    if len(usable) < 2:
        return None
    size = len(usable)
    values: list[list[float | None]] = [[None] * size for _ in range(size)]
    for i in range(size):
        for j in range(i):
            (_, kind_a, a), (_, kind_b, b) = usable[i], usable[j]
            both = a.notna().to_numpy() & b.notna().to_numpy()
            if both.sum() < MIN_PAIRS:
                continue
            left, right = a[both], b[both]
            found: list[float | None] = []
            if kind_a != "group" and kind_b != "group":
                found.append(_spearman(left.to_numpy(dtype=float), right.to_numpy(dtype=float)))
            if kind_a != "number" and kind_b != "number":
                found.append(_cramer(_codes(left), _codes(right)))
            if kind_a != "number" and kind_b != "group":
                found.append(_ratio(_codes(left), right.to_numpy(dtype=float)))
            if kind_b != "number" and kind_a != "group":
                found.append(_ratio(_codes(right), left.to_numpy(dtype=float)))
            strength = max((value for value in found if value is not None), default=None)
            if strength is not None and math.isfinite(strength):
                values[i][j] = values[j][i] = round(strength, 3)
    return {
        "columns": [name for name, _, _ in usable],
        "values": values,
        "rows": len(rows),
        "sampled": len(rows) < len(frame),
        "left_out": len(columns) - size,
    }
