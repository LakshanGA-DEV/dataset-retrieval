"""Inspection: statistics on real data, hostile files and the download guard."""

import gzip
import io
import json
import zipfile

import httpx
import pandas as pd
import pytest
from conftest import FIXTURES, transport

from datafindr.inspection import InspectionError, inspect_dataset
from datafindr.inspection.fetch import PinnedBackend, check_url, is_public
from datafindr.inspection.readers import Limits, ReadError, read_table
from datafindr.inspection.service import choose_file
from datafindr.schemas import DatasetFile, DatasetRecord

LIMITS = Limits(max_rows=1000, max_columns=50, max_expanded=2_000_000, max_ratio=100)
HOST = "https://archive.ics.uci.edu/data"


def read(tmp_path, data: bytes, name="data.csv", limits=LIMITS, **kwargs):
    path = tmp_path / "file.bin"
    path.write_bytes(data)
    return read_table(path, name, limits, **kwargs)


def record(name="data.csv", url=None, **kwargs):
    kind = name.rsplit(".", 1)[-1]
    file = DatasetFile(name=name, url=url or f"{HOST}/{name}", format={"xlsx": "excel"}.get(kind, kind))
    return DatasetRecord(
        provider="t",
        external_id="1",
        name="x",
        url="https://example.org",
        files=[file],
        access=kwargs.pop("access", "direct"),
        **kwargs,
    )


def serve(data: bytes, **kwargs):
    return transport(lambda _: httpx.Response(200, content=data, **kwargs))


# ---------------------------------------------------------------- correct numbers
async def test_real_titanic_file_matches_pandas(settings):
    raw = (FIXTURES / "openml" / "40945.arff").read_bytes()
    result = await inspect_dataset(record("titanic.arff"), settings, serve(raw))
    p = result.profile
    assert (p["level"], p["rows"], p["verified_rows"], p["column_count"]) == ("full", 1309, 1309, 14)
    # The provider's own recorded quality figures are an independent check of the profile.
    quality = {
        q["name"]: q["value"]
        for q in json.loads((FIXTURES / "openml" / "jdq-40945.json").read_text())["data_qualities"]["quality"]
    }
    assert p["missing_cells"] == int(float(quality["NumberOfMissingValues"])) == 3855
    assert p["rows"] == int(float(quality["NumberOfInstances"]))
    columns = {c["name"]: c for c in p["columns"]}
    assert columns["survived"]["top_values"][0] == {"value": "0", "count": 809}
    assert columns["fare"]["stats"]["mean"] == pytest.approx(33.2955, abs=1e-3)
    assert len(p["preview"]["rows"]) == 20 and len(result.sha256) == 64


async def test_statistics_agree_with_an_independent_calculation(settings):
    frame = pd.DataFrame({"a": [1, 2, 2, None, 100], "b": ["x", "X", "X", "y", None], "c": [7] * 5})
    result = await inspect_dataset(record(), settings, serve(frame.to_csv(index=False).encode()))
    a, b, c = result.profile["columns"]
    assert (a["missing"], a["missing_share"], a["unique"], a["outliers"]) == (1, 0.2, 3, 1)
    assert a["stats"]["median"] == 2 and sum(bar["count"] for bar in a["histogram"]) == 4
    assert "inconsistent_case" in b["issues"] and "constant" in c["issues"]
    assert result.profile["duplicate_rows"] == 1 and result.profile["missing_cells"] == 2


@pytest.mark.parametrize("name", ["data.csv", "data.json", "data.jsonl", "data.parquet", "data.xlsx"])
def test_formats_agree(tmp_path, name):
    frame = pd.DataFrame({"n": range(30), "t": [f"v{i % 3}" for i in range(30)]})
    buffer = io.BytesIO()
    {
        "csv": lambda: buffer.write(frame.to_csv(index=False, sep=";").encode()),
        "json": lambda: buffer.write(frame.to_json(orient="records").encode()),
        "jsonl": lambda: buffer.write(frame.to_json(orient="records", lines=True).encode()),
        "parquet": lambda: frame.to_parquet(buffer),
        "xlsx": lambda: frame.to_excel(buffer, index=False),
    }[name.split(".")[1]]()
    table = read(tmp_path, buffer.getvalue(), name)
    assert table.frame.shape == (30, 2) and table.complete and table.total_rows == 30


