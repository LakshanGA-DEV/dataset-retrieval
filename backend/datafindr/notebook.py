"""A starter notebook for one dataset: load, look, clean, split and beat a trivial baseline.

It is written from what is known about the dataset. Steps that need knowledge nobody has given are left
as clearly marked choices. The app writes the notebook; it never runs it.
"""

import json
from typing import Any

from .intelligence.explain import GIVES_AWAY, related_columns, target_column
from .schemas import DatasetRecord, Understanding
from .snippets import loading_code

# How to get one table from what each library returns. Sources that are missing here return pictures,
# sound, graphs or text collections, for which a single table makes no sense.
_AS_FRAME = {
    "pandas": "",
    "pmlb": "",
    "statsmodels": "",
    "vega_datasets": "",
    "ucimlrepo": "import pandas as pd\n\nframe = pd.concat([X, y], axis=1)",
    "scikit-learn:openml": "frame = dataset.frame",
    "Hugging Face datasets": "frame = next(iter(dataset.values())).to_pandas()",
}


def _lines(text: str) -> list[str]:
    return text.strip("\n").splitlines(keepends=True)


def _text(text: str) -> dict[str, Any]:
    return {"cell_type": "markdown", "metadata": {}, "source": _lines(text)}


def _code(text: str) -> dict[str, Any]:
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": _lines(text),
    }


def _plain(value: Any) -> str:
    """Text from a source, safe inside Markdown: no headings, HTML or links can be smuggled in."""
    text = " ".join(str(value).split())
    for mark in "\\`*_[]<>#|":
        text = text.replace(mark, " ")
    return " ".join(text.split())


def _loader(record: DatasetRecord, inspected: bool) -> tuple[dict[str, str], str | None] | None:
    examples = loading_code(record)
    if inspected:
        # Column names and gaps are known for the file, which can differ from what the library returns.
        examples.sort(key=lambda example: example["title"] != "pandas")
    for example in examples:
        key = example["title"]
        if key == "scikit-learn" and record.provider == "openml":
            key = "scikit-learn:openml"
        if key in _AS_FRAME:
            return example, _AS_FRAME[key]
    return (examples[0], None) if examples else None


def _header(record: DatasetRecord, label: str) -> str:
    facts = [f"- Source: [{_plain(label)}]({record.url})"]
    facts.append(
        f"- Licence: {_plain(record.license.name) if record.license.name else 'not stated, ask the publisher'}"
    )
    if record.publisher:
        facts.append(f"- Publisher: {_plain(record.publisher)}")
    if record.doi:
        facts.append(f"- DOI: {_plain(record.doi)}")
    if record.access_note:
        facts.append(f"- Note: {_plain(record.access_note)}")
    return f"# {_plain(record.name)}\n\n" + "\n".join(facts) + "\n\nStarter notebook written by DataFindr."


def _cleaning(profile: dict[str, Any] | None) -> str:
    lines = []
    for column in (profile or {}).get("columns", []):
        name = json.dumps(column["name"], ensure_ascii=False)
        if marks := column.get("placeholders"):
            wanted = json.dumps(["" if mark == "empty text" else mark for mark in marks], ensure_ascii=False)
            lines.append(
                f"frame[{name}] = frame[{name}].mask(frame[{name}].astype(str).str.strip().isin({wanted}))"
            )
            if column["type"] in {"integer", "float"} and "decimal_comma" not in column["issues"]:
                lines.append(f'frame[{name}] = pd.to_numeric(frame[{name}], errors="coerce")')
        if "decimal_comma" in column["issues"]:
            lines.append(
                f'frame[{name}] = pd.to_numeric(frame[{name}].astype(str).str.replace(",", "."), errors="coerce")'
            )
        if (code := column.get("code_for_unknown")) is not None:
            lines.append(
                f"# {name} repeats {code:g}, which may mean “unknown”. Check the documentation, then use:"
            )
            lines.append(f"# frame[{name}] = frame[{name}].mask(frame[{name}] == {code:g})")
    return "\n".join(lines[:80])


