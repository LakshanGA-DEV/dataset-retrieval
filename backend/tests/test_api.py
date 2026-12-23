"""The whole journey through the HTTP API, with provider answers served by a fake transport."""

import csv
import io
import json
import time

import httpx
import pytest
from conftest import FIXTURES, migrate, openml_fixture, transport
from fastapi.testclient import TestClient

from datafindr.main import create_app

CSV = b"area,rooms,price\n" + b"".join(b"%d,%d,%d\n" % (50 + i, 1 + i % 5, 1000 + 7 * i) for i in range(600))


class Providers:
    """Answers like the real services. `down` lists hosts that fail."""

    def __init__(self) -> None:
        self.down: set[str] = set()
        self.delay = 0.0
        self.calls: list[str] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        import asyncio

        host, path = request.url.host, request.url.path
        self.calls.append(f"{host}{path}")
        if self.delay:
            await asyncio.sleep(self.delay)
        if host in self.down:
            return httpx.Response(500)
        if host == "zenodo.org":
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "total": 1,
                        "hits": [
                            {
                                "id": 7,
                                "doi": "10.1/house",
                                "modified": "2025-01-01T00:00:00+00:00",
                                "metadata": {
                                    "title": "House prices and housing features",
                                    "access_right": "open",
                                    "description": "House prices with area and number of rooms for each property.",
                                    "license": {"id": "cc-by-4.0"},
                                    "creators": [{"name": "A. Author"}],
                                },
                                "files": [
                                    {
                                        "key": "houses.csv",
                                        "size": len(CSV),
                                        "links": {
                                            "self": "https://zenodo.org/api/records/7/files/houses.csv/content"
                                        },
                                    }
                                ],
                            }
                        ],
                    }
                },
            )
        if host == "archive.ics.uci.edu":
            if path.endswith("/list"):
                return httpx.Response(
                    200, json={"status": 200, "data": [{"id": 477, "name": "Real Estate Valuation"}]}
                )
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "data": {
                        "uci_id": 477,
                        "name": "Real Estate Valuation",
                        "abstract": "House price of unit area in Taiwan.",
                        "tasks": ["Regression"],
                        "characteristics": ["Multivariate"],
                        "num_instances": 414,
                        "num_features": 6,
                        "data_url": "https://archive.ics.uci.edu/static/public/477/data.csv",
                        "dataset_doi": "10.1/HOUSE",
                        "variables": [{"name": "Y house price", "role": "Target", "type": "Continuous"}],
                    },
                },
            )
        if host == "www.openml.org":
            if "/data/list/" in path:
                return httpx.Response(
                    200,
                    json={
                        "data": {"dataset": [{"did": 40945, "name": "Titanic", "version": 1, "quality": []}]}
                    },
                )
            return httpx.Response(200, json=openml_fixture("jdf" if "features" in path else "jd", 40945))
        if host == "huggingface.co":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"source": []})


@pytest.fixture
def providers():
    return Providers()


@pytest.fixture
def make_client(settings, providers):
    migrate(settings.database_url)
    opened = []

    def make(**changes) -> TestClient:
        def files(request):
            if request.url.host == "www.openml.org":
                return httpx.Response(200, content=(FIXTURES / "openml" / "40945.arff").read_bytes())
            return httpx.Response(200, content=CSV)

        app = create_app(
            settings.model_copy(update=changes),
            provider_transport=transport(providers),
            file_transport=transport(files),
        )
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        return client

    yield make
    for client in opened:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


def wait(client, search_id, until=("completed", "failed", "cancelled"), seconds=20):
    deadline = time.time() + seconds
    while time.time() < deadline:
        body = client.get(f"/api/searches/{search_id}").json()
        if body["status"] in until and (body["job"] or {}).get("status") not in ("queued", "running"):
            return body
        time.sleep(0.03)
    raise AssertionError(f"search did not finish: {body['status']} {body['job']}")


def wait_job(client, job_id, seconds=30):
    deadline = time.time() + seconds
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def search(client, title="House Price Prediction", **body):
    response = client.post("/api/searches", json={"title": title, **body})
    assert response.status_code == 202, response.text
    return wait(client, response.json()["id"])