def test_world_bank_archive(tmp_path):
    csv = '"Data Source","WDI",\n\n"Last Updated Date","2026-01-01",\n\n"Country Name","2020",\n"India","5.1",\n'
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("Metadata_Country_API.csv", "a,b\n1,2\n" * 100)
        archive.writestr("API_AG.csv", csv)
    table = read(tmp_path, data.getvalue(), "x.zip")
    assert table.member == "API_AG.csv" and list(table.frame.columns) == ["Country Name", "2020"]


# ---------------------------------------------------------------- partial results are labelled
def test_row_limit_makes_the_result_partial(tmp_path):
    table = read(tmp_path, b"a\n" + b"1\n" * 5000)
    assert not table.complete and table.total_rows is None and len(table.frame) == 1000


async def test_oversized_csv_is_partial_and_count_is_not_claimed(settings):
    small = settings.model_copy(update={"inspect_max_download_bytes": 1000})
    result = await inspect_dataset(record(), small, serve(b"a,b\n" + b"1,2\n" * 5000))
    assert result.level == "partial" and result.profile["verified_rows"] is None
    assert any("first part" in w for w in result.profile["warnings"])


# ---------------------------------------------------------------- hostile and broken files
def bomb() -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("bomb.csv", b"0" * 40_000_000)
    return data.getvalue()


def zipped(name: str) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(name, "a,b\n1,2\n")
    return data.getvalue()


@pytest.mark.parametrize(
    ("data", "name", "message"),
    [
        (bomb(), "x.zip", "unsafe size"),
        (zipped("../../etc/evil.csv"), "x.zip", "no table"),
        (zipped("/abs/evil.csv"), "x.zip", "no table"),
        (zipped("run.sh"), "x.zip", "no table"),
        (b"PK\x03\x04broken", "x.zip", "damaged"),
        (b"PAR1broken", "x.parquet", "damaged"),
        (b"<!DOCTYPE html><html>login</html>", "x.csv", "web page"),
        (b"\x7fELF\x02\x01", "x.csv", "cannot be inspected"),
        (b"%PDF-1.7", "x.csv", "cannot be inspected"),
        (b"a,b\n\x00\x01\x02", "x.csv", "binary"),
        (b'{"a": ', "x.json", "damaged"),
        (b"\n\n", "x.csv", "no rows"),
        (
            b",".join(b"c%d" % i for i in range(80)) + b"\n" + b",".join([b"1"] * 80),
            "x.csv",
            "more than 50 columns",
        ),
    ],
)
def test_unsafe_or_broken_files_are_refused(tmp_path, data, name, message):
    with pytest.raises(ReadError, match=message):
        read(tmp_path, data, name)


def test_gzip_expansion_is_counted_not_trusted(tmp_path):
    table = read(tmp_path, gzip.compress(b"a\n" + b"1\n" * 5_000_000), "x.csv.gz")
    assert not table.complete, "only the allowed amount was expanded"


async def test_worker_has_no_access_to_secrets(settings, monkeypatch):
    """Parsing runs in a process whose environment holds no credentials."""
    import asyncio

    seen = {}
    original = asyncio.create_subprocess_exec

    async def spy(*args, **kwargs):
        seen.update(kwargs["env"])
        return await original(*args, **kwargs)

    monkeypatch.setenv("KAGGLE_KEY", "secret-value")
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    await inspect_dataset(record(), settings, serve(b"a,b\n1,2\n"))
    assert seen and "secret-value" not in seen.values() and "KAGGLE_KEY" not in seen


async def test_temporary_files_are_removed(settings, tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "work"))
    (tmp_path / "work").mkdir()
    await inspect_dataset(record(), settings, serve(b"a,b\n1,2\n"))
    with pytest.raises(InspectionError):
        await inspect_dataset(record(), settings, serve(b"%PDF-1.7"))
    assert list((tmp_path / "work").iterdir()) == []