def _table_cells(
    record: DatasetRecord, project: Understanding | None, profile: dict[str, Any] | None
) -> list[dict[str, Any]]:
    cells = [
        _text("## Look at the data"),
        _code(
            "import pandas as pd\n\nprint(frame.shape)\n"
            'summary = pd.DataFrame({"type": frame.dtypes.astype(str), "missing": frame.isna().sum(), '
            '"unique": frame.nunique()})\nsummary'
        ),
    ]
    cleaning = _cleaning(profile)
    if cleaning:
        cells += [
            _text("## Turn hidden gaps into missing values\n\nFound when DataFindr inspected the file."),
            _code(cleaning),
        ]
    task = str(project.task.value) if project and project.task.value else None
    target = target_column(project, profile, record.target) if profile else None
    if target is None and record.target and "," not in record.target:
        target = record.target
    if task == "clustering":
        return [*cells, *_clusters()]
    if task not in {None, "classification", "regression", "anomaly_detection", "forecasting"}:
        return cells
    cells.append(_text("## Choose what to predict"))
    if target:
        cells.append(_code(f"target = {json.dumps(target, ensure_ascii=False)}"))
    else:
        numeric = task in {"regression", "forecasting"}
        guess = 'frame.select_dtypes("number").columns[-1]' if numeric else "frame.columns[-1]"
        cells.append(
            _code(
                "# The source names no target, so pick the column you want to predict.\n"
                f"target = {guess}\nprint(target)"
            )
        )
    leaks = [name for name, value in related_columns(profile or {}, target or "") if value >= GIVES_AWAY]
    if leaks:
        cells += [
            _text(
                "These columns almost determine the target. If they are only known afterwards, a model that uses "
                "them looks far better than it is. Remove a name from the list to keep the column."
            ),
            _code(f"leaks = {json.dumps(leaks, ensure_ascii=False)}\nframe = frame.drop(columns=leaks)"),
        ]
    if task == "forecasting":
        dates = [c for c in (profile or {}).get("columns", []) if c["type"] == "datetime"]
        return [*cells, *_forecast(dates[0]["name"] if dates else None)]
    return [*cells, *_model(task)]


def _model(task: str | None) -> list[dict[str, Any]]:
    decide = {
        "classification": "classes = True",
        "anomaly_detection": "classes = True",
        "regression": "classes = False",
    }.get(
        task or "",
        "classes = not pd.api.types.is_numeric_dtype(frame[target]) or frame[target].nunique() <= 10",
    )
    return [
        _text(
            "## Split first, then compare with a trivial baseline\n\n"
            "Everything that learns from data sits inside the pipeline, so nothing leaks from the test rows. "
            "A model is only useful when it clearly beats the baseline."
        ),
        _code(
            "from sklearn.compose import make_column_selector, make_column_transformer\n"
            "from sklearn.dummy import DummyClassifier, DummyRegressor\n"
            "from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor\n"
            "from sklearn.metrics import balanced_accuracy_score, mean_absolute_error\n"
            "from sklearn.model_selection import train_test_split\n"
            "from sklearn.pipeline import make_pipeline\n"
            "from sklearn.preprocessing import OrdinalEncoder\n\n"
            f"{decide}\n"
            "rows = frame.dropna(subset=[target]).drop_duplicates()\n"
            "X, y = rows.drop(columns=[target]), rows[target]\n"
            "enough = classes and y.value_counts().min() >= 2\n"
            "X_train, X_test, y_train, y_test = train_test_split(\n"
            "    X, y, test_size=0.2, random_state=0, stratify=y if enough else None\n"
            ")"
        ),
        _code(
            'words = make_column_selector(dtype_exclude="number")\n'
            'encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1, encoded_missing_value=-1)\n'
            'prepare = make_column_transformer((encoder, words), remainder="passthrough")\n'
            "model = HistGradientBoostingClassifier(random_state=0) if classes else HistGradientBoostingRegressor(random_state=0)\n"
            'baseline = DummyClassifier() if classes else DummyRegressor(strategy="median")\n'
            "score = balanced_accuracy_score if classes else mean_absolute_error\n"
            'name = "balanced accuracy (higher is better)" if classes else "mean absolute error (lower is better)"\n\n'
            'for label, estimator in (("baseline", baseline), ("gradient boosting", make_pipeline(prepare, model))):\n'
            "    estimator.fit(X_train, y_train)\n"
            '    print(f"{label}: {name} = {score(y_test, estimator.predict(X_test)):.3f}")'
        ),
    ]


