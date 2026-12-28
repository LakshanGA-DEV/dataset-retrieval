"""Hidden gaps, headers, relations between columns, notebooks, own files, similar datasets, citations."""

import ast
import json
import re

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select
from test_api import make_client, providers, wait  # noqa: F401  (fixtures)
from test_dedupe_combine import rec
from test_inspection import read

from datafindr.inspection.profile import profile_column, profile_frame
from datafindr.inspection.relations import relations
from datafindr.intelligence.explain import preprocessing, target_column
from datafindr.intelligence.relevance import score_relevance
from datafindr.intelligence.scoring import evaluate, quality_from_profile
from datafindr.models import Dataset, Job, Recommendation, Search
from datafindr.notebook import starter_notebook
from datafindr.pipeline import rescore_dataset
from datafindr.providers.library import load_library
from datafindr.reports import bibliography, bibtex
from datafindr.schemas import DatasetFile, DatasetRecord
from datafindr.snippets import loading_code
from datafindr.understanding.engine import rule_based


@pytest.fixture
def client(make_client):  # noqa: F811
    return make_client()


@pytest.fixture
def finished(client):
    search = client.post("/api/searches", json={"title": "House price prediction"}).json()
    return wait(client, search["id"])


ADULT = "\n".join(
    f"{20 + i % 50}, {['Private', 'State-gov', '?'][i % 3]}, {77516 + 13 * i}, {['HS-grad', 'Bachelors'][i % 2]}, "
    f"{['<=50K', '>50K'][i % 4 == 0]}"
    for i in range(60)
)


# ---------------------------------------------------------------- hidden gaps and headers
def test_question_marks_count_as_missing_and_lower_the_quality(tmp_path):
    table = read(tmp_path, ADULT.encode(), "adult.data")
    assert len(table.frame) == 60, "the first record is data, not a header"
    profile = profile_frame(table.frame)
    work = profile["columns"][1]
    assert work["missing"] == 20 and work["placeholders"] == {"?": 20} and "hidden_gaps" in work["issues"]
    assert profile["missing_cells"] == 20
    assert quality_from_profile(profile)[0] < 1
    steps = {step["step"] for step in preprocessing(None, profile)}
    assert "Turn hidden gaps into missing values" in steps


def test_numbers_with_marks_stay_numbers():
    column = profile_column("hp", pd.Series(["130", "?", "165", "-", "150"] * 5))
    assert column["type"] == "integer" and column["missing"] == 10
    assert "mixed_types" not in column["issues"] and column["stats"]["max"] == 165


def test_real_headers_are_kept(tmp_path):
    named = "age,job,city\n" + "\n".join(f"{i},clerk,Pune" for i in range(20))
    assert list(read(tmp_path, named.encode(), "a.csv").frame.columns) == ["age", "job", "city"]
    words = "colour,size\n" + "\n".join(["red,small", "blue,large"] * 10)
    assert list(read(tmp_path, words.encode(), "b.csv").frame.columns) == ["colour", "size"]
    years = "country,1960,1961\n" + "\n".join(f"land{i},{i},{i + 1}" for i in range(20))
    assert list(read(tmp_path, years.encode(), "c.csv").frame.columns) == ["country", "1960", "1961"]


def test_codes_for_unknown_are_pointed_out_but_not_removed():
    values = pd.Series([*np.arange(200) % 90, -999, -999, -999])
    column = profile_column("ph", values)
    assert column["code_for_unknown"] == -999 and column["missing"] == 0
    assert "code_for_unknown" not in profile_column("ph", pd.Series(np.arange(-1200, 0) * 1.0))


def test_whole_numbers_that_are_dates():
    assert profile_column("day", pd.Series([19580329, 19580405, 19580412] * 4))["type"] == "datetime"
    assert profile_column("price", pd.Series([19589999, 19584599, 20001399] * 4))["type"] == "integer"
    assert profile_column("month", pd.Series(["1949-01", "1949-02", "1949-12"] * 4))["type"] == "datetime"


