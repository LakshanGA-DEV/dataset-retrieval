"""Research gaps: which project needs the discovered datasets do not meet."""

from typing import Any

from ..schemas import DatasetRecord, Evaluation, ProviderRunOut, Understanding

USEFUL = 0.35  # relevance needed before a dataset counts as a match


def find_gaps(
    project: Understanding, results: list[tuple[DatasetRecord, Evaluation]], runs: list[ProviderRunOut]
) -> dict[str, Any]:
    answered = [run.label for run in runs if run.status in {"success", "partial"}]
    silent = [run.label for run in runs if run.status not in {"success", "partial"}]
    matches = [(r, e) for r, e in results if e.relevance >= USEFUL]
    gaps: list[dict[str, str]] = []

    def add(need: str, finding: str, suggestion: str, severity: str = "medium") -> None:
        gaps.append({"requirement": need, "finding": finding, "suggestion": suggestion, "severity": severity})

    if not answered:
        outcome = "not_searched"
        headline = "No source could be searched, so nothing can be said about available datasets."
    elif not results:
        outcome = "no_results"
        headline = (
            "The sources that answered returned nothing. This does not mean that no suitable dataset exists."
        )
    elif not matches:
        outcome = "no_match"
        headline = (
            "The sources returned datasets, but none covers the project's main subject. This "
            "does not mean that no suitable dataset exists."
        )
    else:
        outcome = "matches"
        headline = ""

    if matches:
        records = [r for r, _ in matches]
        dims = [{d.key: d for d in e.dimensions} for _, e in matches]
        total = len(matches)
        if project.labels_required.value and not any(
            r.target or r.tasks or any(f.role == "target" for f in r.features) for r in records
        ):
            add(
                "Labelled target",
                "No match declares a target column or a task.",
                "Inspect the top files for a usable target, or plan a labelling step.",
                "high",
            )
        elif project.task.value and not any((d["task"].score or 0) >= 0.75 for d in dims):
            add(
                "Task support",
                f"No match clearly supports {str(project.task.value).replace('_', ' ')}.",
                "Consider a related task or derive the target from existing columns.",
                "high",
            )
        if (
            project.modality.value
            and all(r.modalities for r in records)
            and not any(project.modality.value in r.modalities for r in records)
        ):
            add(
                "Data type",
                f"No match offers {str(project.modality.value).replace('_', ' ')} data.",
                "Change the data type in the interpretation, or combine sources.",
                "high",
            )
        sizes = [r.rows for r in records if r.rows]
        wanted = project.min_rows.value
        if wanted and sizes and max(sizes) < wanted:
            add(
                "Dataset size",
                f"The largest match has {max(sizes):,} records; you asked for {wanted:,}.",
                "Combine compatible datasets, augment the data or collect more.",
                "high",
            )
        elif not sizes:
            add(
                "Dataset size",
                "No match publishes a record count.",
                "Run an inspection on the leading candidates to verify their size.",
            )
        place = str(project.geography.value or "")
        if place and project.geography.confidence == "stated":
            parts = [p.strip().lower() for p in place.split(",")]
            found = [
                r
                for r in records
                if any(p in " ".join([r.name, r.description or "", r.geography or ""]).lower() for p in parts)
            ]
            if not found:
                add(
                    "Geographic coverage",
                    f"No match mentions {place}.",
                    "Look for a national statistics portal or collect local data. Models trained on "
                    "other regions may not transfer.",
                    "high",
                )
        if project.time_period.confidence == "stated" and not any(r.time_coverage for r in records):
            add(
                "Time period",
                f"Coverage of {project.time_period.value} is not documented by any match.",
                "Inspect the date columns before relying on these datasets.",
            )
        dated = [d["freshness"].score for d in dims if d["freshness"].score is not None]
        if project.task.value == "forecasting" and dated and max(dated) < 0.4:
            add(
                "Recent data",
                "Every dated match is several years old.",
                "Look for a source that is still updated.",
            )
        if all(r.access == "restricted" for r in records):
            add(
                "Open access",
                "Every match has restricted access.",
                "Request access or widen the topic.",
                "high",
            )
        if not any(
            r.license.category in {"open", "attribution", "share_alike", "non_commercial"} for r in records
        ):
            add(
                "Clear licence",
                "No match states a recognised licence.",
                "Ask the publisher before reusing the data, above all commercially.",
            )
        if not any((d["documentation"].score or 0) >= 0.6 for d in dims):
            add(
                "Documentation",
                "No match is well documented.",
                "Plan time to verify column meanings with the source.",
            )
        high = [g for g in gaps if g["severity"] == "high"]
        headline = f"{total} dataset{'s' if total != 1 else ''} cover the subject. " + (
            f"{len(high)} important requirement{'s are' if len(high) != 1 else ' is'} not met."
            if high
            else "No major requirement is unmet."
            if gaps
            else "No unmet requirement was found."
        )
    alternatives = [
        f"Search for “{term}”." for concept in project.concepts[:1] for term in concept.terms[1:4]
    ]
    collect = []
    if outcome != "matches" or any(g["severity"] == "high" for g in gaps):
        features = ", ".join((project.input_features.value or [])[:5])
        target = project.target.value
        if features or target:
            collect.append(
                "If you collect data yourself, record "
                + " and ".join(filter(None, [features, f"the target “{target}”" if target else None]))
                + "."
            )
        if project.sensitivity.value:
            collect.append(str(project.sensitivity.value))
    return {
        "outcome": outcome,
        "headline": headline,
        "gaps": gaps,
        "unsupported_assumptions": project.assumptions,
        "alternatives": alternatives,
        "collection_advice": collect,
        "searched": answered,
        "not_searched": silent,
    }
