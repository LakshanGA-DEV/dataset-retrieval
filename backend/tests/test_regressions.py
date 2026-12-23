"""One test for every defect found in the December 2026 audit, so none can return unnoticed."""

import datetime as dt
import decimal
import io
import threading
import zipfile

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from conftest import transport
from docx import Document
from test_api import make_client, providers, wait  # noqa: F401  (fixtures)
from test_dedupe_combine import rec
from test_inspection import LIMITS, read

from datafindr.ingest import IngestError, extract, extract_isolated
from datafindr.inspection.profile import profile_frame
from datafindr.inspection.readers import ReadError
from datafindr.intelligence.dedupe import duplicate_reason
from datafindr.intelligence.gaps import find_gaps
from datafindr.intelligence.relevance import score_relevance
from datafindr.intelligence.scoring import evaluate
from datafindr.models import Dataset, Job, ProviderRun, Search, Workspace, now
from datafindr.normalize import parse_date, parse_doi, parse_license, parse_tasks
from datafindr.pipeline import _run_provider, purge_expired, upsert_dataset
from datafindr.places import display, mentions, mentions_any
from datafindr.providers import build_registry
from datafindr.queries import build_queries
from datafindr.schemas import DatasetFile, ProviderRunOut
from datafindr.text import clean_text, tokens
from datafindr.understanding.engine import rule_based


def types(table):
    return {c["name"]: c["type"] for c in profile_frame(table.frame)["columns"]}


# ---------------------------------------------------------------- text and vocabulary
def test_comparison_signs_and_column_names_survive_cleaning():
    assert clean_text("p < 0.05 and q > 3, see <b>max_temp</b>") == "p < 0.05 and q > 3, see max_temp"
    assert clean_text("**Bold** and _soft_ `code`") == "Bold and soft code"
    assert "\x00" not in clean_text("a\x00b")


def test_words_outside_english_stay_whole():
    assert tokens("São Paulo") == tokens("Sao Paulo") == ["sao", "paulo"]
    assert len(tokens("தமிழ் கையெழுத்து அறிதல்")) == 3 and len(tokens("हिंदी समाचार")) == 2
    project = rule_based("தமிழ் கையெழுத்து அறிதல்")
    assert "தமிழ்" in [c.name for c in project.concepts] and "English keywords" in project.hint
    assert rule_based("House prices").hint is None


def test_news_is_a_subject_not_a_filler_word():
    assert any(
        "news" in q.text and "tamil" in q.text for q in build_queries(rule_based("Fake news in Tamil"))
    )


@pytest.mark.parametrize(
    ("label", "category"),
    [
        ("Attribution-ShareAlike 4.0 International", "share_alike"),
        ("Attribution-NonCommercial-ShareAlike 4.0", "non_commercial"),
        ("lgpl-3.0", "share_alike"),
        ("unlicense", "open"),
        ("Academic Free License v3.0", "open"),
        ("http://opendatacommons.org/licenses/by/1.0/", "attribution"),
        ("openrail", "unknown"),
    ],
)
def test_more_licences_are_recognised(label, category):
    assert parse_license(label).category == category


def test_tasks_dates_and_dois():
    assert parse_tasks(["time-series-classification"]) == ["classification"]
    assert parse_tasks(["text-to-speech"]) == [], "speech synthesis is not speech recognition"
    assert parse_date("2024-03").month == 3
    assert parse_date("0001-01-01T00:00:00") is None and parse_date("9999-01-01") is None
    assert parse_doi("https://doi.org/10.5281/zenodo.1") == parse_doi("doi:10.5281/zenodo.1")


# ---------------------------------------------------------------- places
def test_places_match_whole_names_only():
    assert not mentions("Road crashes in Indiana", "india") and mentions("Indian road crashes", "India")
    assert not mentions("A Caucasian population", "Asia") and not mentions("thousand usage logs", "USA")
    assert mentions("Covers the U.S. since 1990", "United States") and mentions("Bombay housing", "Mumbai")
    assert mentions_any("Yields in Kenya", "India, Kenya") and display("usa") == "United States"


def test_coverage_is_not_claimed_for_a_similar_name():
    project = rule_based("Road accidents in India")
    record = rec("Crashes", rows=100, description="Road crashes in Indiana")
    result = evaluate(project, record, score_relevance(project, record))
    part = next(d for d in result.dimensions if d.key == "sufficiency")
    assert "Coverage of India is not confirmed." in part.missing
    assert not any("Covers" in reason for reason in part.reasons)


def test_one_match_reads_correctly():
    project, record = rule_based("Crop yield"), rec("Crop yield", description="crop yield")
    result = evaluate(project, record, score_relevance(project, record))
    run = ProviderRunOut(provider="x", label="X", status="success")
    assert find_gaps(project, [(record, result)], [run])["headline"].startswith("1 dataset covers")


