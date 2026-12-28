"""Builds the bundled "Open Library Catalogs" index from open-source packages.

Reads the dataset documentation that ships inside TensorFlow Datasets (Apache-2.0), scikit-learn,
statsmodels, torchvision and torchaudio (BSD), vega_datasets, PyTorch Geometric and PMLB (MIT). Only
metadata is kept: names, descriptions, tags, counts and links. No dataset rows are copied.

    python scripts/build_library_index.py --packages DIR --out backend/datafindr/data/library.json

DIR holds one unpacked wheel per package (tensorflow_datasets/, scikit_learn/, statsmodels/,
vega_datasets/, torchvision/, torchaudio/, torch_geometric/) and a checkout of the PMLB repository in
pmlb/. PyYAML is needed to read the PMLB metadata.
"""

import argparse
import ast
import csv
import json
import re
from pathlib import Path

import yaml

LIMIT = 1400
EMAIL = r"\s*[<(]?[\w.%+-]+@[A-Za-z0-9-]+\.[A-Za-z.]*[A-Za-z][>)]?"
TASKS = {
    "text-classification": "classification",
    "image-classification": "classification",
    "audio-classification": "classification",
    "sentiment-analysis": "classification",
    "natural-language-inference": "classification",
    "tabular-classification": "classification",
    "toxicity": "classification",
    "face-recognition": "classification",
    "object-detection": "object_detection",
    "image-segmentation": "image_segmentation",
    "summarization": "summarization",
    "text-summarization": "summarization",
    "translation": "translation",
    "machine-translation": "translation",
    "question-answering": "question_answering",
    "reading-comprehension": "question_answering",
    "conditional-text-generation": "text_generation",
    "language-modelling": "text_generation",
    "language-modeling": "text_generation",
    "speech-recognition": "speech_recognition",
    "speech-to-text": "speech_recognition",
    "reinforcement-learning": "reinforcement_learning",
    "imitation-learning": "reinforcement_learning",
    "anomaly-detection": "anomaly_detection",
    "recommendation": "recommendation",
    "regression": "regression",
    "time-series-forecasting": "forecasting",
}
MODALITY = {
    "text": "text",
    "image": "image",
    "audio": "audio",
    "video": "video",
    "graph": "graph",
    "time-series": "time_series",
    "tabular": "tabular",
    "trajectory": "time_series",
}
FOLDER_MODALITY = {
    "image": "image",
    "image_classification": "image",
    "object_detection": "image",
    "audio": "audio",
    "text": "text",
    "summarization": "text",
    "translate": "text",
    "question_answering": "text",
    "video": "video",
    "structured": "tabular",
    "graphs": "graph",
    "time_series": "time_series",
    "text_simplification": "text",
    "vision_language": "multimodal",
    "ranking": "text",
    "robotics": "video",
    "rlds": "time_series",
    "robomimic": "time_series",
    "d4rl": "time_series",
    "rl_unplugged": "time_series",
}


def tidy(text: str) -> str:
    text = re.sub(r"<[^>]+>|\[\d+\]_?", " ", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r":(\w+):`([^`]*)`", r"\2", text)
    text = re.sub(r"[*_`#|=]{2,}|[`*]", " ", text)
    text = re.sub(r"-{4,}|^#+\s*", " ", text, flags=re.M)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(EMAIL, "", text)  # personal addresses do not belong in the index
    return text if len(text) <= LIMIT else text[:LIMIT].rsplit(" ", 1)[0] + "…"


def title(name: str) -> str:
    return name.replace("_", " ").strip()


def constants(path: Path) -> dict[str, str]:
    """Module-level string constants, read without importing or running the module."""
    found: dict[str, str] = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                continue
            if isinstance(value, str):
                found[node.targets[0].id] = value
    return found


