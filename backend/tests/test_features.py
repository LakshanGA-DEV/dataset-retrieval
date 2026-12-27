"""Priorities, keywords, loading code, citations, file choice and picture archives."""

import io
import json
import struct
import zipfile
import zlib

import pytest
from test_api import make_client, providers, wait  # noqa: F401  (fixtures)
from test_dedupe_combine import rec
from test_inspection import read

from datafindr.inspection.profile import profile_frame
from datafindr.inspection.readers import image_size
from datafindr.intelligence.combine import analyse_pair
from datafindr.intelligence.explain import preprocessing, target_balance
from datafindr.providers.library import load_library
from datafindr.reports import bibtex
from datafindr.schemas import DatasetFile, DatasetRecord, Refinement, SearchRequest
from datafindr.snippets import loading_code
from datafindr.understanding.engine import apply_refinement, rule_based


@pytest.fixture
def client(make_client):  # noqa: F811
    return make_client()


@pytest.fixture
def finished(client):
    search = client.post("/api/searches", json={"title": "House price prediction"}).json()
    return wait(client, search["id"])


# ---------------------------------------------------------------- priorities
def test_priorities_reorder_without_asking_sources_again(client, finished, providers):  # noqa: F811
    url = f"/api/searches/{finished['id']}"
    before = client.get(f"{url}/results").json()
    calls = len(providers.calls)
    changed = client.put(f"{url}/weights", json={"weights": {"access": 100, "relevance": 1}})
    assert changed.status_code == 200 and len(providers.calls) == calls
    after = changed.json()
    assert [r["rank"] for r in after] == list(range(1, len(after) + 1))
    assert {r["dataset"]["id"] for r in after} == {r["dataset"]["id"] for r in before}
    scores = [r["evaluation"]["rank_score"] for r in after]
    assert scores == sorted(scores, reverse=True)
    weights = {d["key"]: d["weight"] for d in after[0]["evaluation"]["dimensions"]}
    assert weights["access"] > 0.9 and sum(weights.values()) == pytest.approx(1, abs=0.001)
    assert [
        r["evaluation"]["relevance"] for r in before if r["dataset"]["id"] == after[0]["dataset"]["id"]
    ] == [after[0]["evaluation"]["relevance"]], "relevance itself never depends on priorities"
    restored = client.put(f"{url}/weights", json={"weights": None}).json()
    assert [r["dataset"]["id"] for r in restored] == [r["dataset"]["id"] for r in before]


def test_priorities_are_validated_and_private(client, finished):
    url = f"/api/searches/{finished['id']}/weights"
    zero = dict.fromkeys(
        ["relevance", "task", "schema", "quality", "sufficiency", "documentation", "freshness", "access"], 0
    )
    for bad in ({"fame": 1}, {"task": -1}, {}, zero):
        assert client.put(url, json={"weights": bad}).status_code == 422
    client.cookies.clear()
    assert client.put(url, json={"weights": {"task": 1}}).status_code == 404


def test_priorities_stay_with_a_refined_search(client, finished):
    client.put(f"/api/searches/{finished['id']}/weights", json={"weights": {"access": 50}})
    second = client.post(f"/api/searches/{finished['id']}/refine", json={"geography": "India"}).json()
    done = wait(client, second["id"])
    assert done["request"]["weights"]["access"] == 50 and done["request"]["weights"]["task"] == 0


# ---------------------------------------------------------------- keywords
def test_keywords_replace_the_subjects_and_keep_synonyms():
    change = Refinement(keywords=["  Crop Yield ", "paddy variety", "crop yield"])
    project = apply_refinement(rule_based("My final year project on farms"), change)
    assert [c.name for c in project.concepts] == ["crop yield", "paddy variety"]
    assert "crop production" in project.concepts[0].terms and project.concepts[1].terms == ["paddy variety"]
    with pytest.raises(ValueError):
        SearchRequest(title="x y z", refinement={"keywords": ["a"]})


# ---------------------------------------------------------------- loading code
def test_loading_code_is_valid_python_for_the_whole_catalogue():
    for record in load_library():
        examples = loading_code(record)
        if record.external_id.startswith("torch") and "call" not in record.raw:
            continue  # the class needs more than a folder, so no complete example can be given
        assert examples, record.external_id
        for example in examples:
            compile(example["code"], record.external_id, "exec")


def test_loading_code_per_source_cannot_be_injected():
    def code(provider, identifier, **kw):
        record = DatasetRecord(provider=provider, external_id=identifier, name="n", url="https://x.org", **kw)
        return [example["code"] for example in loading_code(record)]

    assert "fetch_ucirepo(id=53)" in code("uci", "53")[0]
    assert "data_id=61" in code("openml", "61")[0]
    assert 'load_dataset("stanfordnlp/imdb")' in code("huggingface", "stanfordnlp/imdb")[0]
    assert 'dataset_download("a/b")' in code("kaggle", "a/b")[0]
    assert code("huggingface", 'x"); import os; os.system("') == [] and code("uci", "5) or f(") == []
    evil = DatasetFile(name="f", url='https://x.org/a"\nimport os #.csv', format="csv")
    text = code("zenodo", "1", files=[evil])[0]
    compile(text, "x", "exec")
    assert "\nimport os" not in text
    assert code("zenodo", "1", files=[evil], access="restricted") == []


