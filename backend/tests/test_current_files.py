"""Old copies in the bundled catalogue say so, and the publisher's current file is offered next to them."""

import json

import httpx
import pytest
from conftest import transport
from test_api import client, make_client, providers, search  # noqa: F401  (fixtures)

from datafindr.config import PACKAGE_DIR
from datafindr.inspection import inspect_dataset
from datafindr.inspection.service import choose_file, inspectable_files
from datafindr.providers.library import load_library
from datafindr.schemas import DatasetFile, DatasetRecord

UPDATES = json.loads((PACKAGE_DIR / "data" / "library_updates.json").read_text(encoding="utf-8"))
OLD, NEW = "https://zenodo.org/old.csv", "https://zenodo.org/new.csv"


def library(external_id):
    return next(r for r in load_library() if r.external_id == external_id)


def record(**changes):
    values = {
        "provider": "t", "external_id": "1", "name": "x", "url": "https://zenodo.org", "access": "direct",
        "files": [DatasetFile(name="old.csv", url=OLD, format="csv"), DatasetFile(name="new.csv", url=NEW, format="csv")],
        "notices": ["This copy is old."],
    }  # fmt: skip
    return DatasetRecord(**(values | changes))


def test_every_update_belongs_to_an_entry_and_the_rest_stay_silent():
    known = {r.external_id: r for r in load_library()}
    assert set(UPDATES) <= set(known)
    assert {i for i, r in known.items() if r.notices} == set(UPDATES)


def test_a_corrected_file_is_named_and_the_known_link_stays_first(settings):
    weather = library("vega/seattle-weather")
    assert "391 of 1,461 rows have another weather" in weather.notices[0]
    assert len(weather.files) == 2
    assert "altair-viz" in weather.files[0].url
    assert weather.files[1].url == UPDATES["vega/seattle-weather"]["file"]
    # The default does not change under anyone; the current file can be picked and is allowed.
    assert choose_file(weather, settings).url == weather.files[0].url
    assert choose_file(weather, settings, weather.files[1].url).url == weather.files[1].url
    assert len(inspectable_files(weather, settings)) == 2


def test_a_removed_file_is_named_without_a_replacement():
    temps = library("vega/seattle-temps")
    assert len(temps.files) == 1
    assert "no longer offers" in temps.notices[0]


@pytest.mark.parametrize(("wanted", "warned"), [(None, True), (OLD, True), (NEW, False)])
async def test_only_the_old_copy_carries_the_warning(settings, wanted, warned):
    answer = transport(lambda _: httpx.Response(200, content=b"a,b\n1,2\n3,4\n"))
    result = await inspect_dataset(record(), settings, answer, wanted=wanted)
    assert ("This copy is old." in result.profile["warnings"]) is warned


async def test_a_hash_of_a_part_is_not_presented_as_the_file(settings):
    data = b"a,b\n" + b"1,2\n" * 5000
    whole = await inspect_dataset(record(), settings, transport(lambda _: httpx.Response(200, content=data)))
    assert whole.profile["file_complete"] is True
    small = settings.model_copy(update={"inspect_max_download_bytes": 1000})
    part = await inspect_dataset(record(), small, transport(lambda _: httpx.Response(200, content=data)))
    assert part.profile["file_complete"] is False
    assert part.sha256 != whole.sha256


def test_a_search_puts_the_notice_first_in_what_to_check(client):  # noqa: F811
    done = search(client, "Seattle weather prediction", providers=["library"])
    results = client.get(f"/api/searches/{done['id']}/results").json()
    weather = next(r for r in results if r["dataset"]["name"] == "Seattle-weather")
    assert weather["dataset"]["notices"][0].startswith("The publisher has changed this file")
    assert weather["explanation"]["limitations"][0] == weather["dataset"]["notices"][0]
    others = [r for r in results if not r["dataset"]["notices"]]
    assert others
    assert not any("publisher has changed" in " ".join(r["explanation"]["limitations"]) for r in others)
