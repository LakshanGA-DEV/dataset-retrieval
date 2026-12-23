"""Provider adapters against documented or recorded response shapes, and the HTTP safety net."""

import asyncio
import json

import httpx
import pytest
from conftest import openml_fixture, transport

from datafindr.providers import build_registry
from datafindr.providers.datagov import DataGov
from datafindr.providers.http import CircuitBreaker, ProviderError, ProviderHttp
from datafindr.providers.huggingface import HuggingFace
from datafindr.providers.kaggle import Kaggle
from datafindr.providers.openml import OpenML
from datafindr.providers.uci import UCI
from datafindr.providers.worldbank import WorldBank
from datafindr.providers.zenodo import Zenodo
from datafindr.schemas import SearchQuery


def queries(*texts):
    return [SearchQuery(text=t, kind="keywords") for t in texts]


async def no_sleep(_):
    return None


def http(handler, db=None, **kwargs):
    kwargs.setdefault("sleep", no_sleep)
    return ProviderHttp(
        "test", httpx.AsyncClient(transport=transport(handler), follow_redirects=True), db=db, **kwargs
    )


# ---------------------------------------------------------------- contracts
def test_openml_recorded_answer():
    page = openml_fixture("jd", 40945)["data_set_description"]
    features = openml_fixture("jdf", 40945)["data_features"]["feature"]
    quality = openml_fixture("jdq", 40945)["data_qualities"]["quality"]
    item = OpenML.parse({"quality": quality}, page, features)
    assert (item.name, item.rows, item.target, item.tasks) == (
        "Titanic",
        1309,
        "survived",
        ["classification"],
    )
    assert item.license.category == "open" and item.missing_values == 3855
    assert [f.name for f in item.features if f.role == "target"] == ["survived"]
    assert item.files[0].format == "arff" and item.access == "direct"


async def test_openml_searches_the_cached_catalogue(settings):
    def handler(request):
        path = request.url.path
        if "/data/list/" in path:
            names = ["Titanic", "titanic", "iris", "house_prices"]
            return httpx.Response(
                200,
                json={
                    "data": {
                        "dataset": [
                            {
                                "did": 40945 if n == "Titanic" else 61,
                                "name": n,
                                "version": 1 if n == "Titanic" else 0,
                                "quality": [],
                            }
                            for n in names
                        ]
                    }
                },
            )
        kind = "jdf" if "/features/" in path else "jd"
        return httpx.Response(200, json=openml_fixture(kind, int(path.rsplit("/", 1)[-1])))

    result = await OpenML(settings, http(handler)).search(queries("titanic survival"), 10)
    assert result.status == "success" and [r.external_id for r in result.records] == ["40945"]


def test_uci_contract():
    item = UCI.parse(
        {
            "uci_id": 320,
            "name": "Student Performance",
            "repository_url": "https://archive.ics.uci.edu/dataset/320/x",
            "data_url": "https://archive.ics.uci.edu/static/public/320/data.csv",
            "abstract": "Predict grades.",
            "area": "Social Science",
            "tasks": ["Classification", "Regression"],
            "characteristics": ["Multivariate"],
            "num_instances": 649,
            "num_features": 30,
            "has_missing_values": "no",
            "year_of_dataset_creation": 2008,
            "last_updated": "Fri Jan 05 2024",
            "creators": ["P. Cortez"],
            "additional_info": {"summary": "<b>More</b>"},
            "intro_paper": None,
            "variables": [{"name": "G3", "role": "Target", "type": "Integer", "description": "final"}],
        }
    )
    assert (item.rows, item.feature_count, item.target) == (649, 30, "G3")
    assert item.tasks == ["classification", "regression"] and item.modalities == ["tabular"]
    assert item.has_missing_values is False and item.updated_at.year == 2024
    assert item.license.category == "unknown", "the API gives no licence, so none is claimed"