# ---------------------------------------------------------------- duplicates
def test_a_shared_paper_or_page_does_not_merge_different_datasets():
    page = ["https://example.org/study/1"]
    assert (
        duplicate_reason(rec("Alpha reviews", source_urls=page), rec("Beta traffic", source_urls=page))
        is None
    )
    copy = rec("Mirror", source_urls=["https://example.org/data/original"])
    assert duplicate_reason(rec("Original", url="https://example.org/data/original"), copy)
    small = rec("Original", url="https://example.org/data/original", rows=10)
    big = rec("Original", source_urls=["https://example.org/data/original"], rows=1000)
    assert duplicate_reason(small, big) is None, "a subset is another dataset"


# ---------------------------------------------------------------- file readers
def test_file_without_column_names(tmp_path):
    table = read(tmp_path, b"5.1,3.5,setosa\n4.9,3.0,setosa\n4.7,3.2,virginica\n", "iris.data")
    assert len(table.frame) == 3 and list(table.frame) == ["column_1", "column_2", "column_3"]
    assert "no column names" in table.warnings[0]
    years = read(tmp_path, b"country,1960,1961\nIndia,1,2\n")
    assert list(years.frame) == ["country", "1960", "1961"], "years are names"
    pixels = read(tmp_path, b"0,1,2\n9,8,7\n")
    assert list(pixels.frame) == ["0", "1", "2"]


def test_row_names_and_trailing_separators_keep_every_column(tmp_path):
    named = read(tmp_path, b"a,b\nx,1,2\ny,3,4\n")
    assert named.frame.to_dict("list") == {"row_name": ["x", "y"], "a": [1, 3], "b": [2, 4]}
    trailing = read(tmp_path, b"a,b\n1,2,\n3,4,\n")
    assert trailing.frame.to_dict("list") == {"a": [1, 3], "b": [2, 4]}


def test_utf16_and_unusual_line_separators(tmp_path):
    table = read(tmp_path, "city,n\nZürich,1\n".encode("utf-16"))
    assert table.frame["city"][0] == "Zürich"
    lines = read(tmp_path, '{"t":"a\u2028b"}\n{"t":"c"}\n'.encode(), "x.jsonl")
    assert len(lines.frame) == 2 and not lines.warnings


def test_parquet_dates_and_decimals_have_a_type(tmp_path):
    buffer = io.BytesIO()
    days = [dt.date(2020, 1, day) for day in range(1, 5)]
    pq.write_table(pa.table({"day": days, "price": [decimal.Decimal("1.50")] * 4}), buffer)
    table = read(tmp_path, buffer.getvalue(), "x.parquet")
    assert types(table) == {"day": "datetime", "price": "float"}


def test_workbook_is_recognised_without_its_ending(tmp_path):
    import pandas as pd

    buffer = io.BytesIO()
    pd.DataFrame({"a": [1, 2]}).to_excel(buffer, index=False)
    assert read(tmp_path, buffer.getvalue(), "download").format == "excel"


def test_damaged_compressed_files_get_a_clear_message(tmp_path):
    import gzip

    data = bytearray(gzip.compress(b"a,b\n1,2\n" * 500))
    data[len(data) // 2] ^= 0xFF
    with pytest.raises(ReadError, match="damaged"):
        read(tmp_path, bytes(data), "x.csv.gz", LIMITS)


# ---------------------------------------------------------------- documents
def damaged_docx() -> bytes:
    good, bad = io.BytesIO(), io.BytesIO()
    document = Document()
    document.add_heading("Crop yield prediction study", 0)
    document.save(good)
    with zipfile.ZipFile(good) as source, zipfile.ZipFile(bad, "w") as target:
        for name in source.namelist():
            body = source.read(name)
            target.writestr(name, body[:200] if name == "word/document.xml" else body)
    return bad.getvalue()


async def test_documents_are_read_in_isolation():
    found = await extract_isolated("plan.md", b"# Flood risk in Kerala\n\nRainfall and river levels.")
    assert found.title == "Flood risk in Kerala"
    with pytest.raises(IngestError, match="damaged"):
        await extract_isolated("a.docx", damaged_docx())
    with pytest.raises(IngestError, match="empty"):
        await extract_isolated("a.md", b"")


def test_csv_with_semicolons_and_utf16_text():
    assert extract("p.csv", b"title;description\nCrop yield study;Wheat\n").title == "Crop yield study"
    assert extract("p.txt", "Title: Air quality study".encode("utf-16")).title == "Air quality study"


# ---------------------------------------------------------------- sources
def hub(viewer):
    def handler(request):
        if request.url.host == "huggingface.co":
            items = [{"id": f"u/crop-{i}", "description": "crop yield data", "tags": []} for i in range(6)]
            return httpx.Response(200, json=items)
        return viewer(request)

    return transport(handler)


async def run_hub(db, settings, viewer):
    with db.session() as session:
        workspace = Workspace(token_hash="h")
        session.add(workspace)
        session.flush()
        search = Search(title="t", request={}, workspace_id=workspace.id)
        session.add(search)
        session.flush()
        session.add(ProviderRun(search_id=search.id, provider="huggingface", detail={}))
        search_id = search.id
    registry = build_registry(settings, None, hub(viewer))
    provider, project = registry.get("huggingface"), rule_based("Crop yield")
    await _run_provider(provider, build_queries(project), project, search_id, db, settings)
    await registry.close()
    with db.session() as session:
        run = session.query(ProviderRun).one()
        return run.status, len(run.records), provider.http.breaker.state


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(500, json={}),
        httpx.Response(200, json={"size": {"dataset": {"num_rows": "many"}}, "parquet_files": [{"x": 1}]}),
    ],
)
async def test_missing_extra_detail_neither_loses_results_nor_pauses_a_source(db, settings, answer):
    assert await run_hub(db, settings, lambda _: answer) == ("success", 6, "closed")


