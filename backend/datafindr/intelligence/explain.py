"""Plain-language explanations, preparation steps and model candidates.

Every sentence is derived from a score, a metadata field or an inspection result. When there is no
evidence the text says so instead of filling the space.
"""

from typing import Any

from ..schemas import DatasetRecord, Evaluation, Understanding


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def explain(
    project: Understanding,
    record: DatasetRecord,
    evaluation: Evaluation,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    by_key = {d.key: d for d in evaluation.dimensions}
    strengths, weaknesses, limits = [], [], []
    for item in evaluation.dimensions:
        if item.score is None:
            continue
        lead = next((r for r in item.reasons if "not mentioned" not in r), None) or (
            item.reasons[0] if item.reasons else ""
        )
        if item.score >= 0.75:
            strengths.append(f"{item.label}: {lead}")
        elif item.score < 0.45:
            detail = (
                item.missing[0]
                if item.key == "documentation" and item.missing
                else (next((r for r in item.reasons if "not" in r), lead))
            )
            weaknesses.append(f"{item.label}: {detail}")
    limits += record.notices
    for key in ("quality", "sufficiency", "schema", "access", "task", "freshness"):
        limits += by_key[key].missing
    if record.license.category == "non_commercial":
        limits.append("The licence does not allow commercial use.")
    if project.sensitivity.value:
        limits.append(str(project.sensitivity.value))

    subject = next((m for m in by_key["relevance"].reasons if "appears" in m), None)
    good = []
    if subject:
        good.append(
            f"its documentation covers {project.concepts[0].name}"
            if project.concepts and project.concepts[0].name.lower() in subject.lower()
            else "its documentation mentions " + subject.split("”")[0].strip("“")
        )
    if (by_key["task"].score or 0) >= 0.75:
        good.append(f"it supports {str(project.task.value).replace('_', ' ')}")
    if (by_key["quality"].score or 0) >= 0.85:
        good.append("the inspected data is largely complete")
    if record.access == "direct" and record.license.category in {"open", "attribution"}:
        good.append("it is openly licensed and directly downloadable")
    elif record.access == "direct":
        good.append("it can be downloaded directly")
    if evaluation.relevance >= 0.35 and good:
        summary = f"Recommended because {_join(good)}."
    elif good:
        summary = f"A loose match: {_join(good)}, but it covers only part of the project."
    else:
        summary = "A weak match. It shares few terms with the project."
    if limits:
        summary += f" Check first: {limits[0][0].lower()}{limits[0][1:]}"

    return {
        "summary": summary,
        "strengths": strengths[:5],
        "weaknesses": weaknesses[:5],
        "limitations": list(dict.fromkeys(limits))[:6],
        "use_cases": use_cases(record),
        "preprocessing": preprocessing(project, profile, record.target),
        "models": model_candidates(project, record, profile),
        "assumptions": list(dict.fromkeys(a for d in evaluation.dimensions for a in d.assumptions)),
    }


def use_cases(record: DatasetRecord) -> list[str]:
    cases = [f"{task.replace('_', ' ').capitalize()} (listed by the provider)" for task in record.tasks]
    if not cases and record.target:
        cases.append(f"Supervised learning on the declared target “{record.target}”")
    if "time_series" in record.modalities and "forecasting" not in record.tasks:
        cases.append("Trend analysis over time")
    return cases[:5]


def preprocessing(
    project: Understanding | None, profile: dict[str, Any] | None, declared: str | None = None
) -> list[dict[str, str]]:
    """Suggestions only; the app never changes data. Empty until a file has been inspected."""
    if not profile:
        return []
    if profile.get("format") == "images":
        return _image_steps(project, profile)
    steps: list[dict[str, str]] = []

    def add(step: str, why: str) -> None:
        steps.append({"step": step, "why": why})

    columns = profile["columns"]

    def names(items: list[dict]) -> str:
        return ", ".join(c["name"] for c in items[:4]) + (" and others" if len(items) > 4 else "")

    target = target_column(project, profile, declared)
    suspects = [name for name, value in related_columns(profile, target or "") if value >= GIVES_AWAY]
    if suspects:
        add(
            "Check columns that may give the answer away",
            f"{', '.join(suspects[:4])} almost determines “{target}”. If it is only known afterwards, "
            "leave it out, or the results will look far better than they are.",
        )
    hidden = [c for c in columns if c.get("placeholders")]
    if hidden:
        marks = sorted({mark for c in hidden for mark in c["placeholders"]})
        add(
            "Turn hidden gaps into missing values",
            f"{names(hidden)} mark unknown values with {', '.join(f'“{mark}”' for mark in marks[:3])}.",
        )
    coded = [c for c in columns if c.get("code_for_unknown") is not None]
    if coded:
        listed = ", ".join(f"{c['name']} ({c['code_for_unknown']:g})" for c in coded[:4])
        add(
            "Check codes that may mean “unknown”",
            f"{listed}: this value repeats and lies far from all others.",
        )

    commas = [c for c in columns if "decimal_comma" in c["issues"]]
    if commas:
        add(
            "Read decimal commas as decimal points",
            f'{names(commas)} write numbers like 1,5. With pandas, use decimal="," when you load the file.',
        )
    units = [c for c in columns if "numbers_with_units" in c["issues"]]
    if units:
        add(
            "Remove currency and percent signs",
            f"{names(units)} hold values such as $1,200 or 45%.",
        )
    if profile["duplicate_rows"]:
        add(
            "Review duplicate rows",
            f"{profile['duplicate_rows']:,} rows are exact copies. Remove them "
            "only if they are errors, not repeated observations.",
        )
    useless = [c for c in columns if {"constant", "empty"} & set(c["issues"])]
    if useless:
        add("Drop columns without information", f"{names(useless)} never change.")
    mostly = [c for c in columns if "mostly_missing" in c["issues"]]
    if mostly:
        add("Decide whether to keep nearly empty columns", f"{names(mostly)} are more than 70% missing.")
    gaps = [c for c in columns if 0 < c["missing_share"] <= 0.7]
    if gaps:
        add(
            "Treat missing values",
            f"{len(gaps)} columns have gaps ({names(gaps)}). Fit any imputation on the training split only.",
        )
    texty = [c for c in columns if {"numbers_as_text", "mixed_types"} & set(c["issues"])]
    if texty:
        add("Fix data types", f"{names(texty)} store numbers as text or mix types.")
    cased = [c for c in columns if "inconsistent_case" in c["issues"]]
    if cased:
        add("Unify category spelling", f"{names(cased)} use different capitalisation for equal values.")
    labels = [c for c in columns if c["type"] in {"categorical", "boolean"}]
    if labels:
        add("Encode categories", f"{names(labels)} are categorical.")
    repeats = repeated_columns(profile, target)
    if repeats:
        shown = ", ".join(f"{a} and {b}" for a, b in repeats[:3])
        add(
            "Keep one of each repeated pair",
            f"{shown} carry almost the same information, which makes linear models unstable.",
        )
    ids = [c for c in columns if c["type"] == "identifier"]
    if ids:
        add("Exclude identifiers from the features", f"{names(ids)} are unique per row.")
    scales = [c for c in columns if c["type"] in {"integer", "float"} and c["stats"]]
    spans = [abs(c["stats"]["max"] or 0) for c in scales if c["stats"]["max"]]
    if len(spans) > 1 and max(spans) / max(min(spans), 1e-9) > 100:
        add(
            "Scale numeric columns",
            "Ranges differ by more than 100 times, which matters for linear "
            "models, SVMs, k-NN and neural networks.",
        )
    balance = target_balance(project, profile, declared)
    if balance and balance["ratio"] > 3:
        add(
            "Handle class imbalance",
            f"The largest class of “{balance['column']}” is "
            f"{balance['ratio']:.1f} times the smallest. Use stratified splits and suitable metrics.",
        )
    ordered = (project and project.task.value == "forecasting") or any(
        c["type"] == "datetime" for c in columns
    )
    add(
        "Split before fitting",
        "Use a time-ordered split so the future never leaks into training."
        if ordered
        else "Hold out validation and test sets, stratified by class where that applies.",
    )
    return steps


def _image_steps(project: Understanding | None, profile: dict[str, Any]) -> list[dict[str, str]]:
    columns = {c["name"]: c for c in profile["columns"]}
    steps = []
    if profile["duplicate_rows"]:
        why = f"{profile['duplicate_rows']:,} pictures have a twin in the same folder. Keep one of each."
        steps.append({"step": "Remove duplicate pictures", "why": why})
    if columns["width"]["missing"]:
        why = f"{columns['width']['missing']:,} files could not be read as pictures."
        steps.append({"step": "Check damaged files", "why": why})
    if max(columns["width"]["unique"], columns["height"]["unique"]) > 1:
        why = "The pictures have different sizes. Resize or crop them to one input size."
        steps.append({"step": "Unify the size", "why": why})
    balance = target_balance(project, profile)
    if balance and balance["ratio"] > 3:
        why = f"The largest folder has {balance['ratio']:.1f} times as many pictures as the smallest."
        steps.append({"step": "Handle class imbalance", "why": why})
    why = "Keep pictures of the same person, place or object in one split, so no near-copy leaks."
    return [*steps, {"step": "Split before training", "why": why}]


def target_column(
    project: Understanding | None, profile: dict[str, Any], declared: str | None = None
) -> str | None:
    """The column to predict: the declared target, or the one named like the project's target."""
    from ..text import tokens

    names = [column["name"] for column in profile["columns"]]
    listed = {name.strip().lower() for name in (declared or "").split(",") if name.strip()}
    if match := next((name for name in names if name.lower() in listed), None):
        return match
    wanted = set(tokens(str(project.target.value))) if project and project.target.value else set()
    if not wanted:
        return None
    return next((name for name in names if wanted <= set(tokens(name.replace("_", " ")))), None)


GIVES_AWAY = 0.97


def related_columns(profile: dict[str, Any], name: str) -> list[tuple[str, float]]:
    """Columns that go together with `name`, the strongest first."""
    table = profile.get("relations")
    if not table or name not in table["columns"]:
        return []
    row = table["values"][table["columns"].index(name)]
    pairs = [(other, value) for other, value in zip(table["columns"], row, strict=True) if value is not None]
    return sorted(pairs, key=lambda pair: -pair[1])


def repeated_columns(profile: dict[str, Any], skip: str | None = None) -> list[tuple[str, str]]:
    """Pairs of columns that carry almost the same information."""
    table = profile.get("relations")
    if not table:
        return []
    names = table["columns"]
    return [
        (names[j], names[i])
        for i in range(len(names))
        for j in range(i)
        if (table["values"][i][j] or 0) >= GIVES_AWAY and skip not in (names[i], names[j])
    ]


def target_balance(
    project: Understanding | None, profile: dict[str, Any], declared: str | None = None
) -> dict[str, Any] | None:
    """Class distribution of the declared target, or of a column matching the project's target."""
    from ..text import tokens

    wanted = set(tokens(str(project.target.value))) if project and project.target.value else set()
    listed = {name.strip().lower() for name in (declared or "").split(",") if name.strip()}
    for column in profile["columns"]:
        name = column["name"].lower()
        if not column["top_values"] or not 2 <= column["unique"] <= 10:
            continue
        labels = profile.get("format") == "images" and name == "folder"
        if labels or name in listed or (wanted and wanted <= set(tokens(name.replace("_", " ")))):
            counts = [value["count"] for value in column["top_values"]]
            return {
                "column": column["name"],
                "classes": column["top_values"],
                "ratio": round(max(counts) / max(min(counts), 1), 2),
            }
    return None


def model_candidates(
    project: Understanding, record: DatasetRecord, profile: dict[str, Any] | None
) -> list[dict[str, str]]:
    """Model families worth testing. Candidates, not promises about results."""
    task = project.task.value
    modality = project.modality.value or next(iter(record.modalities), None)
    rows = profile["verified_rows"] if profile and profile.get("verified_rows") else record.rows
    if (
        not task
        or not modality
        or (record.modalities and modality not in record.modalities and modality != "time_series")
    ):
        return []
    out: list[tuple[str, str]] = []
    if modality in {"tabular", "time_series"} and task in {
        "classification",
        "regression",
        "anomaly_detection",
    }:
        linear = "Logistic regression" if task != "regression" else "Regularised linear regression"
        out += [
            (linear, "A fast, interpretable baseline."),
            ("Random forest", "Handles mixed columns with little preparation."),
        ]
        if rows is None or rows >= 500:
            out.append(("Gradient boosting", "Usually strong on structured data; needs careful validation."))
        if task == "anomaly_detection":
            out.append(("Isolation forest", "Works when few or no anomalies are labelled."))
    elif task == "forecasting":
        out += [
            ("Seasonal naive and exponential smoothing", "Baselines every forecast should beat."),
            ("ARIMA family", "Suited to single, regularly spaced series."),
            ("Gradient boosting on lag features", "Uses extra variables next to the history."),
        ]
        if rows and rows >= 10_000:
            out.append(
                ("Recurrent or temporal convolution networks", "The history is long enough to try them.")
            )
    elif task == "clustering":
        out += [
            ("k-means", "Simple baseline for scaled numeric columns."),
            ("HDBSCAN", "Finds uneven groups and marks noise."),
        ]
    elif task == "recommendation":
        out += [
            ("Matrix factorisation", "Standard baseline for user-item ratings."),
            ("Item-based neighbours", "Easy to explain."),
        ]
    elif modality == "image":
        out += [
            ("Fine-tuned convolutional network", "Transfer learning suits limited labelled images."),
            ("Vision transformer", "Worth testing with larger datasets or strong pretraining."),
        ]
    elif modality == "text":
        out += (
            [("TF-IDF with a linear model", "Strong, cheap baseline for text classification.")]
            if task == "classification"
            else []
        )
        out.append(("Fine-tuned transformer", "Pretrained language models fit this task."))
    elif modality == "audio":
        out.append(("Pretrained speech or audio encoder", "Fine-tuning needs less labelled audio."))
    note = "" if rows else " The record count is unknown, so check it first."
    return [{"model": name, "why": why + note} for name, why in out]