async def test_slow_worker_is_stopped(settings):
    quick = settings.model_copy(update={"inspect_timeout_seconds": 0})
    with pytest.raises(InspectionError, match="too long"):
        await inspect_dataset(record(), quick, serve(b"a,b\n1,2\n"))


# ---------------------------------------------------------------- server-side request forgery
@pytest.mark.parametrize(
    "url",
    [
        "http://archive.ics.uci.edu/x.csv",
        "https://archive.ics.uci.edu:8443/x.csv",
        "file:///etc/passwd",
        "https://user:pw@archive.ics.uci.edu/x.csv",
        "https://127.0.0.1/x.csv",
        "https://169.254.169.254/latest",
        "https://localhost/x.csv",
        "https://archive.ics.uci.edu.evil.test/x.csv",
        "https://evilhf.co/x.csv",
        "https://[::1]/x",
        "ftp://zenodo.org/x",
        "https://zenodo.org@evil.test/x",
    ],
)
def test_unsafe_links_are_refused(settings, url):
    with pytest.raises(InspectionError):
        check_url(url, settings.download_hosts)


@pytest.mark.parametrize("url", [f"{HOST}/x.csv", "https://cdn-lfs.hf.co/a", "https://data.cdc.gov/a.csv"])
def test_trusted_hosts_are_allowed(settings, url):
    check_url(url, settings.download_hosts)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "192.168.1.1",
        "172.16.0.1",
        "169.254.169.254",
        "0.0.0.0",
        "::1",
        "fc00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
        "64:ff9b::7f00:1",
        "224.0.0.1",
        "100.64.0.1",
        "2002:7f00:1::",
        "nonsense",
    ],
)
def test_private_addresses(address):
    assert not is_public(address)


def test_public_addresses():
    assert is_public("93.184.216.34") and is_public("2606:2800:220:1:248:1893:25c8:1946")


async def test_allowed_name_with_private_address_is_blocked():
    async def resolver(host, port):
        return ["93.184.216.34", "10.0.0.5"]

    with pytest.raises(InspectionError, match="private"):
        await PinnedBackend(resolver).connect_tcp("archive.ics.uci.edu", 443)


async def test_connection_uses_the_checked_address():
    used = []

    async def resolver(host, port):
        return ["93.184.216.34"]

    backend = PinnedBackend(resolver)

    class Inner:
        async def connect_tcp(self, host, *_):
            used.append(host)

    backend._inner = Inner()
    await backend.connect_tcp("archive.ics.uci.edu", 443)
    assert used == ["93.184.216.34"], "a second DNS answer cannot redirect the connection"


async def test_redirects_are_checked_too(settings):
    def handler(request):
        assert request.url.host == "archive.ics.uci.edu", "the unsafe hop must not be requested"
        return httpx.Response(302, headers={"location": "https://169.254.169.254/latest/meta-data"})

    with pytest.raises(InspectionError, match="trusted"):
        await inspect_dataset(record(), settings, transport(handler))


async def test_redirect_loops_end(settings):
    handler = transport(lambda r: httpx.Response(302, headers={"location": str(r.url)}))
    with pytest.raises(InspectionError, match="too many times"):
        await inspect_dataset(record(), settings, handler)


def test_restricted_datasets_are_never_fetched(settings):
    with pytest.raises(InspectionError):
        choose_file(record(access="restricted"), settings)
    with pytest.raises(InspectionError, match="direct file link"):
        choose_file(DatasetRecord(provider="t", external_id="1", name="x", url="https://x.y"), settings)


def test_file_choice_prefers_tables(settings):
    item = record()
    item.files = [
        DatasetFile(name=n, url=f"{HOST}/{n}", format=f)
        for n, f in [
            ("readme.csv", "csv"),
            ("img.zip", "zip"),
            ("main.csv", "csv"),
            ("train.parquet", "parquet"),
        ]
    ]
    assert choose_file(item, settings).name == "train.parquet"


def test_a_stray_line_end_does_not_stop_the_reader(tmp_path):
    data = b"name,age\nAnna,3\nBen\r Junior,4\nCara,5\n"
    table = read(tmp_path, data, "a.csv")
    assert list(table.frame.columns) == ["name", "age"] and len(table.frame) >= 3
