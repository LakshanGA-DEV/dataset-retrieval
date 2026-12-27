"""Numbers written as text. A comma groups digits in 1,500 and marks the decimals in 1,5."""

import pandas as pd

GROUPED = r"[+-]?[1-9]\d{0,2}(?:,\d{2,3})*,\d{3}(?:\.\d+)?"  # also the Indian 12,34,567
DECIMAL = r"[+-]?\d+,\d+(?:[eE][+-]?\d+)?"


def to_numbers(text: pd.Series) -> tuple[pd.Series, bool]:
    """The values as numbers, and whether their comma is a decimal comma. Other text becomes missing."""
    plain = pd.to_numeric(text, errors="coerce")
    commas = text.notna() & text.astype("string").str.contains(",", regex=False).fillna(False).astype(bool)
    if not commas.any():
        return plain, False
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
    return numbers, use_decimal
