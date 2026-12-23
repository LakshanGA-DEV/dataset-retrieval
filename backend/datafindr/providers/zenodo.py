"""Zenodo REST API. Docs: https://developers.zenodo.org (search limit: 30 requests a minute)."""

from ..normalize import format_from_name, parse_date, parse_doi, parse_license, to_int
from ..schemas import DatasetFile, DatasetRecord
from ..text import clean_text
from .base import Provider

API = "https://zenodo.org/api/records"


class Zenodo(Provider):
    id = "zenodo"
    label = "Zenodo"
    homepage = "https://zenodo.org"
    docs = "https://developers.zenodo.org"
    description = "Research data deposits with DOIs, versions and explicit licences."
    min_interval = 0.5
    max_queries = 3

    async def search_one(self, query, limit):
        words = [word for word in query.replace('"', " ").replace(":", " ").split() if word]
        answer = await self.get(
            API,
            {
                "q": " AND ".join(words),
                "type": "dataset",
                "size": min(limit, 25),
                "page": 1,
                "sort": "bestmatch",
            },
        )
        hits = answer.get("hits") or {}
        return [self.parse(item) for item in hits.get("hits") or []], to_int(hits.get("total"))

    @staticmethod
    def parse(item: dict) -> DatasetRecord:
        meta = item.get("metadata") or {}
        number = str(item["id"])
        files = [
            DatasetFile(
                name=f["key"],
                url=(f.get("links") or {}).get("self", ""),
                size_bytes=f.get("size"),
                format=format_from_name(f["key"]),
            )
            for f in item.get("files") or []
            if (f.get("links") or {}).get("self")
        ]
        right = meta.get("access_right")
        access = (
            "direct"
            if right == "open" and files
            else {
                "restricted": "restricted",
                "closed": "restricted",
                "embargoed": "restricted",
            }.get(right or "", "metadata_only")
        )
        places = [p.get("place") for p in meta.get("locations") or [] if p.get("place")]
        return DatasetRecord(
            provider="zenodo",
            external_id=number,
            name=clean_text(meta.get("title") or item.get("title"), 300) or number,
            url=(item.get("links") or {}).get("self_html") or f"https://zenodo.org/records/{number}",
            description=clean_text(meta.get("description"), 3000),
            publisher=", ".join(c["name"] for c in (meta.get("creators") or [])[:3] if c.get("name")) or None,
            tags=[str(word) for word in meta.get("keywords") or []][:20],
            formats=sorted({f.format for f in files if f.format}),
            license=parse_license(meta.get("license")),
            published_at=parse_date(meta.get("publication_date")),
            updated_at=parse_date(item.get("modified")),
            citation=item.get("doi_url"),
            doi=parse_doi(item.get("doi") or meta.get("doi")),
            files=files[:50],
            size_bytes=sum(f.size_bytes or 0 for f in files) or None,
            access=access,
            geography=", ".join(places[:3]) or None,
            access_note=None if access == "direct" else f"Access right on Zenodo: {right or 'not given'}.",
            popularity=(item.get("stats") or {}).get("downloads"),
            source_urls=[
                r["identifier"]
                for r in meta.get("related_identifiers") or []
                if r.get("relation") == "isDerivedFrom" and r.get("identifier")
            ][:3],
            raw={
                "id": number,
                "conceptrecid": item.get("conceptrecid"),
                "communities": [c.get("id") for c in meta.get("communities") or []],
                "checksums": [f.get("checksum") for f in item.get("files") or []][:10],
            },
        )