# ---------------------------------------------------------------- citations and exports
def test_bibtex_states_only_known_facts():
    item = rec("Rainfall & floods_1").model_dump(mode="json") | {"provider_label": "Zenodo"}
    text = bibtex(item)
    assert text.startswith("@misc{x_rainfall_floods_1,") and r"Rainfall \& floods\_1" in text
    assert "year" not in text and "author" not in text and text.count("{") - text.count(r"\{") > 3


def test_collection_exports(client, finished):
    results = client.get(f"/api/searches/{finished['id']}/results").json()
    collection = client.post("/api/collections", json={"name": "Thesis"}).json()["id"]
    dataset = results[0]["dataset"]
    client.put(f"/api/collections/{collection}/items/{dataset['id']}", json={"note": "=2+2"})
    for kind, marker in (("md", "# Thesis"), ("csv", "'=2+2"), ("bib", "@misc{")):
        answer = client.get(f"/api/collections/{collection}/report", params={"format": kind})
        assert answer.status_code == 200 and marker in answer.text, kind
    single = client.get(f"/api/datasets/{dataset['id']}/report", params={"format": "bib"})
    assert dataset["url"] in single.text
    client.cookies.clear()
    assert client.get(f"/api/collections/{collection}/report").status_code == 404


# ---------------------------------------------------------------- choosing a file
def test_a_person_can_choose_the_file(client, finished):
    results = client.get(f"/api/searches/{finished['id']}/results").json()
    direct = next(r["dataset"] for r in results if r["dataset"]["provider"] in {"uci", "zenodo"})
    view = client.get(f"/api/datasets/{direct['id']}").json()
    assert view["inspectable"] and view["loading_code"]
    refused = client.post(
        f"/api/datasets/{direct['id']}/inspect", json={"url": "https://zenodo.org/other.csv"}
    )
    assert refused.status_code == 422
    job = client.post(f"/api/datasets/{direct['id']}/inspect", json={"url": view["inspectable"][0]["url"]})
    assert job.status_code == 202


# ---------------------------------------------------------------- pictures
def png(width, height, shade=0):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\x00" + bytes([shade]) * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def picture_archive():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for index in range(8):
            archive.writestr(f"leaves/healthy/{index}.png", png(32, 24, index))
        archive.writestr("leaves/healthy/copy.png", png(32, 24, 0))
        archive.writestr("leaves/rust/a.png", png(64, 64, 9))
        archive.writestr("leaves/rust/broken.png", b"not a picture")
        archive.writestr("__MACOSX/x.png", png(1, 1))
    return buffer.getvalue()


def test_picture_archive_becomes_a_table_of_pictures(tmp_path):
    table = read(tmp_path, picture_archive(), "leaves.zip")
    assert table.format == "images" and table.total_rows == 11 and table.complete
    profile = profile_frame(table.frame) | {"format": "images"}
    columns = {c["name"]: c for c in profile["columns"]}
    assert profile["duplicate_rows"] == 1 and columns["width"]["missing"] == 1
    assert columns["width"]["stats"]["max"] == 64
    project = rule_based("Leaf disease detection")
    assert target_balance(project, profile)["ratio"] == 4.5
    steps = [step["step"] for step in preprocessing(project, profile)]
    assert steps[:4] == [
        "Remove duplicate pictures",
        "Check damaged files",
        "Unify the size",
        "Handle class imbalance",
    ]
    json.dumps(profile, allow_nan=False)


def test_picture_headers():
    assert image_size(png(300, 200)) == ("png", 300, 200)
    assert image_size(b"GIF89a" + struct.pack("<HH", 12, 7)) == ("gif", 12, 7)
    jpeg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + struct.pack(">HH", 480, 640) + b"\x03" * 8
    assert image_size(jpeg) == ("jpeg", 640, 480)
    bmp = b"BM" + bytes(16) + struct.pack("<ii", 5, -6)
    assert image_size(bmp) == ("bmp", 5, 6)
    assert image_size(b"") is None and image_size(b"\xff\xd8\xff") is None


# ---------------------------------------------------------------- combining
def test_shared_place_and_year_suggest_a_join():
    a = rec("Yield", columns=[("country", "string"), ("year", "integer"), ("yield", "float")])
    b = rec("Rain", columns=[("Country", "string"), ("Year", "integer"), ("rain", "float")])
    result = analyse_pair(a, b, None, None)
    assert result["verdict"] == "join_possible" and "level of detail" in result["notes"][0]
