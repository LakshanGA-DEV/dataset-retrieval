"""World Bank World Development Indicators. Contract: `wbgapi` (API v2, source 2).

Each indicator is a country-by-year table, so it is presented as a dataset of its own.
"""

import asyncio
from urllib.parse import quote

from ..normalize import parse_license
from ..schemas import DatasetFile, DatasetRecord
from ..text import clean_text, content_tokens
from .base import Provider
from .http import ProviderError

API = "https://api.worldbank.org/v2"


class WorldBank(Provider):
    id = "worldbank"
    label = "World Bank"
    homepage = "https://data.worldbank.org"
    docs = "https://datahelpdesk.worldbank.org/knowledgebase/topics/125589"
    description = "Country-level development indicators by year."
    max_queries = 3

    async def search_one(self, query, limit):
        answer = await self.get(
            f"{API}/en/sources/2/search/{quote(query, safe='')}", {"format": "json", "per_page": 1000}
        )
        ids = self.series_ids(answer, query)
        if not ids:
            return [], 0
        chosen = ids[: min(limit, 12)]
        rows = await self.indicator_rows(chosen)
        if rows is None:
            rows = await self.one_by_one(chosen)
        return [self.parse(row) for row in rows], len(ids)

    async def indicator_rows(self, codes: list[str]) -> list[dict] | None:
        """Details of the given series, or None when the request is rejected.

        A rejection arrives as HTTP 200 with a message in place of the rows.
        """
        answer = await self.get(
            f"{API}/en/indicator/{';'.join(codes)}",
            {"format": "json", "per_page": 100, "source": 2},
            ttl=self.settings.catalog_ttl_seconds,
        )
        if isinstance(answer, list) and len(answer) > 1:
            return answer[1] or []
        return None

    async def one_by_one(self, codes: list[str]) -> list[dict]:
        """The search can list a series that the details request refuses, which spoils a whole batch."""
        answers = await asyncio.gather(
            *(self.indicator_rows([code]) for code in codes), return_exceptions=True
        )
        rows = [row for answer in answers if isinstance(answer, list) for row in answer]
        if rows:
            return rows
        for answer in answers:
            if isinstance(answer, BaseException):
                raise answer
        raise ProviderError("The provider gave no details for its own search results.", "invalid")

    @staticmethod
    def series_ids(answer: object, query: str) -> list[str]:
        """Series matched by the metadata search, those with query words in the name first."""
        if not isinstance(answer, dict) or not answer.get("source"):
            return []
        source = answer["source"]
        concepts = (source[0] if isinstance(source, list) else source).get("concept") or []
        wanted = set(content_tokens(query))
        scored: list[tuple[int, int, str]] = []
        for concept in concepts:
            if str(concept.get("id", "")).lower() != "series":
                continue
            for variable in concept.get("variable") or []:
                name = variable.get("name") or next(
                    (
                        m.get("value", "")
                        for m in variable.get("metatype") or []
                        if m.get("id") == "IndicatorName"
                    ),
                    "",
                )
                scored.append((-len(wanted & set(content_tokens(name))), len(scored), variable["id"]))
        return list(dict.fromkeys(item[2] for item in sorted(scored)))

    @staticmethod
    def parse(row: dict) -> DatasetRecord:
        code = row["id"]
        topics = [str(t.get("value", "")).strip() for t in row.get("topics") or [] if t.get("value")]
        return DatasetRecord(
            provider="worldbank",
            external_id=code,
            name=clean_text(row.get("name"), 300) or code,
            url=f"https://data.worldbank.org/indicator/{code}",
            description=clean_text(row.get("sourceNote"), 3000),
            publisher="World Bank",
            domain=topics[0] if topics else None,
            tags=topics,
            modalities=["time_series", "tabular"],
            formats=["csv"],
            license=parse_license("CC BY 4.0"),
            documentation_url=f"https://data.worldbank.org/indicator/{code}",
            citation=clean_text(row.get("sourceOrganization"), 1000),
            files=[
                DatasetFile(
                    name=f"{code}.zip",
                    format="zip",
                    url=f"{API}/en/indicator/{quote(code)}?downloadformat=csv",
                )
            ],
            access="direct",
            geography="Countries worldwide",
            raw={"id": code, "source": row.get("source"), "unit": row.get("unit")},
        )
