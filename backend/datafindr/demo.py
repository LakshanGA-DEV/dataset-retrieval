"""Demonstration mode: hand-written provider answers for well-known public datasets.

These are NOT live results. Demo mode is off by default, never used in production, and every screen
and report shows a "Demonstration data" label while it is on. The entries follow each provider's
real response format, so the normal adapters, scoring and storage code runs unchanged. Values that
could not be stated with confidence are left out.
"""

import json
from typing import Any
from urllib.parse import unquote

import httpx
from pydantic import SecretStr

from .config import PACKAGE_DIR, Settings
from .text import content_tokens


def demo_settings(settings: Settings) -> Settings:
    """Placeholder credentials so key-only providers take part; nothing leaves the process."""
    return settings.model_copy(
        update={
            "kaggle_api_token": SecretStr("demo"),
            "datagov_api_key": SecretStr("demo"),
            "llm_base_url": None,
        }
    )


def _matches(query: str, *texts: Any) -> bool:
    wanted = set(content_tokens(query))
    words = set(content_tokens(" ".join(str(text) for text in texts if text)))
    return bool(wanted) and len(wanted & words) >= max(1, round(0.6 * len(wanted)))


def demo_transport() -> httpx.MockTransport:
    data = json.loads((PACKAGE_DIR / "data" / "demo.json").read_text(encoding="utf-8"))

    def answer(request: httpx.Request) -> httpx.Response:
        host, path, params = request.url.host, request.url.path, request.url.params
        if host == "www.kaggle.com":
            hits = [
                d
                for d in data["kaggle"]
                if _matches(
                    params.get("search", ""), d["title"], d["subtitle"], [t["name"] for t in d["tags"]]
                )
            ]
            return httpx.Response(200, json=hits if params.get("page") == "1" else [])
        if host == "archive.ics.uci.edu":
            if path.endswith("/list"):
                query = params.get("search", "")
                hits = [
                    {"id": d["uci_id"], "name": d["name"]}
                    for d in data["uci"]
                    if _matches(query, d["name"], d["abstract"])
                ]
                return httpx.Response(200, json={"status": 200, "data": hits})
            found = next((d for d in data["uci"] if str(d["uci_id"]) == params.get("id")), None)
            return httpx.Response(200 if found else 404, json={"status": 200, "data": found})
        if host == "huggingface.co":
            hits = [
                d
                for d in data["huggingface"]
                if _matches(params.get("search", ""), d["id"], d["description"])
            ]
            return httpx.Response(200, json=hits)
        if host == "datasets-server.huggingface.co":
            size = data["huggingface_size"].get(params.get("dataset"))
            if path == "/size" and size:
                return httpx.Response(200, json={"size": {"dataset": {"num_rows": size}, "configs": []}})
            return httpx.Response(200, json={"parquet_files": []})
        if host == "www.openml.org":
            if "/data/list/" in path:
                return httpx.Response(200, json={"data": {"dataset": [d["list"] for d in data["openml"]]}})
            number = path.rsplit("/", 1)[-1]
            entry = next((d for d in data["openml"] if str(d["list"]["did"]) == number), None)
            if entry and "/features/" in path:
                return httpx.Response(200, json={"data_features": {"feature": entry["features"]}})
            return httpx.Response(
                200 if entry else 404, json={"data_set_description": entry and entry["page"]}
            )
        if host == "zenodo.org":
            query = params.get("q", "").replace(" AND ", " ")
            hits = [
                d
                for d in data["zenodo"]
                if _matches(query, d["metadata"]["title"], d["metadata"].get("keywords"))
            ]
            return httpx.Response(200, json={"hits": {"hits": hits, "total": len(hits)}})
        if host == "api.gsa.gov":
            hits = [d for d in data["datagov"] if _matches(params.get("q", ""), d["title"], d["keyword"])]
            return httpx.Response(200, json={"results": hits, "sort": "relevance"})
        if host == "api.worldbank.org":
            if "/search/" in path:
                query = unquote(path.rsplit("/", 1)[-1])
                hits = [
                    {"id": d["id"], "name": d["name"], "metatype": []}
                    for d in data["worldbank"]
                    if _matches(query, d["name"])
                ]
                return httpx.Response(
                    200, json={"source": [{"concept": [{"id": "Series", "variable": hits}]}]}
                )
            wanted = unquote(path.rsplit("/", 1)[-1]).split(";")
            rows = [d for d in data["worldbank"] if d["id"] in wanted]
            return httpx.Response(200, json=[{"page": 1, "total": len(rows)}, rows])
        return httpx.Response(404)

    return httpx.MockTransport(answer)
