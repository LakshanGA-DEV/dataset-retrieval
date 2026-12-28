"""Numbers written as text: 1,500 and 1,5 and $1,200.50 and 45%."""

from dataclasses import dataclass

import pandas as pd

GROUPED = r"[+-]?[1-9]\d{0,2}(?:,\d{2,3})*,\d{3}(?:\.\d+)?"  # also the Indian 12,34,567
DECIMAL = r"[+-]?\d+,\d+(?:[eE][+-]?\d+)?"
CURRENCY = r"(?:[$€£₹¥]|Rs\.?|USD|EUR|GBP|INR)"
BEFORE = rf"^([+-]?)\s*{CURRENCY}\s*(?=[\d.+-])"
AFTER = rf"(?<=[\d.])\s*(?:%|{CURRENCY})$"


@dataclass
class Numbers:
    values: pd.Series
    comma: str | None = None  # "decimal" for 1,5 and "grouped" for 1,500
    unit: bool = False  # a currency or percent sign was removed


def _parse(text: pd.Series) -> tuple[pd.Series, str | None]:
    plain = pd.to_numeric(text, errors="coerce")
    commas = text.notna() & text.astype("string").str.contains(",", regex=False).fillna(False).astype(bool)
    if not commas.any():
        return plain, None
    marked = text[commas].astype("string").str.strip()
    grouped = marked.str.fullmatch(GROUPED)
    decimal = marked.str.fullmatch(DECIMAL)
    # One value such as 0,25 shows that the whole column uses decimal commas.
    points = text[~commas].astype("string").str.contains(".", regex=False).fillna(False).any()
    use_decimal = bool((decimal & ~grouped).any()) and not points
    fits = decimal if use_decimal else grouped
    written = marked[fits].str.replace(",", "." if use_decimal else "", regex=False)
    numbers = plain.astype(float)
    numbers.loc[written.index] = pd.to_numeric(written, errors="coerce").astype(float)
    return numbers, "decimal" if use_decimal else "grouped"


def to_numbers(text: pd.Series) -> Numbers:
    """The values as numbers. Anything else becomes missing."""
    values, comma = _parse(text)
    present = text.notna()
    if not present.any() or values[present].notna().all():
        return Numbers(values, comma)
    bare = text.astype("string").str.strip()
    bare = bare.str.replace(BEFORE, r"\1", regex=True).str.replace(AFTER, "", regex=True)
    # "5%" next to "0.05" would mix two scales, so nearly every value must carry the sign.
    if (bare != text.astype("string").str.strip())[present].mean() < 0.9:
        return Numbers(values, comma)
    stripped, comma_inside = _parse(bare)
    if stripped.notna().sum() > values.notna().sum():
        return Numbers(stripped, comma_inside, unit=True)
    return Numbers(values, comma)
