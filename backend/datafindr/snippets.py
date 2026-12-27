"""Short Python examples that load a dataset with the source's own library.

The calls follow the published packages: ucimlrepo, scikit-learn, datasets, kagglehub, wbgapi,
tensorflow-datasets, statsmodels, vega_datasets, pmlb, torchvision, torchaudio and torch_geometric.
Nothing here is executed by the app.
"""

import json
import re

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


_READERS = {
    "csv": "pd.read_csv({url})",
    "parquet": "pd.read_parquet({url})",
    "json": "pd.read_json({url})",
    "jsonl": "pd.read_json({url}, lines=True)",
    "excel": "pd.read_excel({url})",
}


def _file(files: list[DatasetFile]) -> dict[str, str] | None:
    file = next((f for f in files if f.format in _READERS and f.url.startswith("https://")), None)
    if not file or not file.format:
        return None
    extra = {"parquet": " pyarrow", "excel": " openpyxl"}.get(file.format, "")
    call = _READERS[file.format].format(url="url")
    if re.search(r"\.tsv(?:\.gz)?$", file.url.split("?")[0].lower()):
        call = 'pd.read_csv(url, sep="\\t")'
    return {
        "title": "pandas",
        "install": f"pip install pandas{extra}",
        "code": f"import pandas as pd\n\nurl = {_quoted(file.url)}\nframe = {call}\nprint(frame.head())",
    }


def loading_code(record: DatasetRecord) -> list[dict[str, str]]:
    """Examples for this dataset, the source's own library first. Empty when none is certain."""
    if record.access == "restricted":
        return []
    return [example for example in (_source(record), _file(record.files)) if example]