# ---------------------------------------------------------------- relations
def frame_with_leak():
    rng = np.random.default_rng(3)
    n = 400
    x = rng.normal(size=n)
    survived = (x + rng.normal(size=n) > 0).astype(int)
    return pd.DataFrame(
        {
            "survived": survived,
            "alive": np.where(survived == 1, "yes", "no"),
            "minutes": np.abs(x) * 100,
            "charge": np.abs(x) * 17,
            "signal": x,
            "noise": rng.normal(size=n),
        }
    )


def strength(table, a, b):
    return table["values"][table["columns"].index(a)][table["columns"].index(b)]


def test_relations_find_repeats_and_ignore_noise():
    profile = profile_frame(frame_with_leak())
    table = profile["relations"]
    assert strength(table, "minutes", "charge") == 1
    assert strength(table, "survived", "alive") > 0.97
    assert 0.3 < strength(table, "survived", "signal") < 0.9
    assert strength(table, "survived", "noise") < 0.15
    assert strength(table, "alive", "survived") == strength(table, "survived", "alive")


def test_a_curved_relation_counts_and_the_answer_is_flagged():
    curve = pd.DataFrame({"a": np.arange(1, 101), "b": np.exp(np.arange(1, 101) / 10)})
    profile = profile_frame(curve.assign(a=curve["a"] * 1.5))
    assert strength(profile["relations"], "a", "b") == 1
    project = rule_based("Titanic Survival Prediction")
    advice = {
        s["step"]: s["why"] for s in preprocessing(project, profile_frame(frame_with_leak()), "survived")
    }
    assert "alive" in advice["Check columns that may give the answer away"]
    assert "minutes and charge" in advice["Keep one of each repeated pair"]


def test_number_codes_are_compared_as_categories_too():
    rng = np.random.default_rng(5)
    years = rng.integers(1, 17, 3000)
    codes = rng.permutation(17)[years]
    table = profile_frame(pd.DataFrame({"years": years, "code": codes, "other": rng.integers(0, 40, 3000)}))
    assert strength(table["relations"], "years", "code") > 0.97
    assert strength(table["relations"], "years", "other") < 0.15


def test_relations_survive_odd_tables():
    assert relations(pd.DataFrame({"a": [1]}), [profile_column("a", pd.Series([1]))]) is None
    odd = pd.DataFrame(
        {"x": [np.inf, 1.0, None] * 20, "y": [[1], [2], [3]] * 20, "z": ["a"] * 60, "w": range(60)}
    )
    profile = profile_frame(odd)
    json.dumps(profile, allow_nan=False)


# ---------------------------------------------------------------- notebooks
def cells(book, kind="code"):
    return ["".join(c["source"]) for c in json.loads(book)["cells"] if c["cell_type"] == kind]


def test_notebooks_are_valid_for_the_whole_catalogue():
    project = rule_based("Heart Disease Prediction")
    made = 0
    for record in load_library():
        book = starter_notebook(record, "Open Library Catalogs", project)
        if not loading_code(record):
            assert book is None
            continue
        made += 1
        for source in cells(book):
            if not source.startswith("%pip"):
                ast.parse(source)
    assert made > 500


def test_notebook_uses_what_the_inspection_found():
    frame = frame_with_leak().assign(note=["?", "ok"] * 200)
    record = rec("Titanic", target="survived", modalities=["tabular"])
    record.files = [DatasetFile(name="t.csv", url="https://zenodo.org/t.csv", format="csv")]
    record.access = "direct"
    book = starter_notebook(record, "Zenodo", rule_based("Titanic Survival Prediction"), profile_frame(frame))
    code = "\n".join(cells(book))
    assert 'target = "survived"' in code and 'leaks = ["alive"]' in code
    assert '.isin(["?"])' in code and "classes = True" in code


def test_notebook_text_from_a_source_cannot_become_code_or_markup():
    record = DatasetRecord(
        provider="huggingface", external_id="a/b", name='x"); import os #', url="https://x.org",
        publisher="<script>alert(1)</script> [link](javascript:1)", modalities=["tabular"],
    )  # fmt: skip
    book = starter_notebook(record, "Hugging Face", None, None)
    text = "\n".join(cells(book, "markdown"))
    assert "<script>" not in text and "](javascript" not in text
    assert "import os" not in "\n".join(cells(book))


def test_tab_separated_files_are_read_with_tabs():
    record = next(r for r in load_library() if r.external_id == "pmlb/adult")
    code = next(e["code"] for e in loading_code(record) if e["title"] == "pandas")
    assert r'sep="\t"' in code
    assert record.rows == 48842 and record.target == "target" and record.access == "direct"