async def test_one_slow_query_does_not_lose_the_others(settings):
    import asyncio

    async def handler(request):
        if "corn" in str(request.url):
            await asyncio.sleep(5)
        return httpx.Response(200, json=[{"id": "u/crop", "tags": []}])

    from datafindr.schemas import SearchQuery

    registry = build_registry(settings, None, transport(handler))
    asked = [SearchQuery(text=text, kind="keywords") for text in ("crop", "corn")]
    result = await registry.get("huggingface").search(asked, 5, deadline=0.3)
    await registry.close()
    assert result.status == "partial" and len(result.records) == 1 and "too long" in result.message


# ---------------------------------------------------------------- storage
RICH = rec(
    "Z",
    rows=100,
    files=[DatasetFile(name="a", url="https://x.org/a")],
    access="direct",
)


def test_known_details_survive_a_plain_search_answer(db):
    plain = RICH.model_copy(update={"rows": None, "files": [], "access": "unverified"})
    with db.session() as session:
        upsert_dataset(session, RICH)
    with db.session() as session:
        row = upsert_dataset(session, plain)
        assert row.rows == 100 and row.record["access"] == "direct" and row.record["files"]
        newer = plain.model_copy(update={"updated_at": now()})
        assert upsert_dataset(session, newer).rows is None, "a changed dataset needs fresh details"


def test_two_searches_can_store_the_same_dataset_at_once(db):
    errors, barrier = [], threading.Barrier(4)

    def work():
        barrier.wait()
        try:
            for index in range(15):
                with db.session() as session:
                    upsert_dataset(session, rec(f"same-{index}", url="https://x.org/same"))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    with db.session() as session:
        assert not errors and session.query(Dataset).count() == 15


def test_job_titles_follow_the_retention_period(db, settings):
    old = now() - dt.timedelta(days=settings.search_retention_days + 1)
    with db.session() as session:
        workspace = Workspace(token_hash="h")
        session.add(workspace)
        session.flush()
        for finished in (old, now()):
            session.add(
                Job(
                    kind="search",
                    subject_id="0" * 32,
                    workspace_id=workspace.id,
                    label="a title",
                    status="completed",
                    finished_at=finished,
                )
            )
    assert purge_expired(db, settings)["jobs"] == 1


# ---------------------------------------------------------------- API
def test_api_survives_bad_input(make_client):  # noqa: F811
    client = make_client()
    services = client.app.state.services
    missing = "0" * 32
    for path in ("cancel", "retry"):
        assert client.post(f"/api/searches/{missing}/{path}").status_code == 404
    assert client.delete(f"/api/collections/{missing}").status_code == 404
    with services.db.session() as session:
        assert session.query(Workspace).count() == 0, "a failed request must not create a workspace"
    assert client.get("/api/datasets", params={"page": 10**20}).status_code == 422
    assert client.get("/api/datasets", params={"q": "\x00a"}).status_code == 200
    assert client.get("/api/datasets", params={"provider": "x'--"}).status_code == 422
    assert client.post("/api/notifications/seen").status_code == 204
    answer = client.post("/api/documents", files={"file": ("a.docx", damaged_docx())})
    assert answer.status_code == 422 and "damaged" in answer.json()["detail"]
    search = client.post("/api/searches", json={"title": "House\x00 prices"})
    assert search.status_code == 202 and search.json()["title"] == "House prices"


def test_cancelled_search_leaves_no_source_waiting(make_client, providers):  # noqa: F811
    client = make_client()
    providers.delay = 3
    search = client.post("/api/searches", json={"title": "House price prediction"}).json()
    import time

    time.sleep(0.5)
    client.post(f"/api/searches/{search['id']}/cancel")
    time.sleep(0.5)
    done = wait(client, search["id"])
    assert done["status"] == "cancelled"
    assert not {run["status"] for run in done["providers"]} & {"pending", "running"}