def test_zenodo_contract():
    item = Zenodo.parse(
        {
            "id": 4995454,
            "doi": "10.5061/dryad.484tt",
            "modified": "2024-07-19T00:20:24+00:00",
            "links": {"self_html": "https://zenodo.org/records/4995454"},
            "metadata": {
                "title": "Crop yield",
                "access_right": "open",
                "license": {"id": "cc-zero"},
                "creators": [{"name": "A"}],
                "locations": [{"place": "Northeast US"}],
            },
            "files": [
                {
                    "key": "a.csv",
                    "size": 10,
                    "links": {"self": "https://zenodo.org/api/records/1/files/a.csv/content"},
                }
            ],
        }
    )
    assert item.access == "direct" and item.files[0].format == "csv" and item.geography == "Northeast US"
    closed = Zenodo.parse({"id": 1, "metadata": {"title": "x", "access_right": "embargoed"}})
    assert closed.access == "restricted"


def test_datagov_contract():
    item = DataGov.parse(
        {
            "title": "Survey",
            "identifier": "u",
            "slug": "survey",
            "publisher": "NCES",
            "keyword": ["k"],
            "dcat": {
                "accessLevel": "restricted public",
                "rights": "Ask first.",
                "spatial": "United States",
                "distribution": ["..."],
                "modified": "2023-06-22T20:25:39.652070",
            },
        }
    )
    assert (
        item.access == "restricted" and item.access_note == "Ask first." and item.geography == "United States"
    )


def test_kaggle_contract_old_and_new_field_names():
    new = Kaggle.parse(
        {"ref": "a/b", "title": "T", "licenseName": "CC0: Public Domain", "tags": [{"name": "regression"}]}
    )
    old = Kaggle.parse(
        {"ref": "a/b", "titleNullable": "T", "licenseNameNullable": "CC0: Public Domain", "tags": []}
    )
    assert new.name == old.name == "T" and old.license.category == "open"
    assert new.rows is None and new.access == "auth_required"


def test_huggingface_contract():
    item = HuggingFace.parse(
        {
            "id": "org/my_data",
            "tags": [
                "task_categories:text-classification",
                "modality:text",
                "license:mit",
                "arxiv:1234.5678",
            ],
            "gated": "auto",
        }
    )
    assert item.name == "My Data" and item.tasks == ["classification"] and item.access == "auth_required"


REJECTED = [
    {"message": [{"id": "120", "key": "Invalid value", "value": "The provided parameter value is not valid"}]}
]


def worldbank_with_codes(*codes, known=()):
    """Search lists `codes`; the indicator endpoint rejects any request naming a code not in `known`."""

    def handler(request):
        path = request.url.path
        if "/search/" in path:
            variables = [{"id": c, "name": "Cereal yield"} for c in codes]
            return httpx.Response(
                200, json={"source": [{"concept": [{"id": "Series", "variable": variables}]}]}
            )
        asked = path.rsplit("/", 1)[-1].split(";")
        if not set(asked) <= set(known):
            return httpx.Response(200, json=REJECTED)
        rows = [{"id": c, "name": c, "topics": []} for c in asked]
        return httpx.Response(200, json=[{"total": len(rows)}, rows])

    return handler


async def test_worldbank_one_rejected_code_does_not_hide_the_others(settings):
    handler = worldbank_with_codes("A.GOOD", "B.BAD", known={"A.GOOD"})
    result = await WorldBank(settings, http(handler)).search(queries("cereal yield"), 5)
    assert result.status == "success"
    assert [r.external_id for r in result.records] == ["A.GOOD"]


async def test_worldbank_rejecting_every_code_is_not_reported_as_success(settings):
    handler = worldbank_with_codes("B.BAD", "C.BAD")
    result = await WorldBank(settings, http(handler)).search(queries("cereal yield"), 5)
    assert result.status == "failed" and not result.records