# ---------------------------------------------------------------- the main journey
def test_complete_user_journey(client):
    done = search(client)
    assert done["status"] == "completed" and done["demo"] is False
    assert done["understanding"]["domain"]["value"] == "Real estate" and len(done["queries"]) >= 3
    status = {p["provider"]: p["status"] for p in done["providers"]}
    assert status["zenodo"] == status["uci"] == status["library"] == "success"
    assert status["kaggle"] == status["datagov"] == "not_configured"
    assert done["insights"]["sources_ok"] == sum(s in ("success", "partial") for s in status.values())

    results = client.get(f"/api/searches/{done['id']}/results").json()
    assert [r["rank"] for r in results] == list(range(1, len(results) + 1))
    order = [r["evaluation"]["rank_score"] for r in results]
    assert order == sorted(order, reverse=True)
    top = next(r for r in results if r["dataset"]["provider"] in {"uci", "zenodo"})
    assert top["duplicates"][0]["reason"] == "same DOI", "one dataset on two providers is shown once"
    assert top["evaluation"]["quality"] is None, "no quality before an inspection"
    assert len(top["evaluation"]["dimensions"]) == 8

    # inspect the file, which adds verified numbers and a quality score
    dataset_id = top["dataset"]["id"]
    job = client.post(f"/api/datasets/{dataset_id}/inspect").json()
    assert wait_job(client, job["id"])["status"] == "completed"
    detail = client.get(f"/api/datasets/{dataset_id}", params={"search_id": done["id"]}).json()
    assert detail["dataset"]["inspection"] == "full" and detail["dataset"]["verified_rows"] == 600
    assert detail["evaluation"]["quality"] == 1.0 and detail["profile"]["preview"]["rows"][0] == [50, 1, 1000]
    assert detail["explanation"]["preprocessing"]

    # compare, save, find in history, export
    other = next(r for r in results if r["dataset"]["id"] != dataset_id)["dataset"]["id"]
    body = {"dataset_ids": [dataset_id, other], "search_id": done["id"]}
    compared = client.post("/api/compare", json=body).json()
    assert len(compared["datasets"]) == 2 and len(compared["combinations"]) == 1
    assert next(r for r in compared["rows"] if r["label"] == "Records")["values"][0] == "600"

    collection = client.post("/api/collections", json={"name": "Thesis"}).json()
    client.put(
        f"/api/collections/{collection['id']}/items/{dataset_id}",
        json={"search_id": done["id"], "note": "best"},
    )
    saved = client.get("/api/collections").json()[0]
    assert saved["items"][0]["note"] == "best" and saved["items"][0]["dataset"]["saved"]

    history = client.get("/api/searches", params={"q": "house"}).json()
    fresh = client.get(f"/api/searches/{done['id']}/results").json()
    assert fresh[0]["dataset"]["id"] == dataset_id, "a good inspection result moves the dataset up"
    assert history["total"] == 1 and history["items"][0]["top"][0] == fresh[0]["dataset"]["name"]
    assert client.get("/api/searches", params={"q": "100%"}).json()["total"] == 0

    report = client.get(f"/api/searches/{done['id']}/report").text
    assert (
        "# Dataset recommendations: House Price Prediction" in report
        and "not predict model accuracy" in report
    )
    rows = list(csv.DictReader(io.StringIO(client.get(f"/api/searches/{done['id']}/report?format=csv").text)))
    assert len(rows) == len(results) and rows[0]["scoring_version"]
    assert client.get(f"/api/searches/{done['id']}/report?format=json").json()["search"]["id"] == done["id"]
    assert "SHA-256" in client.get(f"/api/datasets/{dataset_id}/report").text
    assert "Can they be combined" in client.post("/api/compare/report", json=body).text
    seen = client.get("/api/notifications").json()
    assert seen["unseen"] == 2
    client.post("/api/notifications/seen")
    assert client.get("/api/notifications").json()["unseen"] == 0