def test_notebook_download(client, finished):
    results = client.get(f"/api/searches/{finished['id']}/results").json()
    codes = set()
    for item in results:
        url = f"/api/datasets/{item['dataset']['id']}/notebook"
        answer = client.get(url, params={"search_id": finished["id"]})
        codes.add(answer.status_code)
        if answer.status_code == 200:
            assert answer.headers["content-disposition"].endswith('.ipynb"')
            assert json.loads(answer.text)["nbformat"] == 4
    assert 200 in codes and codes <= {200, 404}


# ---------------------------------------------------------------- the caller's own file
def test_own_file_is_checked_and_not_stored(client, finished):
    before = client.get("/api/datasets").json()["total"]
    answer = client.post(
        "/api/check", files={"file": ("adult.csv", ADULT)}, data={"title": "Income Prediction"}
    )
    body = answer.json()
    assert answer.status_code == 200 and body["profile"]["rows"] == 60
    assert 0.9 < body["quality"] < 1 and body["profile"]["file_name"] == "adult.csv"
    assert any(step["step"] == "Turn hidden gaps into missing values" for step in body["preprocessing"])
    assert client.get("/api/datasets").json()["total"] == before


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [("a.csv", b"", 422), ("a.png", b"\x89PNG\r\n\x1a\n1234", 422), ("../../etc/passwd", b"a,b\n1,2\n", 200)],
)
def test_own_file_problems(client, name, data, status):
    answer = client.post("/api/check", files={"file": (name, data)})
    assert answer.status_code == status
    if status == 200:
        assert answer.json()["profile"]["file_name"] == "passwd"


# ---------------------------------------------------------------- similar datasets
def test_similar_datasets_share_the_subject(client, finished):
    results = client.get(f"/api/searches/{finished['id']}/results").json()
    for item in results:
        view = client.get(f"/api/datasets/{item['dataset']['id']}").json()
        assert item["dataset"]["id"] not in {other["id"] for other in view["similar"]}
        assert len(view["similar"]) <= 4


# ---------------------------------------------------------------- ranking
def test_the_wrong_kind_of_data_ranks_lower():
    project = rule_based("Speaker Identification from Voice")
    by_id = {r.external_id: r for r in load_library()}

    def rank(name):
        record = by_id[name]
        return evaluate(project, record, score_relevance(project, record)).rank_score

    # The churn table has a column "voice mail plan", which is not a recording of a voice.
    assert rank("torchaudio/VoxCeleb1Identification") > rank("pmlb/churn")


# ---------------------------------------------------------------- citations
def entry(name, publisher, provider="zenodo"):
    return {
        "provider": provider, "name": name, "publisher": publisher, "provider_label": "Zenodo",
        "url": "https://zenodo.org/1", "license": {"name": None}, "doi": None, "published_at": "2020-01-01",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("publisher", "author"),
    [
        ("Smith, Jane; Doe, John", "author = {Smith, Jane and Doe, John}"),
        ("Smith, Jane", "author = {Smith, Jane}"),
        ("Paulo Cortez, Aníbal Morais", "author = {Paulo Cortez and Aníbal Morais}"),
        ("World Bank", "author = {{World Bank}}"),
    ],
)
def test_authors_keep_their_names(publisher, author):
    assert author in bibtex(entry("Data", publisher))


def test_a_collection_never_repeats_a_citation_key():
    text = bibliography([entry("Heart Disease", "A B"), entry("Heart disease", "C D"), entry("Iris", "E F")])
    keys = re.findall(r"@misc\{(\w+),", text)
    assert len(keys) == 3 == len(set(keys))


def test_target_is_the_declared_column_first():
    profile = profile_frame(pd.DataFrame({"price": [1, 2], "sale_price": [3, 4]}))
    assert target_column(rule_based("House Price Prediction"), profile, "sale_price") == "sale_price"
    assert target_column(rule_based("House Price Prediction"), profile) == "price"
    assert target_column(None, profile) is None


