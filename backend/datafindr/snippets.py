"""Short Python examples that load a dataset with the source's own library.

The calls follow the published packages: ucimlrepo, scikit-learn, datasets, kagglehub, wbgapi,
tensorflow-datasets, statsmodels, vega_datasets, pmlb, torchvision, torchaudio and torch_geometric.
Nothing here is executed by the app.
"""

import json
import re
from typing import Any

from .schemas import DatasetFile, DatasetRecord

_SAFE_ID = re.compile(r"[\w./ -]{1,200}")


def _quoted(value: str) -> str:
    """A Python string literal, so text from a source can never become code."""
    return json.dumps(value, ensure_ascii=False)


_TORCH = {
    "torchvision": ("torchvision", "torch torchvision"),
    "torchaudio": ("torchaudio", "torch torchaudio"),
    "torch_geometric": ("PyTorch Geometric", "torch torch_geometric"),
}


def _library(record: DatasetRecord) -> dict[str, str] | None:
    origin, _, name = record.external_id.partition("/")
    if not re.fullmatch(r"[\w.-]+", name):
        return None
    if origin == "tfds":
        return {
            "title": "TensorFlow Datasets",
            "install": "pip install tensorflow-datasets tensorflow",
            "code": "import tensorflow_datasets as tfds\n\n"
            f"splits, info = tfds.load({_quoted(name)}, with_info=True)\nprint(info)",
        }
    if origin == "sklearn":
        function = record.url.rsplit("/", 1)[-1].removeprefix("sklearn.datasets.").removesuffix(".html")
        if not re.fullmatch(r"(load|fetch)_\w+", function):
            return None
        return {
            "title": "scikit-learn",
            "install": "pip install scikit-learn",
            "code": f"from sklearn.datasets import {function}\n\n"
            f"data = {function}()\nprint(data.DESCR[:1000])",
        }
    if origin == "statsmodels" and name.isidentifier():
        return {
            "title": "statsmodels",
            "install": "pip install statsmodels",
            "code": f"from statsmodels.datasets import {name}\n\n"
            f"frame = {name}.load_pandas().data\nprint(frame.head())",
        }
    if origin == "vega":
        return {
            "title": "vega_datasets",
            "install": "pip install vega_datasets",
            "code": f"from vega_datasets import data\n\nframe = data({_quoted(name)})\nprint(frame.head())",
        }
    if origin == "pmlb":
        return {
            "title": "pmlb",
            "install": "pip install pmlb",
            "code": "from pmlb import fetch_data\n\n"
            f"frame = fetch_data({_quoted(name)})\nprint(frame.head())",
        }
    call = str(record.raw.get("call") or "")
    if origin in _TORCH and re.fullmatch(r'\w+\(root="data"(, download=True)?\)', call):
        title, install = _TORCH[origin]
        return {
            "title": title,
            "install": f"pip install {install}",
            "code": f"from {origin}.datasets import {call.partition('(')[0]}\n\n"
            f"dataset = {call}\nprint(len(dataset), dataset[0])",
        }
    return None


def _source(record: DatasetRecord) -> dict[str, str] | None:
    identifier = record.external_id
    if not _SAFE_ID.fullmatch(identifier):
        return None
    if record.provider == "library":
        return _library(record)
    if record.provider == "uci" and identifier.isdigit():
        return {
            "title": "ucimlrepo",
            "install": "pip install ucimlrepo",
            "code": "from ucimlrepo import fetch_ucirepo\n\n"
            f"dataset = fetch_ucirepo(id={identifier})\n"
            "X, y = dataset.data.features, dataset.data.targets\nprint(X.head())",
        }
    if record.provider == "openml" and identifier.isdigit():
        return {
            "title": "scikit-learn",
            "install": "pip install scikit-learn pandas",
            "code": "from sklearn.datasets import fetch_openml\n\n"
            f"dataset = fetch_openml(data_id={identifier}, as_frame=True)\nprint(dataset.frame.head())",
        }
    if record.provider == "huggingface":
        return {
            "title": "Hugging Face datasets",
            "install": "pip install datasets",
            "code": "from datasets import load_dataset\n\n"
            f"dataset = load_dataset({_quoted(identifier)})\nprint(dataset)",
        }
    if record.provider == "kaggle":
        return {
            "title": "kagglehub",
            "install": "pip install kagglehub",
            "code": "import kagglehub\n\n"
            f"folder = kagglehub.dataset_download({_quoted(identifier)})\nprint(folder)",
        }
    if record.provider == "worldbank":
        return {
            "title": "wbgapi",
            "install": "pip install wbgapi pandas",
            "code": "import wbgapi as wb\n\n"
            f"frame = wb.data.DataFrame({_quoted(identifier)}, labels=True)\nprint(frame.head())",
        }
    return None


