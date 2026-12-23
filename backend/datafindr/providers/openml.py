"""OpenML REST API v1. Contract: official `openml` client; fixtures recorded by scikit-learn.

The documented API filters by exact name, tag or size but has no free-text search, so the active
catalogue is cached for a day and matched locally by dataset name.
"""

import asyncio
import math

from ..normalize import parse_date, parse_license, to_int
from ..schemas import DatasetFile, DatasetRecord, Feature, Task
from ..text import clean_text, content_tokens, readable_name
from .base import Provider

API = "https://www.openml.org/api/v1/json"
DETAILS_PER_QUERY = 6


class OpenML(Provider):
    id = "openml"
    label = "OpenML"
    homepage = "https://www.openml.org/search?type=data"
    docs = "https://www.openml.org/apis"
    description = "Machine-learning-ready tables with measured data characteristics."

    async def _catalog(self) -> list[dict]:
        answer = await self.get(
            f"{API}/data/list/status/active/limit/10000", ttl=self.settings.catalog_ttl_seconds
        )
        return (answer.get("data") or {}).get("dataset") or []

    async def search_one(self, query, limit):
        wanted = set(content_tokens(query))
        best: dict[str, tuple[float, dict]] = {}
        if not wanted:
            return [], None
        for item in await self._catalog():
            words = set(content_tokens(str(item.get("name", "")).replace("_", " ").replace("-", " ")))
            overlap = len(wanted & words)
            if not overlap or overlap / len(wanted) < 0.5:
                continue
            score = overlap / math.sqrt(len(wanted) * len(words))
            key = str(item["name"]).lower()
            # Keep one entry per name: the newest active version.
            if key not in best or (score, int(item.get("version", 0))) > (
                best[key][0],
                int(best[key][1].get("version", 0)),
            ):
                best[key] = (score, item)
        ranked = sorted(best.values(), key=lambda pair: (-pair[0], str(pair[1]["name"])))
        chosen = [item for _, item in ranked[: min(limit, DETAILS_PER_QUERY)]]
        loaded = await asyncio.gather(*(self._load(item) for item in chosen), return_exceptions=True)
        records = [record for record in loaded if isinstance(record, DatasetRecord)]
        if chosen and not records:
            raise next(error for error in loaded if isinstance(error, BaseException))
        return records, len(ranked)

    async def _load(self, item: dict) -> DatasetRecord:
        number = item["did"]
        ttl = self.settings.catalog_ttl_seconds
        page, features = await asyncio.gather(
            self.get(f"{API}/data/{number}", ttl=ttl), self.get(f"{API}/data/features/{number}", ttl=ttl)
        )
        return self.parse(
            item, page["data_set_description"], (features.get("data_features") or {}).get("feature") or []
        )

    @staticmethod
    def parse(item: dict, page: dict, features: list[dict]) -> DatasetRecord:
        number = str(page["id"])
        quality = {q["name"]: q.get("value") for q in item.get("quality") or []}
        target = page.get("default_target_attribute") or None
        targets = set((target or "").split(","))
        columns = [
            Feature(
                name=str(f["name"]),
                type=f.get("data_type"),
                role="target"
                if f.get("is_target") == "true" or f["name"] in targets
                else "id"
                if f.get("is_row_identifier") == "true"
                else "feature",
            )
            for f in features
            if f.get("name")
        ]
        target_type = next((c.type for c in columns if c.role == "target"), None)
        classes = to_int(quality.get("NumberOfClasses")) or 0
        tasks: list[Task] = []
        if target:
            if classes >= 2 or target_type in {"nominal", "string"}:
                tasks = ["classification"]
            elif target_type in {"numeric", "real", "integer"}:
                tasks = ["regression"]
        tags = page.get("tag") or []
        files = []
        if page.get("parquet_url"):
            files.append(
                DatasetFile(
                    name=f"{page['name']}.parquet",
                    format="parquet",
                    url=str(page["parquet_url"]).replace("http://", "https://"),
                )
            )
        if page.get("url"):
            files.append(DatasetFile(name=f"{page['name']}.arff", url=page["url"], format="arff"))
        description = page.get("description")
        if isinstance(description, list):
            description = " ".join(str(part) for part in description)
        creators = page.get("creator")
        counted = [to_int(f.get("number_of_missing_values")) for f in features]
        missing = to_int(quality.get("NumberOfMissingValues"))
        if missing is None and counted and all(value is not None for value in counted):
            missing = sum(value or 0 for value in counted)
        return DatasetRecord(
            provider="openml",
            external_id=number,
            name=readable_name(str(page["name"])),
            url=f"https://www.openml.org/d/{number}",
            description=clean_text(description, 3000),
            publisher=", ".join(creators[:3]) if isinstance(creators, list) else creators,
            tags=[tags] if isinstance(tags, str) else [str(tag) for tag in tags][:20],
            tasks=tasks,
            modalities=["tabular"],
            formats=sorted({f.format for f in files if f.format}),
            rows=to_int(quality.get("NumberOfInstances")),
            feature_count=to_int(quality.get("NumberOfFeatures")) or len(columns) or None,
            features=columns[:300],
            target=target,
            license=parse_license(page.get("licence")),
            published_at=parse_date(page.get("collection_date")),
            updated_at=parse_date(page.get("upload_date")),
            citation=clean_text(page.get("citation"), 1500),
            files=files,
            access="direct" if files else "metadata_only",
            missing_values=missing,
            source_urls=[u for u in [page.get("original_data_url")] if isinstance(u, str)],
            raw={
                "did": number,
                "version": page.get("version"),
                "status": page.get("status"),
                "md5_checksum": page.get("md5_checksum"),
                "quality": quality,
            },
        )