async def test_worldbank_search_then_details(settings):
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if "/search/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "source": [
                        {
                            "concept": [
                                {"id": "Country", "variable": [{"id": "X"}]},
                                {
                                    "id": "Series",
                                    "variable": [
                                        {
                                            "id": "B",
                                            "metatype": [{"id": "IndicatorName", "value": "Rainfall"}],
                                        },
                                        {
                                            "id": "A",
                                            "metatype": [{"id": "IndicatorName", "value": "Cereal yield"}],
                                        },
                                    ],
                                },
                            ]
                        }
                    ]
                },
            )
        return httpx.Response(200, json=[{"total": 2}, [{"id": "A", "name": "Cereal yield", "topics": []}]])

    result = await WorldBank(settings, http(handler)).search(queries("cereal yield"), 5)
    assert seen[1].endswith("/indicator/A;B"), "name matches come first"
    assert result.records[0].url == "https://data.worldbank.org/indicator/A"


async def test_kaggle_paginates(settings):
    pages = []

    def handler(request):
        page = int(request.url.params["page"])
        pages.append(page)
        count = 20 if page == 1 else 3
        return httpx.Response(200, json=[{"ref": f"o/{page}-{i}", "title": "x"} for i in range(count)])

    ready = settings.model_copy(update={"kaggle_username": "u", "kaggle_key": _secret("k")})
    result = await Kaggle(ready, http(handler)).search(queries("x"), 25)
    assert pages == [1, 2] and len(result.records) == 23


async def test_datagov_follows_the_cursor(settings):
    def handler(request):
        assert request.headers["x-api-key"] == "k"
        after = request.url.params.get("after")
        return httpx.Response(
            200,
            json={
                "results": [{"title": after or "first", "identifier": after or "1"}],
                "after": None if after else "next",
            },
        )

    ready = settings.model_copy(update={"datagov_api_key": _secret("k")})
    result = await DataGov(ready, http(handler)).search(queries("x"), 25)
    assert [r.name for r in result.records] == ["first", "next"]


def _secret(value):
    from pydantic import SecretStr

    return SecretStr(value)


# ---------------------------------------------------------------- failure handling
async def test_missing_credentials_are_reported_not_hidden(settings):
    def handler(_):
        raise AssertionError("must not be called")

    result = await Kaggle(settings, http(handler)).search(queries("x"), 5)
    assert result.status == "not_configured" and "KAGGLE" in result.message


async def test_rejected_credentials_do_not_retry_or_open_the_breaker(settings):
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(401)

    client = http(handler)
    ready = settings.model_copy(update={"kaggle_api_token": _secret("bad")})
    result = await Kaggle(ready, client).search(queries("x"), 5)
    assert result.status == "failed" and "credentials" in result.message
    assert len(calls) == 1 and client.breaker.failures == 0


async def test_partial_failure_keeps_the_good_answers(settings):
    def handler(request):
        bad = "bad" in request.url.params["q"]
        return (
            httpx.Response(500)
            if bad
            else httpx.Response(
                200, json={"hits": {"hits": [{"id": 1, "metadata": {"title": "ok"}}], "total": 1}}
            )
        )

    result = await Zenodo(settings, http(handler, breaker=CircuitBreaker(99, 1))).search(
        queries("good", "bad"), 5
    )
    assert result.status == "partial" and (result.queries_ok, result.queries_total) == (1, 2)
    assert len(result.records) == 1 and result.message


async def test_unexpected_shape_is_a_failure_not_a_crash(settings):
    result = await Zenodo(settings, http(lambda _: httpx.Response(200, json=[1, 2]))).search(queries("x"), 5)
    assert result.status == "failed" and "unexpected shape" in result.message


async def test_retries_then_succeeds_and_honours_retry_after():
    waits, answers = (
        [],
        [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(503), httpx.Response(200, json=1)],
    )

    async def sleep(seconds):
        waits.append(seconds)

    client = http(lambda _: answers.pop(0), sleep=sleep)
    assert (await client.get_json("https://x.test/")).data == 1
    assert waits[0] >= 7 and 0 <= waits[1] <= 1.0 and client.health.retries == 2


async def test_timeouts_become_clear_errors():
    def handler(_):
        raise httpx.ReadTimeout("slow")

    with pytest.raises(ProviderError) as error:
        await http(handler).get_json("https://x.test/")
    assert error.value.kind == "timeout"


