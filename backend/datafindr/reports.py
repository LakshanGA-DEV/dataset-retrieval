"""Exports as Markdown, CSV and JSON. Every report carries sources, licences and scoring notes."""

import csv
import io
import re
from typing import Any

from .text import fold

NOTE = (
    "Suitability describes how well a dataset fits this project according to the available evidence. "
    "It does not predict model accuracy. Dataset licences stay with their publishers."
)


def _cell(value: Any) -> str:
    return "not published" if value in (None, "", []) else str(value).replace("|", "\\|").replace("\n", " ")


def percent(value: float | None) -> str:
    return "not known" if value is None else f"{value:.0%}"


def search_markdown(search: dict[str, Any], results: list[dict[str, Any]]) -> str:
    project = search["understanding"] or {}
    lines = [f"# Dataset recommendations: {_cell(search['title'])}", ""]
    if search["demo"]:
        lines += ["> Demonstration data. These results do not come from live providers.", ""]
    lines += [
        f"Created {search['created_at']:%d %B %Y} · scoring {search['scoring_version'] or 'not finished'}",
        "",
        "## Project interpretation",
        "",
    ]
    for key, label in (
        ("domain", "Domain"),
        ("task", "Task"),
        ("modality", "Data type"),
        ("target", "Target"),
        ("geography", "Place"),
        ("time_period", "Period"),
    ):
        item = project.get(key) or {}
        value = str(item["value"]).replace("_", " ") if item.get("value") else "unknown"
        lines.append(f"- {label}: {value} ({item.get('confidence', 'unknown')})")
    lines += [
        "",
        "## Sources searched",
        "",
        "| Source | Status | Datasets returned | Note |",
        "|---|---|---:|---|",
    ]
    lines += [
        f"| {r['label']} | {r['status'].replace('_', ' ')} | {r['result_count']} | {r['message'] or ''} |"
        for r in search["providers"]
    ]
    lines += [
        "",
        "## Recommendations",
        "",
        "| # | Dataset | Source | Suitability | Relevance | Quality | Evidence | Records | Licence |",
        "|---:|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for item in results:
        d, e = item["dataset"], item["evaluation"]
        rows = f"{d['rows']:,}" if d["rows"] else "not published"
        lines.append(
            f"| {item['rank']} | [{_cell(d['name'])}]({d['url']}) | {d['provider_label']} | "
            f"{percent(e['overall'])} | {percent(e['relevance'])} | {percent(e['quality'])} | "
            f"{percent(e['evidence'])} | {rows} | {_cell(d['license']['name'])} |"
        )
    for item in results[:10]:
        x = item["explanation"]
        lines += ["", f"### {item['rank']}. {_cell(item['dataset']['name'])}", "", x["summary"], ""]
        for key, label in (
            ("strengths", "Strengths"),
            ("weaknesses", "Weaknesses"),
            ("limitations", "Check first"),
        ):
            if x[key]:
                lines += [f"**{label}**", "", *(f"- {text}" for text in x[key]), ""]
    gaps = search["gaps"] or {}
    lines += ["", "## Research gaps", "", gaps.get("headline", ""), ""]
    lines += [f"- **{g['requirement']}**: {g['finding']} {g['suggestion']}" for g in gaps.get("gaps", [])]
    return "\n".join([*lines, "", "---", "", NOTE, ""])


def results_csv(results: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    out.write("\ufeff")  # tells Excel that the file is UTF-8
    writer = csv.writer(out)
    writer.writerow(
        [
            "rank",
            "name",
            "source",
            "url",
            "suitability",
            "relevance",
            "task_compatibility",
            "quality",
            "evidence",
            "records",
            "features",
            "data_types",
            "licence",
            "access",
            "scoring_version",
        ]
    )
    for item in results:
        d, e = item["dataset"], item["evaluation"]
        row = [
            item["rank"],
            d["name"],
            d["provider_label"],
            d["url"],
            e["overall"],
            e["relevance"],
            e["task_compatibility"],
            e["quality"],
            e["evidence"],
            d["rows"],
            d["feature_count"],
            " ".join(d["modalities"]),
            d["license"]["name"],
            d["access"],
            e["version"],
        ]
        writer.writerow([_safe(value) for value in row])
    return out.getvalue()


def _safe(value: Any) -> Any:
    """Stops spreadsheet programs from running provider text as a formula."""
    if isinstance(value, str) and value[:1] in "=+-@\t\r":
        return "'" + value
    return "" if value is None else value


def dataset_markdown(item: dict[str, Any]) -> str:
    d, p = item["dataset"], item["profile"]
    lines = [
        f"# {_cell(d['name'])}",
        "",
        f"Source: [{d['provider_label']}]({d['url']})",
        "",
        f"- Licence: {_cell(d['license']['name'])}",
        f"- Publisher: {_cell(d['publisher'])}",
        f"- Records: {d['rows']:,}" if d["rows"] else "- Records: not published",
        f"- DOI: {_cell(d['doi'])}",
        f"- Citation: {_cell(d['citation'])}",
        "",
    ]
    if not p:
        return "\n".join(
            [*lines, "The file has not been inspected, so its quality is unknown.", "", NOTE, ""]
        )
    level = "Full" if p["level"] == "full" else "Partial"
    lines += [
        "## Inspection",
        "",
        f"{level} inspection of `{p['file_name']}` (SHA-256 `{p['sha256']}`).",
        "",
        f"- Rows inspected: {p['rows']:,}",
        f"- Columns: {p['column_count']}",
        f"- Missing cells: {p['missing_cells']:,}",
        f"- Duplicate rows: {p['duplicate_rows']:,}",
        "",
        "| Column | Type | Missing | Unique | Issues |",
        "|---|---|---:|---:|---|",
    ]
    lines += [
        f"| {_cell(c['name'])} | {c['type']} | {c['missing_share']:.1%} | {c['unique']:,} | "
        f"{', '.join(c['issues']).replace('_', ' ')} |"
        for c in p["columns"][:200]
    ]
    return "\n".join([*lines, "", NOTE, ""])


def _bib(value: Any) -> str:
    text = " ".join(str(value).split()).replace("\\", "/")
    text = re.sub(r"([&%$#_{}])", r"\\\1", text)
    return text.replace("~", r"\~{}").replace("^", r"\^{}")


def _authors(publisher: str) -> str:
    """BibTeX separates people with "and". "Smith, Jane; Doe, John" keeps each family name in front.

    An organisation goes in braces, or BibTeX would split "World Bank" into a first and a last name.
    """
    people = [name.strip() for name in publisher.split(";" if ";" in publisher else ",") if name.strip()]
    if ";" not in publisher and any(len(name.split()) < 2 for name in people):
        people = [publisher]  # one "Family, Given" pair or a single word
    if len(people) == 1 and "," not in people[0]:
        return "{" + _bib(people[0]) + "}"
    return " and ".join(_bib(name) for name in people)


def bibtex(dataset: dict[str, Any], suffix: str = "") -> str:
    """A @misc entry with the facts the source states. Missing facts are left out, never invented."""
    year = (dataset.get("published_at") or dataset.get("updated_at") or "")[:4]
    key = re.sub(r"[^a-z0-9]+", "_", fold(dataset["name"]).lower()).strip("_")[:40] or "dataset"
    fields = [
        ("title", "{" + _bib(dataset["name"]) + "}"),
        ("author", _authors(dataset["publisher"]) if dataset.get("publisher") else None),
        ("year", year if year.isdigit() else None),
        ("howpublished", _bib(dataset["provider_label"])),
        ("doi", dataset.get("doi")),
        ("url", dataset["url"]),
        ("note", f"Licence: {_bib(dataset['license']['name'])}" if dataset["license"]["name"] else None),
    ]
    body = ",\n".join(f"  {name} = {{{value}}}" for name, value in fields if value)
    return f"@misc{{{dataset['provider']}_{key}{suffix},\n{body}\n}}\n"


def bibliography(datasets: list[dict[str, Any]]) -> str:
    """Entries with different keys. BibTeX stops at a repeated key, and popular names repeat."""
    seen: dict[str, int] = {}
    entries = []
    for dataset in datasets:
        entry = bibtex(dataset)
        key = entry[: entry.index(",")]
        seen[key] = seen.get(key, 0) + 1
        entries.append(entry if seen[key] == 1 else bibtex(dataset, f"_{seen[key]}"))
    return "\n".join(entries)


def collection_markdown(collection: dict[str, Any]) -> str:
    lines = [f"# {_cell(collection['name'])}", "", f"{len(collection['items'])} saved datasets", ""]
    for item in collection["items"]:
        d = item["dataset"]
        rows = f"{d['rows']:,}" if d["rows"] is not None else "not published"
        lines += [
            f"## [{_cell(d['name'])}]({d['url']})",
            "",
            f"- Source: {d['provider_label']}",
            f"- Records: {rows}",
            f"- Licence: {_cell(d['license']['name'])}",
            f"- Inspected: {'yes' if d['inspection'] != 'metadata_only' else 'no'}",
        ]
        if item["note"]:
            lines.append(f"- Note: {_cell(item['note'])}")
        lines.append("")
    return "\n".join([*lines, "---", "", NOTE, ""])


def collection_csv(collection: dict[str, Any]) -> str:
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out)
    writer.writerow(["name", "source", "url", "records", "features", "licence", "inspection", "note"])
    for item in collection["items"]:
        d = item["dataset"]
        row = [d["name"], d["provider_label"], d["url"], d["rows"], d["feature_count"]]
        row += [d["license"]["name"], d["inspection"], item["note"]]
        writer.writerow([_safe(value) for value in row])
    return out.getvalue()


def comparison_markdown(data: dict[str, Any]) -> str:
    items = data["datasets"]
    lines = [
        "# Dataset comparison",
        "",
        "| | " + " | ".join(_cell(i["dataset"]["name"]) for i in items) + " |",
        "|---|" + "---|" * len(items),
    ]
    for row in data["rows"]:
        lines.append(f"| {row['label']} | " + " | ".join(_cell(v) for v in row["values"]) + " |")
    lines += ["", "## Can they be combined?", ""]
    for pair in data["combinations"]:
        lines += [
            f"### {_cell(pair['left'])} + {_cell(pair['right'])}",
            "",
            f"{pair['verdict'].replace('_', ' ').capitalize()} (based on {pair['basis']}).",
            "",
        ]
        lines += [f"- {text}" for text in [*pair["notes"], *pair["problems"]]] + [""]
    return "\n".join([*lines, "---", "", NOTE, ""])