def tfds(root: Path) -> list[dict]:
    base = root / "tensorflow_datasets"
    entries: dict[str, dict] = {}

    def add(name: str, description: str, citation: str | None, tags: list[str], folder: str) -> None:
        if name in entries or len(description) < 40 or re.search(r"dummy|template|_utils$|_common$", name):
            return
        clean = [t.split(".")[-1] for t in tags if not t.startswith("content.language")]
        clean = [t for t in clean if t]
        tasks = sorted({TASKS[t] for t in clean if t in TASKS})
        modalities = sorted(
            {
                MODALITY[t.split(".")[-1]]
                for t in tags
                if t.startswith("content.data-type") and t.split(".")[-1] in MODALITY
            }
        )
        if not modalities and folder in FOLDER_MODALITY:
            modalities = [FOLDER_MODALITY[folder]]
        entries[name] = {
            "id": f"tfds/{name}",
            "origin": "TensorFlow Datasets",
            "name": title(name),
            "description": tidy(description),
            "tags": clean[:12],
            "tasks": tasks,
            "modalities": modalities,
            "citation": tidy(citation)[:500] if citation else None,
            "url": f"https://www.tensorflow.org/datasets/catalog/{name}",
        }

    for readme in sorted(base.glob("datasets/*/README.md")) + sorted(base.glob("*/*/README.md")):
        folder = readme.parent
        tag_file, cite_file = folder / "TAGS.txt", folder / "CITATIONS.bib"
        tags = [
            line.split("//")[0].strip()
            for line in (tag_file.read_text().splitlines() if tag_file.exists() else [])
        ]
        add(
            folder.name,
            readme.read_text(encoding="utf-8"),
            cite_file.read_text(encoding="utf-8") if cite_file.exists() else None,
            [t for t in tags if t],
            folder.parent.name,
        )
    for module in sorted(base.rglob("*.py")):
        relative = module.relative_to(base).parts
        if (
            module.stem.endswith("_test")
            or relative[0] in {"core", "scripts", "testing", "proto", "dataset_collections"}
            or module.stem in {"__init__", "base", "conftest"}
        ):
            continue
        values = constants(module)
        text = values.get("_DESCRIPTION") or values.get("DESCRIPTION")
        if text:
            name = module.parent.name if module.stem.endswith("dataset_builder") else module.stem
            add(name, text, values.get("_CITATION"), [], relative[0])
    return list(entries.values())


SKLEARN = {
    "breast_cancer": (
        "Breast cancer Wisconsin (diagnostic)",
        "load_breast_cancer",
        "classification",
        "tabular",
    ),
    "california_housing": ("California Housing", "fetch_california_housing", "regression", "tabular"),
    "covtype": ("Forest covertypes", "fetch_covtype", "classification", "tabular"),
    "diabetes": ("Diabetes progression", "load_diabetes", "regression", "tabular"),
    "digits": ("Optical recognition of handwritten digits", "load_digits", "classification", "image"),
    "iris": ("Iris plants", "load_iris", "classification", "tabular"),
    "kddcup99": ("KDD Cup 99 network intrusion", "fetch_kddcup99", "anomaly_detection", "tabular"),
    "lfw": ("Labeled Faces in the Wild", "fetch_lfw_people", "classification", "image"),
    "linnerud": ("Linnerud exercise", "load_linnerud", "regression", "tabular"),
    "olivetti_faces": ("Olivetti faces", "fetch_olivetti_faces", "classification", "image"),
    "rcv1": ("RCV1 newswire", "fetch_rcv1", "classification", "text"),
    "species_distributions": ("Species distributions", "fetch_species_distributions", None, "geospatial"),
    "twenty_newsgroups": ("20 newsgroups text", "fetch_20newsgroups", "classification", "text"),
    "wine_data": ("Wine recognition", "load_wine", "classification", "tabular"),
}


