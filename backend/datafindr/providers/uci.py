"""UCI Machine Learning Repository. Contract: the official `ucimlrepo` package."""

import asyncio

from ..normalize import parse_date, parse_doi, parse_modalities, parse_tasks, to_int
from ..schemas import DatasetFile, DatasetRecord, Feature
from ..text import clean_text
from .base import Provider

API = "https://archive.ics.uci.edu/api"
DETAILS_PER_QUERY = 8


class UCI(Provider):
    id = "uci"
    label = "UCI"
    homepage = "https://archive.ics.uci.edu"
    docs = "https://github.com/uci-ml-repo/ucimlrepo"
    description = "Curated classic datasets with documented variables and targets."

    async def search_one(self, query, limit):
        answer = await self.get(
            f"{API}/datasets/list",
            {"filter": "python", "search": query},
            ttl=self.settings.catalog_ttl_seconds,
        )
        items = answer.get("data") or []
        chosen = items[: min(limit, DETAILS_PER_QUERY)]
        pages = await asyncio.gather(
            *(
                self.get(f"{API}/dataset", {"id": item["id"]}, ttl=self.settings.catalog_ttl_seconds)
                for item in chosen
            ),
            return_exceptions=True,
        )
        records = [self.parse(page["data"]) for page in pages if isinstance(page, dict) and page.get("data")]
        if chosen and not records:
            raise next(page for page in pages if isinstance(page, BaseException))
        return records, len(items)

    @staticmethod
    def parse(data: dict) -> DatasetRecord:
        number = str(data["uci_id"])
        variables = data.get("variables") or []
        roles = {"Feature": "feature", "Target": "target", "ID": "id"}
        features = [
            Feature(
                name=str(v["name"]),
                type=v.get("type"),
                description=clean_text(v.get("description"), 300),
                role=roles.get(v.get("role") or "", "other"),
            )
            for v in variables
            if v.get("name")
        ]
        targets = [f.name for f in features if f.role == "target"]
        extra = data.get("additional_info") or {}
        summary = " ".join(filter(None, [clean_text(data.get("abstract")), clean_text(extra.get("summary"))]))
        flag = data.get("has_missing_values")
        missing = {"yes": True, "no": False}.get(flag.lower()) if isinstance(flag, str) else flag
        paper = data.get("intro_paper") or {}
        url = data.get("data_url")
        doi = data.get("dataset_doi")
        return DatasetRecord(
            provider="uci",
            external_id=number,
            name=clean_text(data.get("name"), 200) or number,
            url=data.get("repository_url") or f"https://archive.ics.uci.edu/dataset/{number}",
            description=clean_text(summary, 3000),
            publisher=", ".join((data.get("creators") or [])[:3]) or None,
            domain=data.get("area"),
            tags=[*(data.get("keywords") or [])],
            tasks=parse_tasks(data.get("tasks") or []),
            modalities=parse_modalities(data.get("characteristics") or []),
            formats=["csv"] if url else [],
            rows=to_int(data.get("num_instances")),
            feature_count=to_int(data.get("num_features")),
            features=features[:300],
            target=", ".join(targets[:3]) or None,
            published_at=parse_date(data.get("year_of_dataset_creation")),
            updated_at=parse_date(data.get("last_updated")),
            documentation_url=data.get("repository_url"),
            citation=clean_text(paper.get("title"), 500),
            doi=parse_doi(doi),
            files=[DatasetFile(name="data.csv", url=url, format="csv")] if url else [],
            access="direct" if url else "metadata_only",
            has_missing_values=missing,
            raw={
                "uci_id": number,
                "characteristics": data.get("characteristics"),
                "tasks": data.get("tasks"),
                "feature_types": data.get("feature_types"),
            },
        )