def test_refinement_links_searches_and_reuses_the_cache(client, providers):
    first = search(client)
    calls = len(providers.calls)
    response = client.post(
        f"/api/searches/{first['id']}/refine", json={"geography": "India", "min_rows": 100_000}
    )
    second = wait(client, response.json()["id"])
    assert second["parent_id"] == first["id"] and second["understanding"]["geography"]["value"] == "India"
    needs = {g["requirement"] for g in second["gaps"]["gaps"]}
    assert "Geographic coverage" in needs
    assert len(providers.calls) - calls < calls, "unchanged queries come from the cache"
    assert next(p for p in second["providers"] if p["provider"] == "uci")["fetched_at"]


# ---------------------------------------------------------------- failures
def test_one_provider_down_does_not_stop_the_search(client, providers):
    providers.down = {"zenodo.org", "huggingface.co"}
    done = search(client)
    status = {p["provider"]: p for p in done["providers"]}
    assert done["status"] == "completed" and done["insights"]["relevant"] >= 1
    assert status["zenodo"]["status"] in ("failed", "unavailable") and status["zenodo"]["message"]
    assert "Zenodo" in done["gaps"]["not_searched"] and "Zenodo" not in done["gaps"]["searched"]

    # retry asks only what failed
    providers.down, providers.calls = set(), []
    client.app.state.services.registry.get("zenodo").http.breaker.success()
    client.post(f"/api/searches/{done['id']}/retry")
    again = wait(client, done["id"])
    assert {p["provider"]: p["status"] for p in again["providers"]}["zenodo"] == "success"
    assert not any("uci" in call for call in providers.calls)


def test_all_remote_providers_down_is_reported_honestly(client, providers):
    providers.down = {
        "zenodo.org",
        "huggingface.co",
        "archive.ics.uci.edu",
        "www.openml.org",
        "api.worldbank.org",
    }
    done = search(client, "Hyperspectral Coral Bleaching Zzz", providers=["zenodo", "uci"])
    assert done["gaps"]["outcome"] == "not_searched" and done["insights"]["sources_ok"] == 0
    assert client.get(f"/api/searches/{done['id']}/results").json() == []


def test_cancel(client, providers):
    providers.delay = 5
    started = client.post("/api/searches", json={"title": "House Price Prediction"}).json()
    time.sleep(0.3)
    assert client.post(f"/api/searches/{started['id']}/cancel").json() == {"cancelled": True}
    assert wait(client, started["id"], seconds=5)["status"] == "cancelled"


def test_failed_inspection_explains_itself(client):
    done = search(client)
    results = client.get(f"/api/searches/{done['id']}/results").json()
    target = next(r["dataset"] for r in results if r["dataset"]["access"] == "metadata_only")
    job = wait_job(client, client.post(f"/api/datasets/{target['id']}/inspect").json()["id"])
    assert job["status"] == "failed" and "direct file link" in job["error"]


def test_search_survives_a_restart(make_client, providers):
    """The process stops in the middle; the next start finishes the job without repeating finished providers."""
    providers.delay = 0.4
    first = make_client(worker_concurrency=1)
    search_id = first.post("/api/searches", json={"title": "House Price Prediction"}).json()["id"]
    cookies = dict(first.cookies)
    time.sleep(0.25)
    assert first.get(f"/api/searches/{search_id}").json()["status"] == "running"
    first.__exit__(None, None, None)
    providers.delay = 0
    second = make_client()
    second.cookies.update(cookies)
    done = wait(second, search_id)
    assert done["status"] == "completed" and done["insights"]["relevant"] >= 1
    first.__enter__()


# ---------------------------------------------------------------- access and input safety
def test_workspaces_cannot_see_each_other(make_client):
    mine, theirs = make_client(), make_client()
    done = search(mine)
    collection = mine.post("/api/collections", json={"name": "Private"}).json()["id"]
    theirs.post("/api/collections", json={"name": "Other"})
    base = f"/api/searches/{done['id']}"
    for call in (
        lambda: theirs.get(base),
        lambda: theirs.get(f"{base}/results"),
        lambda: theirs.get(f"{base}/report"),
        lambda: theirs.post(f"{base}/cancel"),
        lambda: theirs.post(f"{base}/refine", json={}),
        lambda: theirs.delete(base),
        lambda: theirs.delete(f"/api/collections/{collection}"),
        lambda: theirs.patch(f"/api/collections/{collection}", json={"name": "x"}),
    ):
        assert call().status_code == 404
    assert theirs.get("/api/searches").json()["total"] == 0
    dataset = mine.get(f"{base}/results").json()[0]["dataset"]["id"]
    leaked = theirs.get(f"/api/datasets/{dataset}", params={"search_id": done["id"]}).json()
    assert leaked["evaluation"] is None and leaked["search"] is None