def sklearn(root: Path) -> list[dict]:
    out = []
    for key, (name, function, task, modality) in SKLEARN.items():
        text = (root / f"sklearn/datasets/descr/{key}.rst").read_text(encoding="utf-8")
        text = re.sub(r"^\.\. _.*$", "", text, flags=re.M)
        rows = re.search(r"Number of Instances:\s*([\d,]+)", text) or re.search(
            r"Samples total\s+([\d,]+)", text
        )
        columns = re.search(r"Number of Attributes:\s*(\d+)", text) or re.search(
            r"Dimensionality\s+(\d+)", text
        )
        block = re.search(r"Attribute Information:?\n(.*?)\n\n", text, re.S)
        features = re.findall(r"^\s*-\s+([A-Za-z][\w ]*?)(?:\s{2,}|$)", block[1], re.M) if block else []
        none = re.search(r"Missing Attribute Values:\s*None", text)
        out.append(
            {
                "id": f"sklearn/{key}",
                "origin": "scikit-learn",
                "name": name,
                "description": tidy(text),
                "tags": [],
                "tasks": [task] if task else [],
                "modalities": [modality],
                "rows": int(rows[1].replace(",", "")) if rows else None,
                "feature_count": int(columns[1]) if columns else None,
                "features": features[:40],
                "has_missing_values": False if none else None,
                "url": f"https://scikit-learn.org/stable/modules/generated/sklearn.datasets.{function}.html",
            }
        )
    return out


def statsmodels(root: Path) -> list[dict]:
    out = []
    for folder in sorted((root / "statsmodels/datasets").iterdir()):
        data = folder / "data.py"
        if not data.exists():
            continue
        values = constants(data)
        note = values.get("NOTE", "")
        rows = re.search(r"Number of [Oo]bservations\s*[-:]*\s*([\d,]+)", note)
        columns = re.search(r"Number of [Vv]ariables\s*[-:]*\s*(\d+)", note)
        block = note.split("definitions", 1)[-1] if "definitions" in note else ""
        features = re.findall(r"^\s{4,}(\w+)\s*(?:-|:)\s", block, re.M)
        csv = next(iter(sorted(folder.glob("*.csv"))), None)
        series = bool(
            re.search(r"time.?series|yearly|monthly|annual|quarterly", " ".join(values.values()).lower())
        )
        out.append(
            {
                "id": f"statsmodels/{folder.name}",
                "origin": "statsmodels",
                "name": tidy(values.get("TITLE", folder.name)) or title(folder.name),
                "description": tidy(
                    ". ".join(
                        part.strip().rstrip(".")
                        for part in (values.get("DESCRSHORT", ""), values.get("DESCRLONG", ""))
                        if part.strip()
                    )
                    + "."
                ),
                "tags": [],
                "tasks": [],
                "modalities": ["time_series", "tabular"] if series else ["tabular"],
                "rows": int(rows[1].replace(",", "")) if rows else None,
                "feature_count": int(columns[1]) if columns else None,
                "features": list(dict.fromkeys(features))[:40],
                "citation": tidy(values.get("SOURCE", "")) or None,
                "license": "Public domain"
                if "public domain" in values.get("COPYRIGHT", "").lower()
                else None,
                "url": f"https://www.statsmodels.org/stable/datasets/generated/{folder.name}.html",
                "file": f"https://raw.githubusercontent.com/statsmodels/statsmodels/main/statsmodels/datasets/{folder.name}/{csv.name}"
                if csv
                else None,
            }
        )
    return out


