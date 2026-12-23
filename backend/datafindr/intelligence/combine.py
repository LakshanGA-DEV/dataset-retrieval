"""Side-by-side comparison and a cautious check of whether datasets could be combined."""

from typing import Any

from ..schemas import DatasetRecord
from ..text import jaccard, tokens

_ID = {"id", "identifier", "key", "code", "uuid", "iso", "fips", "zip", "pincode"}
# A shared place, usually with a date, often identifies a row. A shared year alone does not.
_PLACE = {"country", "state", "district", "city", "region", "county"}
_CONTEXT = _PLACE | {"date", "year", "month", "day"}
_RESTRICTIVENESS = {"open": 0, "attribution": 1, "share_alike": 2, "non_commercial": 3, "restricted": 4}


def _columns(record: DatasetRecord, profile: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if profile:
        return {
            _norm(c["name"]): {
                "name": c["name"],
                "type": c["type"],
                "unique": c["unique"],
                "rows": profile["rows"],
                "stats": c["stats"],
            }
            for c in profile["columns"]
        }
    return {
        _norm(f.name): {"name": f.name, "type": f.type, "unique": None, "rows": record.rows, "stats": None}
        for f in record.features
    }


def _norm(name: str) -> str:
    return " ".join(tokens(name.replace("_", " ").replace("-", " ").replace(".", " ")))


def _family(kind: str | None) -> str | None:
    kind = (kind or "").lower()
    if kind in {"integer", "float", "numeric", "real", "continuous", "number"}:
        return "number"
    if kind in {"categorical", "nominal", "binary", "boolean", "string", "text", "identifier"}:
        return "category"
    return "date" if kind in {"datetime", "date"} else None


def analyse_pair(
    left: DatasetRecord,
    right: DatasetRecord,
    left_profile: dict[str, Any] | None,
    right_profile: dict[str, Any] | None,
) -> dict[str, Any]:
    a, b = _columns(left, left_profile), _columns(right, right_profile)
    problems: list[str] = []
    notes: list[str] = []
    shared, clashes, keys = [], [], []
    for name in sorted(set(a) & set(b)):
        one, two = a[name], b[name]
        kinds = _family(one["type"]), _family(two["type"])
        if None not in kinds and kinds[0] != kinds[1]:
            clashes.append(one["name"])
            continue
        shared.append(one["name"])
        looks_like_key = bool(set(name.split()) & _ID)
        unique = all(c["unique"] and c["rows"] and c["unique"] >= 0.95 * c["rows"] for c in (one, two))
        if looks_like_key or (unique and one["type"] in {"identifier", "text"}):
            keys.append(one["name"])
        if one["stats"] and two["stats"] and one["stats"].get("median") and two["stats"].get("median"):
            low, high = sorted((abs(one["stats"]["median"]), abs(two["stats"]["median"])))
            if low and high / low > 10:
                problems.append(f"“{one['name']}” has very different value ranges, so the units may differ.")
    context = [a[n]["name"] for n in sorted(set(a) & set(b)) if n in _CONTEXT and a[n]["name"] in shared]
    similarity = jaccard(set(a), set(b))
    if not a or not b:
        verdict = "unknown"
        problems.append("Column names are missing for at least one dataset. Inspect both files first.")
    elif keys:
        verdict = "join_possible"
        notes.append(
            f"Possible join columns: {', '.join(keys[:4])}. Check that they identify the same things."
        )
    elif similarity >= 0.6 and not clashes:
        verdict = "append_possible"
        notes.append("Most columns agree, so rows might be stacked if definitions and units match.")
    elif any(_norm(name) in _PLACE for name in context):
        verdict = "join_possible"
        keys = context
        notes.append(
            f"Both describe the same kind of unit through {', '.join(context[:4])}. Bring both to the "
            "same level of detail before joining, for example one row per place and year."
        )
    elif shared:
        verdict = "unlikely"
        problems.append(
            "Some column names match, but there is no shared identifier. Equal names do not "
            "prove equal meaning."
        )
    else:
        verdict = "not_supported"
        problems.append("The datasets share no columns.")
    if clashes:
        problems.append(f"Same name but different type: {', '.join(clashes[:4])}.")
    if left.geography and right.geography and left.geography != right.geography:
        problems.append(f"Different places: {left.geography} and {right.geography}.")
    if left.time_coverage and right.time_coverage and left.time_coverage != right.time_coverage:
        problems.append(f"Different periods: {left.time_coverage} and {right.time_coverage}.")
    if left.rows and right.rows and max(left.rows, right.rows) / min(left.rows, right.rows) > 50:
        problems.append(
            "Record counts differ by more than 50 times, which suggests a different level of detail."
        )
    if (left.source_urls and set(left.source_urls) & set(right.source_urls)) or (
        left.doi and left.doi == right.doi
    ):
        problems.append("Both come from the same original source, so records may overlap.")
    licence, problem = combined_license(left, right)
    if problem:
        problems.append(problem)
    return {
        "left": left.name,
        "right": right.name,
        "verdict": verdict,
        "column_similarity": round(similarity, 3),
        "shared_columns": shared[:30],
        "join_candidates": keys[:10],
        "type_conflicts": clashes[:10],
        "license": licence,
        "problems": problems,
        "notes": notes,
        "basis": "inspected files" if left_profile and right_profile else "provider metadata",
    }


def combined_license(left: DatasetRecord, right: DatasetRecord) -> tuple[str, str | None]:
    one, two = left.license.category, right.license.category
    if "unknown" in (one, two):
        return "Not known", "At least one licence is unknown, so reuse of a combination is unclear."
    if "restricted" in (one, two):
        return "Restricted", "At least one licence restricts sharing or changes."
    if {one, two} == {"share_alike", "non_commercial"}:
        return "Conflict possible", (
            "A share-alike licence and a non-commercial licence usually cannot be satisfied together."
        )
    strictest = max((one, two), key=lambda c: _RESTRICTIVENESS[c])
    if one == two == "share_alike" and left.license.name != right.license.name:
        return "Conflict possible", "Two different share-alike licences may not be compatible."
    return {
        "open": "Open",
        "attribution": "Credit both sources",
        "share_alike": "Share the result under the same licence",
        "non_commercial": "Non-commercial use only",
    }[strictest], None


def analyse_all(items: list[tuple[DatasetRecord, dict[str, Any] | None]]) -> list[dict[str, Any]]:
    return [
        analyse_pair(items[i][0], items[j][0], items[i][1], items[j][1])
        for i in range(len(items))
        for j in range(i + 1, len(items))
    ]