def test_delete_everything(client):
    done = search(client)
    client.post("/api/collections", json={"name": "A"})
    assert client.delete("/api/workspace").status_code == 204
    assert client.get("/api/workspace").json()["exists"] is False
    assert client.get(f"/api/searches/{done['id']}").status_code == 404


def test_cookie_is_protected_and_token_is_not_stored(make_client):
    from sqlalchemy import select

    from datafindr.models import Workspace

    client = make_client(secure_cookies=True)
    response = client.post("/api/collections", json={"name": "A"})
    header = response.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header and "secure" in header
    token = header.split("=", 1)[1].split(";")[0]
    with client.app.state.services.db.session() as session:
        assert token not in session.scalar(select(Workspace.token_hash))


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": "x"},
        {"title": "1234"},
        {"title": "a" * 301},
        {"title": "Good title", "extra": 1},
        {"title": "Good title", "providers": ["nope"]},
        {"title": "Good title", "refinement": {"task": "magic"}},
    ],
)
def test_invalid_search_input(client, body):
    response = client.post("/api/searches", json=body)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


def test_cross_site_writes_are_blocked(client):
    evil = {"origin": "https://evil.test"}
    assert client.post("/api/collections", json={"name": "x"}, headers=evil).status_code == 403
    assert client.delete("/api/workspace", headers=evil).status_code == 403
    assert (
        client.post(
            "/api/collections", json={"name": "x"}, headers={"origin": "http://testserver"}
        ).status_code
        == 201
    )


def test_security_headers_and_api_errors(client):
    response = client.get("/api/health")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff" and response.headers["x-request-id"]
    assert client.get("/api/searches/not-an-id").status_code == 422
    assert client.get("/api/datasets/" + "0" * 32).status_code == 404


def test_rate_limit(make_client):
    client = make_client(search_limit_per_minute=2)
    codes = [client.post("/api/understand", json={"title": "House prices"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_uploads(client):
    ok = client.post("/api/documents", files={"file": ("a.md", b"# Air Quality in Delhi\nHourly data")})
    assert ok.json()["title"] == "Air Quality in Delhi"
    assert client.post("/api/documents", files={"file": ("a.exe", b"MZ")}).status_code == 422
    assert client.post("/api/documents", files={"file": ("a.txt", b"x" * 11_000_000)}).status_code == 413


def test_unexpected_errors_hide_details(settings, make_client, monkeypatch):
    client = make_client()
    monkeypatch.setattr("datafindr.api.routes.views.collection_view", lambda *_: 1 / 0)
    client.post("/api/collections", json={"name": "A"})
    quiet = TestClient(client.app, raise_server_exceptions=False, cookies=client.cookies)
    response = quiet.get("/api/collections")
    assert response.status_code == 500 and "ZeroDivision" not in response.text


def test_explorer_filters(client):
    search(client)
    everything = client.get("/api/datasets").json()
    assert everything["total"] == everything["facets"]["total"] > 0
    only = client.get("/api/datasets", params={"provider": "library", "sort": "name", "size": 5}).json()
    assert {d["provider"] for d in only["items"]} == {"library"} and len(only["items"]) <= 5
    assert client.get("/api/datasets", params={"q": "%"}).json()["total"] < everything["total"]


def test_status_page_has_no_user_content(client):
    search(client, "House Price Prediction Zebra")
    text = json.dumps(client.get("/api/status").json())
    assert "Zebra" not in text and "median" in text


def test_exports_neutralise_spreadsheet_formulas():
    from datafindr.reports import _safe

    assert _safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and _safe("normal") == "normal" and _safe(-5) == -5


def test_demo_mode_is_labelled(make_client, settings):
    client = make_client(demo_mode=True)
    done = search(client)
    assert client.get("/api/config").json()["demo"] and done["demo"]
    assert "Demonstration data" in client.get(f"/api/searches/{done['id']}/report").text