def vega(root: Path) -> list[dict]:
    base = root / "vega_datasets"
    info = json.loads((base / "dataset_info.json").read_text())
    out = []
    for name, entry in info.items():
        text = tidy(entry.get("description", ""))
        if len(text) < 40:
            continue
        file = next(iter(sorted((base / "_data").glob(f"{name}.*"))), None)
        out.append(
            {
                "id": f"vega/{name}",
                "origin": "Vega Datasets",
                "name": title(name),
                "description": text,
                "tags": [],
                "tasks": [],
                "modalities": ["tabular"],
                "citation": tidy(" ".join(entry.get("references", []))) or None,
                "license": "Public domain" if "public domain" in text.lower() else None,
                "url": f"https://github.com/altair-viz/vega_datasets/blob/master/vega_datasets/_data/{file.name}"
                if file
                else "https://github.com/vega/vega-datasets",
                "file": f"https://raw.githubusercontent.com/altair-viz/vega_datasets/master/vega_datasets/_data/{file.name}"
                if file
                else None,
            }
        )
    return out


# Real datasets from PMLB with a readable title. Left out: simulated and deprecated tables, and tables
# whose metadata names neither the subject nor the columns.
PMLB = {
    "1089_USCrime": "US crime by state, 1960",
    "1096_FacultySalaries": "Faculty salaries",
    "485_analcatdata_vehicle": "Vehicle accidents and alcohol",
    "503_wind": "Daily wind speed at Irish stations",
    "522_pm10": "PM10 air pollution at a road",
    "523_analcatdata_neavote": "NEA vote",
    "527_analcatdata_election2000": "US election 2000 by county",
    "519_vinnie": "Vinnie Johnson basketball shooting",
    "537_houses": "House prices by block group",
    "542_pollution": "Air pollution and mortality",
    "547_no2": "NO2 air pollution at a road",
    "560_bodyfat": "Body fat percentage",
    "666_rmftsa_ladata": "Los Angeles air pollution and mortality",
    "adult": "Adult census income",
    "agaricus_lepiota": "Mushroom edibility (Agaricus and Lepiota)",
    "analcatdata_bankruptcy": "Company bankruptcy",
    "analcatdata_creditscore": "Credit card applications and credit score",
    "analcatdata_happiness": "Happiness, schooling and siblings",
    "auto_insurance_losses": "Auto insurance losses",
    "auto_insurance_price": "Automobile prices, 1985",
    "auto_insurance_symboling": "Automobile insurance risk rating",
    "breast_cancer_wisconsin_diagnostic": "Breast cancer Wisconsin (diagnostic)",
    "breast_cancer_wisconsin_original": "Breast cancer Wisconsin (original)",
    "bupa": "BUPA liver disorders",
    "car_evaluation": "Car evaluation",
    "cars": "Cars: fuel use, horsepower and brand",
    "chess": "Chess endgame: king and rook against king and pawn",
    "churn": "Telephone customer churn",
    "congressional_voting_records": "Congressional voting records",
    "contraceptive_method": "Contraceptive method choice in Indonesia",
    "credit_approval_australia": "Credit approval (Australia)",
    "credit_approval_germany": "German credit",
    "dermatology": "Dermatology: skin disease diagnosis",
    "dna": "DNA splice junctions",
    "fars": "Fatal traffic accidents (FARS)",
    "haberman": "Haberman surgery survival",
    "heart_disease_cleveland": "Heart disease (Cleveland)",
    "heart_disease_hungarian": "Heart disease (Hungary)",
    "heart_disease_va_long_beach": "Heart disease (VA Long Beach)",
    "heart_disease_zurich": "Heart disease (Zurich)",
    "hepatitis": "Hepatitis survival",
    "horse_colic_outcome": "Horse colic outcome",
    "horse_colic_surgery": "Horse colic surgery",
    "irish": "Irish educational transitions",
    "labor": "Labour contract negotiations",
    "letter": "Letter recognition",
    "lupus": "Lupus nephritis survival",
    "lymphography": "Lymphography diagnosis",
    "magic": "MAGIC gamma telescope",
    "mfeat_pixel": "Handwritten numerals (pixel averages)",
    "molecular_biology_promoters": "E. coli promoter gene sequences",
    "movement_libras": "Libras hand movements (Brazilian sign language)",
    "mushroom": "Mushroom edibility",
    "nursery": "Nursery school applications",
    "penguins": "Palmer penguins",
    "poker": "Poker hands",
    "postoperative_patient_data": "Postoperative patient discharge",
    "saheart": "South African heart disease",
    "solar_flare": "Solar flares",
    "soybean": "Soybean plant disease",
    "tae": "Teaching assistant evaluation",
    "titanic": "Titanic passenger survival",
    "wine_quality_red": "Red wine quality",
    "wine_quality_white": "White wine quality",
}


