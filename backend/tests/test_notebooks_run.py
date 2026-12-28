"""Every awkward file is inspected, and its notebook is then run the way a student would run it."""

import contextlib
import gzip
import io
import json
import zipfile

import pandas as pd
import pytest

from datafindr.config import Settings
from datafindr.inspection import inspect_upload
from datafindr.notebook import file_notebook, starter_notebook
from datafindr.schemas import DatasetFile, DatasetRecord
from datafindr.understanding.engine import rule_based

ROWS = range(120)
CITY, LABEL = ["Pune", "Delhi", "Goa"], ["no", "yes"]


def table(sep: str = ",", header: bool = True, point: str = ".") -> str:
    lines = [sep.join(["age", "income", "city", "label"])] if header else []
    for i in ROWS:
        income = f"{1000 + i * 3.37:.2f}".replace(".", point)
        lines.append(sep.join([str(20 + i % 50), income, CITY[i % 3], LABEL[(i * 7) % 5 < 2]]))
    return "\n".join(lines) + "\n"


def money(i: int) -> str:
    return "?" if i % 9 == 0 else f'"${1000 + i * 37:,}.50"'


def archive() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as file:
        file.writestr("readme.txt", "hello")
        file.writestr("inner/data.csv", table(";"))
        file.writestr("inner/small.csv", "a,b\n1,2\n")
    return out.getvalue()


RECORDS = [
    {"age": 20 + i % 50, "place": {"city": CITY[i % 3]}, "label": LABEL[(i * 7) % 5 < 2]} for i in ROWS
]
FILES = {
    "semicolon.csv": table(";").encode(),
    "european.csv": table(";", point=",").encode(),
    "no_header.data": table(header=False).encode(),
    "money.csv": (
        "income,label\n" + "\n".join(f"{money(i)},{LABEL[(i * 7) % 5 < 2]}" for i in ROWS)
    ).encode(),
    "utf16.csv": table("\t").encode("utf-16"),
    "latin.csv": table().replace("Pune", "Orléans").encode("latin-1"),
    "two_tables.zip": archive(),
    "nested.json": json.dumps({"meta": {"v": 1}, "items": RECORDS}).encode(),
    "nested.jsonl": "\n".join(map(json.dumps, RECORDS)).encode(),
    "row_names.csv": ("age,label\n" + "\n".join(f"r{i},{i % 50},{LABEL[i % 2]}" for i in ROWS)).encode(),
    "trailing.csv": ("age,label,\n" + "\n".join(f"{i % 50},{LABEL[i % 2]}," for i in ROWS)).encode(),
    "packed.csv.gz": gzip.compress(table("|").encode()),
    "weka.arff": (
        "@relation t\n@attribute age numeric\n@attribute 'home city' {Pune,Goa}\n@attribute label {no,yes}\n@data\n"
        + "\n".join(
            f"{'?' if i % 11 == 0 else i % 50},{CITY[i % 2 * 2]},{LABEL[(i * 7) % 5 < 2]}" for i in ROWS
        )
    ).encode(),
}


def run(book: str, replace: dict[str, str] | None = None, until: str = "sklearn") -> dict:
    """Runs the cells up to the first one that needs scikit-learn, which the app itself does not install."""
    names: dict = {}
    for cell in json.loads(book)["cells"]:
        source = "".join(cell["source"])
        if cell["cell_type"] != "code" or source.startswith("%pip"):
            continue
        if until in source:
            break
        for old, new in (replace or {}).items():
            source = source.replace(old, new)
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, "cell", "exec"), names)
    return names


@pytest.mark.parametrize("name", FILES)
async def test_the_notebook_reads_what_the_inspection_read(name, tmp_path, monkeypatch):
    (tmp_path / name).write_bytes(FILES[name])
    monkeypatch.chdir(tmp_path)
    profile = (await inspect_upload(name, FILES[name], Settings())).profile
    url = f"https://zenodo.org/{name}"
    record = DatasetRecord(
        provider="zenodo", external_id="1", name=name, url="https://zenodo.org/1", access="direct",
        modalities=["tabular"], target="label",
        files=[DatasetFile(name="other.csv", url="https://zenodo.org/other.csv", format="csv")],
    )  # fmt: skip
    published = starter_notebook(
        record, "Zenodo", rule_based("Label prediction"), profile | {"file_url": url}
    )
    own = file_notebook(name, rule_based("Label prediction"), profile)
    for book, replace in ((published, {url: (tmp_path / name).as_uri()}), (own, {})):
        frame = run(book, replace)["frame"]
        for column in profile["columns"]:
            values = frame[column["name"]]
            assert int(values.isna().sum()) == column["missing"], column["name"]
            if column["type"] in {"integer", "float"}:
                assert pd.api.types.is_numeric_dtype(values), column["name"]
                assert values.max() == pytest.approx(column["stats"]["max"])


async def test_the_measured_target_decides_the_kind_of_model():
    data = ("price,rooms\n" + "\n".join(f"{i * 1.37:.2f},{i % 5}" for i in ROWS)).encode()
    profile = (await inspect_upload("p.csv", data, Settings())).profile
    project = rule_based("House price prediction")
    project.task.value = "classification"
    assert "classes = False" in file_notebook("p.csv", project, profile)


async def test_pictures_have_no_table_notebook():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as file:
        file.writestr("cat/1.gif", b"GIF89a\x05\x00\x05\x00")
    profile = (await inspect_upload("p.zip", out.getvalue(), Settings())).profile
    assert file_notebook("p.zip", None, profile) is None