async def test_non_json_answer_is_not_retried():
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(200, text="<html>maintenance</html>")

    with pytest.raises(ProviderError):
        await http(handler).get_json("https://x.test/")
    assert len(calls) == 1


async def test_circuit_breaker_opens_and_recovers():
    clock = [0.0]
    healthy = [False]
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(200, json=1) if healthy[0] else httpx.Response(500)

    breaker = CircuitBreaker(3, 60, clock=lambda: clock[0])
    client = http(handler, breaker=breaker, max_retries=0)
    for _ in range(3):
        with pytest.raises(ProviderError):
            await client.get_json("https://x.test/")
    with pytest.raises(ProviderError) as error:
        await client.get_json("https://x.test/")
    assert error.value.kind == "circuit_open" and len(calls) == 3
    clock[0], healthy[0] = 61, True
    assert (await client.get_json("https://x.test/")).data == 1
    assert breaker.state == "closed"


async def test_cache_and_single_flight(db):
    calls = []

    async def handler(_):
        calls.append(1)
        await asyncio.sleep(0.02)
        return httpx.Response(200, json={"n": len(calls)})

    client = http(handler, db=db)
    answers = await asyncio.gather(*(client.get_json("https://x.test/", {"q": 1}, ttl=60) for _ in range(5)))
    assert len(calls) == 1 and {a.data["n"] for a in answers} == {1}
    assert sum(a.from_cache for a in answers) == 4 and client._flights == {}
    assert (await client.get_json("https://x.test/", {"q": 2}, ttl=60)).data == {"n": 2}


async def test_expired_cache_is_not_used(db):
    calls = []

    def handler(_):
        calls.append(1)
        return httpx.Response(200, json=1)

    client = http(handler, db=db)
    await client.get_json("https://x.test/", ttl=60)
    from datetime import timedelta

    from sqlalchemy import update

    from datafindr.models import ProviderCache, now

    with db.session() as session:
        session.execute(update(ProviderCache).values(expires_at=now() - timedelta(seconds=1)))
    assert not (await client.get_json("https://x.test/", ttl=60)).from_cache and len(calls) == 2


async def test_concurrency_is_bounded():
    active, peak = [0], [0]

    async def handler(_):
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        await asyncio.sleep(0.01)
        active[0] -= 1
        return httpx.Response(200, json=1)

    client = http(handler, concurrency=2)
    await asyncio.gather(*(client.get_json(f"https://x.test/{i}") for i in range(8)))
    assert peak[0] == 2


async def test_registry_states(settings):
    registry = build_registry(
        settings, None, transport(lambda _: httpx.Response(200, json={"hits": {"hits": []}}))
    )
    states = {p["id"]: p["state"] for p in registry.status()}
    assert states["kaggle"] == states["datagov"] == "needs_configuration"
    assert states["zenodo"] == "configured" and states["library"] == "bundled"
    assert states["datagovin"] == "not_implemented"
    await registry.get("zenodo").search(queries("x"), 5)
    assert {p["id"]: p["state"] for p in registry.status()}["zenodo"] == "queried"
    assert "k3y" not in json.dumps(registry.status(), default=str)
    await registry.close()


# ---------------------------------------------------------------- live checks (opt-in)
@pytest.mark.live
@pytest.mark.parametrize(
    "provider_id", ["huggingface", "uci", "openml", "zenodo", "worldbank", "kaggle", "datagov"]
)
async def test_live_provider(provider_id):
    """Real network. Run with: uv run pytest -m live"""
    from datafindr.config import Settings

    registry = build_registry(Settings(), None)
    provider = registry.get(provider_id)
    if not provider.configured:
        pytest.skip(provider.auth_hint)
    words = {"worldbank": "cereal yield", "openml": "titanic", "uci": "student"}.get(
        provider_id, "crop yield"
    )
    result = await provider.search(queries(words), 5)
    await registry.close()
    assert result.status == "success", result.message
    assert result.records and all(r.name and r.url.startswith("https://") for r in result.records)