def pmlb(root: Path) -> list[dict]:
    with (root / "pmlb/all_summary_stats.tsv").open(encoding="utf-8") as file:
        counts = {row["dataset"]: row for row in csv.DictReader(file, delimiter="\t")}
    out = []
    for key, name in PMLB.items():
        text = (root / f"datasets/{key}/metadata.yaml").read_text(encoding="utf-8")
        meta = yaml.safe_load(text)

        def given(value: object) -> str:
            """The template's placeholder text means that nobody has filled in the field."""
            words = tidy(str(value or ""))
            return "" if words.startswith("None yet") else words

        columns = [str(feature["name"]).strip() for feature in meta["features"]]
        description = given(meta.get("description"))
        if len(description) < 200:
            listed = ", ".join(column.replace("_", " ").replace(".", " ") for column in columns[:25])
            description = f"{description} Columns: {listed}.".strip()
        goal = given((meta.get("target") or {}).get("description"))
        if goal:
            description += f" Target: {goal.rstrip('.')}."
        rows = counts[key]
        out.append(
            {
                "id": f"pmlb/{key}",
                "origin": "Penn Machine Learning Benchmarks",
                "name": name,
                "description": description,
                "tags": [given(word) for word in meta.get("keywords") or [] if given(word)][:12],
                "tasks": [meta["task"]],
                "modalities": ["tabular"],
                "rows": int(float(rows["n_instances"])),
                "feature_count": int(float(rows["n_features"])),
                "features": columns[:60],
                "target": "target",
                "citation": given(meta.get("publication"))[:500] or None,
                "url": f"https://github.com/EpistasisLab/pmlb/tree/master/datasets/{key}",
                "file": "https://media.githubusercontent.com/media/EpistasisLab/pmlb/master/"
                f"datasets/{key}/{key}.tsv.gz",
                "note": "PMLB stores categories as numbers. The meaning of each code is on the source page.",
            }
        )
    return out


TORCH = {
    "torchvision": ("torchvision", "https://docs.pytorch.org/vision/stable/generated/", "image"),
    "torchaudio": ("torchaudio", "https://docs.pytorch.org/audio/stable/generated/", "audio"),
    "torch_geometric": (
        "PyTorch Geometric",
        "https://pytorch-geometric.readthedocs.io/en/latest/generated/",
        "graph",
    ),
}
VIDEO = {"Kinetics", "HMDB51", "UCF101", "MovingMNIST"}
NOT_DATA = (
    r"Fake|Synthetic|Folder|Parser|Clips|Partition|RemoteFile|TrackingData|EventDataset|FlowDataset|"
    r"ExplainerDataset|InfectionDataset|BA2Motif|BAMultiShapes|BAShapes|GeometricShapes|StereoMatching|"
    r"VisionDataset|hide_stdout|OSE_GVCS|LSUNClass|StandardTransform|StochasticBlock|SuiteSparse|SNAP|"
    r"^CoraFull$|^HGBDataset$|^RandomPartition"
)