# ---------------------------------------------------------------- searches
def test_retry_does_not_hide_a_running_search(client, finished):
    services = client.app.state.services
    with services.db.session() as session:
        session.get_one(Search, finished["id"]).status = "running"
        session.add(
            Job(
                kind="search",
                subject_id=finished["id"],
                workspace_id=session.get_one(Search, finished["id"]).workspace_id,
                label="x",
                active_key=f"search:{finished['id']}",
                status="running",
            )
        )
    assert client.post(f"/api/searches/{finished['id']}/retry").json()["status"] == "running"


def test_the_number_of_strong_matches_follows_an_inspection(client, finished):
    services = client.app.state.services
    with services.db.session() as session:
        best = session.scalars(
            select(Recommendation).where(Recommendation.search_id == finished["id"], Recommendation.rank == 1)
        ).one()
        dataset = session.get_one(Dataset, best.dataset_id)
        search = session.get_one(Search, finished["id"])
        search.insights = {**search.insights, "strong": 999}
        rescore_dataset(session, dataset)
        assert search.insights["strong"] < 999


# ---------------------------------------------------------------- numbers written as text
@pytest.mark.parametrize(
    ("values", "expected", "issue"),
    [
        (["1,5", "2,25", "10,0"], [1.5, 2.25, 10.0], "decimal_comma"),
        (["1,500", "2", "12,34,567"], [1500, 2, 1234567], "grouped_digits"),
        (["1,234,567.5", "3.5"], [1234567.5, 3.5], "grouped_digits"),
        (["$1,200.50", "$3", "-$7"], [1200.5, 3, -7], "numbers_with_units"),
        (["₹12,34,567", "₹500"], [1234567, 500], "numbers_with_units"),
        (["45%", "7.5 %"], [45, 7.5], "numbers_with_units"),
        (["12 €", "1,5 €"], [12, 1.5], "decimal_comma"),
        (["-0,125", "1,500"], [-0.125, 1.5], "decimal_comma"),
    ],
)
def test_commas_in_numbers(values, expected, issue):
    column = profile_column("x", pd.Series(values * 5))
    assert issue in column["issues"]
    assert column["stats"]["max"] == max(expected) and column["stats"]["min"] == min(expected)


def test_lists_of_numbers_are_not_numbers():
    column = profile_column("tags", pd.Series(["1,2,3", "4,5", "1,2,3,4"] * 5))
    assert column["type"] == "categorical"


def test_european_file_from_end_to_end(client):
    # The layout of the UCI air quality table: semicolons, decimal commas and -200 for "unknown".
    lines = [
        "CO;T;RH",
        *(f"{i % 9},{i % 10};{10 + i % 20},5;{'-200' if i % 25 == 0 else 40 + i % 30}" for i in range(200)),
    ]
    answer = client.post("/api/check", files={"file": ("air.csv", "\n".join(lines))}).json()
    co, _, humidity = answer["profile"]["columns"]
    assert co["type"] == "float" and co["stats"]["max"] == 8.9
    assert humidity["code_for_unknown"] == -200
    assert "Read decimal commas as decimal points" in {step["step"] for step in answer["preprocessing"]}


def test_a_letter_is_pointed_out(client):
    answer = client.post(
        "/api/check", files={"file": ("a.txt", "Dear all\nThis is a letter.\nIt ends here.\n")}
    )
    assert "Only one column" in answer.json()["profile"]["warnings"][0]


def test_decimal_commas_in_a_notebook_are_converted():
    frame = pd.DataFrame({"T": ["1,5", "2,5", "3,25"] * 20, "target": [0, 1, 1] * 20})
    record = rec("Air", target="target", modalities=["tabular"])
    record.files = [DatasetFile(name="t.csv", url="https://zenodo.org/t.csv", format="csv")]
    record.access = "direct"
    code = cells(starter_notebook(record, "Zenodo", None, profile_frame(frame)))
    line = next(text for text in code if '.str.replace(",", ".")' in text)
    exec(line, {"frame": frame, "pd": pd})
    assert frame["T"].max() == 3.25


@pytest.mark.parametrize("path", ["datasets/cut-off", "searches/abc", "jobs/x"])
def test_an_incomplete_link_gets_a_readable_answer(client, path):
    answer = client.get(f"/api/{path}")
    assert answer.status_code == 404 and "link may be incomplete" in answer.json()["detail"]