def _forecast(date: str | None) -> list[dict[str, Any]]:
    find = (
        f"when = frame[{json.dumps(date, ensure_ascii=False)}]"
        if date
        else "# Check this guess: when was each value measured?\n"
        'if {"year", "month", "day"} <= set(frame.columns):\n'
        '    when = frame[[c for c in ("year", "month", "day", "hour") if c in frame.columns]]\n'
        "else:\n"
        '    likely = [c for c in frame.columns if any(w in str(c).lower() for w in ("date", "time", "year"))]\n'
        "    when = frame[(likely or list(frame.columns))[0]]\n"
        "print(when.head(3))"
    )
    return [
        _text(
            "## Keep the order of time\n\nThe last fifth of the period is the test set, so the future never "
            "helps to predict the past. Repeating an earlier value is the baseline to beat. If the table holds "
            "several places or products, keep one of them first."
        ),
        _code(
            f"{find}\n"
            "# As text first, so that a number such as 20240131 or 2024 is read as a date.\n"
            "when = when if isinstance(when, pd.DataFrame) else when.astype(str)\n"
            'table = pd.DataFrame({"when": pd.to_datetime(when, errors="coerce"), "now": frame[target].astype(float)})\n'
            'table = table.dropna().sort_values("when", kind="stable").reset_index(drop=True)\n'
            "cut = int(len(table) * 0.8)\n"
            "for lag in (1, 7, 12):\n"
            '    error = (table["now"] - table["now"].shift(lag)).iloc[cut:].abs().mean()\n'
            '    print(f"repeat the value {lag} steps back: mean absolute error = {error:.3f}")'
        ),
        _code(
            "from sklearn.ensemble import HistGradientBoostingRegressor\n"
            "from sklearn.metrics import mean_absolute_error\n\n"
            "# The model learns the change since the last value, because trees cannot go beyond values seen before.\n"
            "lags = [1, 2, 3, 7, 12]\n"
            "for lag in lags:\n"
            '    table[f"change_{lag}"] = table["now"].shift(1) - table["now"].shift(lag + 1)\n'
            'table["last"] = table["now"].shift(1)\n'
            "table = table.dropna()\n"
            "cut = int(len(table) * 0.8)\n"
            'X, change = table[[f"change_{lag}" for lag in lags]], table["now"] - table["last"]\n'
            "model = HistGradientBoostingRegressor(random_state=0).fit(X.iloc[:cut], change.iloc[:cut])\n"
            'guess = table["last"].iloc[cut:] + model.predict(X.iloc[cut:])\n'
            'error = mean_absolute_error(table["now"].iloc[cut:], guess)\n'
            'print(f"gradient boosting on earlier changes: mean absolute error = {error:.3f}")'
        ),
    ]


def _clusters() -> list[dict[str, Any]]:
    return [
        _text("## Group similar rows\n\nThe silhouette score compares numbers of groups. Higher is clearer."),
        _code(
            "from sklearn.cluster import KMeans\n"
            "from sklearn.metrics import silhouette_score\n"
            "from sklearn.preprocessing import StandardScaler\n\n"
            'numbers = StandardScaler().fit_transform(frame.select_dtypes("number").dropna())\n'
            "for groups in range(2, 8):\n"
            "    labels = KMeans(groups, n_init=10, random_state=0).fit_predict(numbers)\n"
            "    print(groups, round(silhouette_score(numbers, labels, sample_size=min(2000, len(numbers)), random_state=0), 3))"
        ),
    ]


def starter_notebook(
    record: DatasetRecord,
    label: str,
    project: Understanding | None = None,
    profile: dict[str, Any] | None = None,
    models: list[dict[str, str]] | None = None,
) -> str | None:
    """The notebook as JSON, or None when no loading code is known for the dataset."""
    loader = _loader(record, profile is not None)
    if loader is None:
        return None
    example, as_frame = loader
    tabular = as_frame is not None and not (
        record.modalities and not {"tabular", "time_series", "geospatial"} & set(record.modalities)
    )
    packages = example["install"].removeprefix("pip install ").split()
    if tabular:
        packages += [p for p in ("pandas", "scikit-learn") if p not in packages]
    cells = [
        _text(_header(record, label)),
        _code(f"%pip install -q {' '.join(packages)}"),
        _text("## Load"),
        _code(example["code"] + (f"\n\n{as_frame}" if tabular and as_frame else "")),
    ]
    if tabular:
        cells += _table_cells(record, project, profile)
    if models:
        ideas = "\n".join(f"- **{_plain(m['model'])}**: {_plain(m['why'])}" for m in models)
        cells.append(_text(f"## Worth trying next\n\n{ideas}"))
    if project:
        cells.append(_text(f"Written for the project “{_plain(project.title)}”."))
    for number, cell in enumerate(cells):
        cell["id"] = f"cell-{number}"
    book = {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    return json.dumps(book, ensure_ascii=False, indent=1) + "\n"