def torch_family(root: Path, package: str) -> list[dict]:
    """Dataset classes of torchvision, torchaudio and PyTorch Geometric, read without importing them."""
    origin, docs, modality = TORCH[package]
    classes: dict[str, ast.ClassDef] = {}
    public: set[str] = set()
    for module in sorted((root / package / "datasets").glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        classes |= {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
        if module.stem == "__init__":
            public = {
                alias.asname or alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom)
                for alias in node.names
            }

    def signature(node: ast.ClassDef) -> ast.arguments | None:
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                return item.args
        parents = [b.id for b in node.bases if isinstance(b, ast.Name) and b.id in classes]
        return signature(classes[parents[0]]) if parents else None

    out = []
    for name, node in classes.items():
        if name not in public or re.search(NOT_DATA, name):
            continue
        text = ast.get_docstring(node) or ""
        text = re.split(
            r"\n\s*(?:Args|Example|Shape|\*\*STATS)\b|\n\s*\.\. (?:warning|note|list-table)::", text
        )[0]
        text = re.sub(r"`+\"?([^<`]+?)\"?\s*<[^>]*>`_*", r"\1", text)  # links keep their label
        text = re.sub(r":cite:`[^`]*`|::\s*$", "", text)
        text = re.split(
            r"(?:It|The dataset|You)\s+(?:is expected to have|requires|will need to install)\b", text
        )[0]
        text = re.sub(r"~?torch_geometric\.\w+\.(\w+)", r"\1", text.replace("``", ""))
        description = re.sub(r"\s+([.,])", r"\1", tidy(text)).strip()
        if len(description) < 45:
            continue  # only names the dataset, which says nothing about its subject
        words = description.lower()
        if modality == "graph":
            patterns = (
                ("classification", r"classif|\blabell?ed\b|\blabels\b"),
                ("regression", r"regression"),
                ("recommendation", r"recommendation"),
            )
        else:
            patterns = (
                ("image_segmentation", r"segmentation"),
                ("object_detection", r"object detection|face detection|coco detection|voc detection"),
                ("classification", r"classif|recogni|categories|classes\b"),
            )
        tasks = [task for task, pattern in patterns if re.search(pattern, words)]
        arguments = signature(node)
        call = None
        if arguments:
            names = [argument.arg for argument in arguments.args[1:]]
            required = names[: len(names) - len(arguments.defaults)]
            if required == ["root"]:
                download = ", download=True" if "download" in names else ""
                if download or package == "torch_geometric":
                    call = f'{name}(root="data"{download})'
        kind = "video" if name in VIDEO else modality
        out.append(
            {
                "id": f"{package}/{name}",
                "origin": origin,
                "name": re.sub(r"(?<=[a-z0-9])Dataset$", "", name),
                "description": description,
                "tags": [],
                "tasks": tasks,
                "modalities": [kind],
                "url": f"{docs}{package}.datasets.{name}.html",
                "call": call,
            }
        )
    return sorted(out, key=lambda entry: entry["id"].lower())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    versions = {}
    for package in (
        "tensorflow_datasets",
        "scikit_learn",
        "statsmodels",
        "vega_datasets",
        "torchvision",
        "torchaudio",
        "torch_geometric",
    ):
        meta = next((args.packages / package).glob("*.dist-info/METADATA")).read_text(errors="ignore")
        versions[package] = re.search(r"^Version: (.+)$", meta, re.M)[1]
    entries = [
        *tfds(args.packages / "tensorflow_datasets"),
        *sklearn(args.packages / "scikit_learn"),
        *statsmodels(args.packages / "statsmodels"),
        *vega(args.packages / "vega_datasets"),
        *pmlb(args.packages / "pmlb"),
        *(entry for package in TORCH for entry in torch_family(args.packages / package, package)),
    ]
    head = (args.packages / "pmlb/pmlb/_version.py").read_text(encoding="utf-8")
    versions["pmlb"] = re.search(r"['\"]([\d.]+[^'\"]*)['\"]", head)[1]
    entries = [{k: v for k, v in e.items() if v not in (None, [], "")} for e in entries]
    args.out.write_text(
        json.dumps({"built_from": versions, "datasets": entries}, ensure_ascii=False, indent=0) + "\n",
        encoding="utf-8",
    )
    print(len(entries), "datasets", versions)


if __name__ == "__main__":
    main()
