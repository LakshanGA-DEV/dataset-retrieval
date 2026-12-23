"""Data.gov Catalog API v4 (replaced CKAN). Docs: https://resources.data.gov/catalog-api/."""

from ..normalize import format_from_name, parse_date, parse_format, parse_license
from ..schemas import DatasetFile, DatasetRecord
from ..text import clean_text
from .base import Provider

API = "https://api.gsa.gov/technology/datagov/v4/search"


class DataGov(Provider):
    id = "datagov"
    label = "Data.gov"
    homepage = "https://catalog.data.gov"
    docs = "https://resources.data.gov/catalog-api/"
    description = "United States federal, state and local government data."
    auth = "required"
    auth_hint = "Add a free DATAGOV_API_KEY from api.data.gov to search Data.gov."
    max_queries = 3

    @property
    def configured(self) -> bool:
        return self.settings.datagov_api_key is not None

    async def search_one(self, query, limit):
        key = self.settings.datagov_api_key
        headers = {"X-Api-Key": key.get_secret_value()} if key else {}
        records: list[DatasetRecord] = []
        params = {"q": query, "per_page": min(limit, 25)}
        for _ in range(2):  # cursor pagination
            answer = await self.get(API, params, headers)
            records += [self.parse(item) for item in answer.get("results") or []]
            if len(records) >= limit or not answer.get("after"):
                break
            params = {**params, "after": answer["after"]}
        return records[:limit], None

    @staticmethod
    def parse(item: dict) -> DatasetRecord:
        dcat = item.get("dcat") or {}
        files, formats = [], set()
        for entry in dcat.get("distribution") or []:
            if not isinstance(entry, dict):
                continue
            url = entry.get("downloadURL")
            kind = (
                parse_format(entry.get("format"))
                or parse_format(entry.get("mediaType"))
                or format_from_name(url or "")
            )
            if kind:
                formats.add(kind)
            if url and str(url).startswith("https://"):
                files.append(
                    DatasetFile(
                        name=entry.get("title") or url.rsplit("/", 1)[-1] or "file", url=url, format=kind
                    )
                )
        level = dcat.get("accessLevel") or item.get("accessLevel")
        access = (
            "restricted"
            if level in {"restricted public", "non-public"}
            else "direct"
            if files
            else "metadata_only"
        )
        publisher = item.get("publisher") or dcat.get("publisher")
        if isinstance(publisher, dict):
            publisher = publisher.get("name")
        slug = item.get("slug") or item["identifier"]
        spatial = dcat.get("spatial")
        return DatasetRecord(
            provider="datagov",
            external_id=str(slug)[:300],
            name=clean_text(item.get("title"), 300) or str(slug),
            url=f"https://catalog.data.gov/dataset/{slug}",
            description=clean_text(item.get("description") or dcat.get("description"), 3000),
            publisher=publisher,
            tags=[str(k) for k in item.get("keyword") or []][:20],
            domain=next(iter(item.get("theme") or []), None),
            formats=sorted(formats),
            license=parse_license(dcat.get("license")),
            published_at=parse_date(dcat.get("issued")),
            updated_at=parse_date(dcat.get("modified")),
            documentation_url=dcat.get("describedBy") or dcat.get("landingPage"),
            files=files[:50],
            access=access,
            access_note=dcat.get("rights") if access == "restricted" else None,
            geography=spatial if isinstance(spatial, str) and any(c.isalpha() for c in spatial) else None,
            time_coverage=dcat.get("temporal"),
            popularity=item.get("popularity"),
            raw={
                "identifier": item.get("identifier"),
                "accessLevel": level,
                "accrualPeriodicity": dcat.get("accrualPeriodicity"),
                "harvest_record": item.get("harvest_record"),
            },
        )