_READERS = ("csv", "parquet", "json", "jsonl", "excel")


def _value(value: object) -> str:
    if isinstance(value, str):
        return _quoted(value)
    if isinstance(value, list):
        return f"[{', '.join(map(_value, value))}]"
    return repr(value)


def file_code(source: str, kind: str, reading: dict[str, Any], local: bool = False) -> dict[str, str] | None:
    """pandas code that reads a file in the way that worked during its inspection."""
    member, gzipped = reading.get("member"), reading.get("compression") == "gzip"
    simple = not reading.get("key") and not reading.get("flatten")
    name = "path" if local else "url"
    imports, lines = [], [f"{name} = {_quoted(source)}"]
    raw = f'open({name}, "rb").read()' if local else f"urlopen({name}).read()"
    place = name
    if member:
        imports += ["import io", "import zipfile"]
        lines += [f"archive = zipfile.ZipFile(io.BytesIO({raw}))"]
        place = f"archive.open({_quoted(member)})"
        raw = f"{place}.read()"
    elif gzipped:
        raw = f"gzip.decompress({raw})"
    packed = ['compression="gzip"'] if gzipped and not member else []
    if kind in {"csv", "arff"}:
        arguments = [place]
        for key, value in (reading.get("options") or {}).items():
            arguments.append(f"{key}={_value(value)}")
        if count := reading.get("numbered"):
            arguments.append(f'names=[f"column_{{i}}" for i in range(1, {int(count) + 1})]')
        call = f"pd.read_csv({', '.join(arguments + packed)})"
        if reading.get("drop_empty"):
            call += '.dropna(axis="columns", how="all")'
    elif kind in {"json", "jsonl"} and simple:
        call = f"pd.read_json({', '.join([place, *(['lines=True'] if kind == 'jsonl' else []), *packed])})"
    elif kind in {"json", "jsonl"}:
        imports += ["import json", *(["import gzip"] if gzipped and not member else [])]
        if kind == "jsonl":
            lines.append(f"records = [json.loads(line) for line in {raw}.splitlines() if line.strip()]")
        else:
            key = reading.get("key")
            lines.append(f"records = json.loads({raw}){f'[{_quoted(key)}]' if key else ''}")
        call = "pd.json_normalize(records, max_level=1)"
    elif kind == "parquet":
        call = f"pd.read_parquet({f'io.BytesIO({raw})' if member else place})"
    elif kind == "excel":
        call = f"pd.read_excel({f'io.BytesIO({raw})' if member else place})"
    else:
        return None
    if any("urlopen(" in line for line in lines):
        imports.append("from urllib.request import urlopen")
    imports.sort(key=lambda line: (line.startswith("from"), line))
    extra = {"parquet": " pyarrow", "excel": " openpyxl"}.get(kind, "")
    head = "\n".join(imports) + "\n\n" if imports else ""
    body = "\n".join([*lines, f"frame = {call}", "print(frame.head())"])
    return {
        "title": "pandas",
        "install": f"pip install pandas{extra}",
        "code": f"{head}import pandas as pd\n\n{body}",
    }


def _file(files: list[DatasetFile], profile: dict[str, Any] | None) -> dict[str, str] | None:
    # The inspected file is known to be readable, and how.
    if profile and profile.get("reading") is not None and str(profile.get("file_url")).startswith("https://"):
        return file_code(profile["file_url"], profile["format"], profile["reading"])
    file = next((f for f in files if f.format in _READERS and f.url.startswith("https://")), None)
    if not file or not file.format:
        return None
    options = {"sep": "\t"} if re.search(r"\.tsv(?:\.gz)?$", file.url.split("?")[0].lower()) else {}
    return file_code(file.url, file.format, {"options": options})


def loading_code(record: DatasetRecord, profile: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Examples for this dataset, the source's own library first. Empty when none is certain."""
    if record.access == "restricted":
        return []
    return [example for example in (_source(record), _file(record.files, profile)) if example]
