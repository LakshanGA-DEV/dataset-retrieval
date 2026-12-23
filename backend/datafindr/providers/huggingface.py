"""Hugging Face Hub. Contract: huggingface_hub client (`HfApi.list_datasets`, dataset viewer)."""

from ..normalize import (
    format_from_name,
    parse_date,
    parse_doi,
    parse_license,
    parse_modalities,
    parse_tasks,
    to_int,
)
from ..schemas import DatasetFile, DatasetRecord
from ..text import clean_text, readable_name
from .base import Provider

HUB = "https://huggingface.co"
VIEWER = "https://datasets-server.huggingface.co"


class HuggingFace(Provider):
    id = "huggingface"
    label = "Hugging Face"
    homepage = "https://huggingface.co/datasets"
    docs = "https://huggingface.co/docs/hub/api"
    description = "Community and research datasets, strongest for text, vision and audio."
    auth = "optional"
    auth_hint = "HF_TOKEN raises the rate limit."

    def _headers(self) -> dict[str, str]:
        token = self.settings.hf_token
        return {"Authorization": f"Bearer {token.get_secret_value()}"} if token else {}

    async def search_one(self, query, limit):
        items = await self.get(
            f"{HUB}/api/datasets",
            {"search": query, "limit": limit, "full": "true", "sort": "downloads"},
            self._headers(),
        )
        return [
            self.parse(item) for item in items if not item.get("private") and not item.get("disabled")
        ], None

    @staticmethod
    def parse(item: dict) -> DatasetRecord:
        name = item["id"]
        card = item.get("cardData") or {}
        tagged: dict[str, list[str]] = {}
        plain: list[str] = []
        for tag in item.get("tags") or []:
            key, _, value = str(tag).partition(":")
            if value:
                tagged.setdefault(key, []).append(value)
            else:
                plain.append(tag)
        siblings = [entry.get("rfilename", "") for entry in item.get("siblings") or []]
        formats = [*tagged.get("format", []), *(format_from_name(name) for name in siblings)]
        title = card.get("pretty_name") or name.split("/")[-1].replace("_", " ").replace("-", " ")
        gated = item.get("gated") not in (None, False)
        return DatasetRecord(
            provider="huggingface",
            external_id=name,
            name=readable_name(clean_text(title, 200) or name),
            url=f"{HUB}/datasets/{name}",
            description=clean_text(item.get("description"), 3000),
            publisher=item.get("author") or (name.split("/")[0] if "/" in name else None),
            tags=[*plain, *tagged.get("task_ids", [])][:20],
            tasks=parse_tasks([*tagged.get("task_categories", []), *tagged.get("task_ids", [])]),
            modalities=parse_modalities(tagged.get("modality", [])),
            formats=sorted({f for f in formats if f and f != "text"}),
            license=parse_license(card.get("license") or next(iter(tagged.get("license", [])), None)),
            published_at=parse_date(item.get("createdAt")),
            updated_at=parse_date(item.get("lastModified")),
            documentation_url=f"{HUB}/datasets/{name}" if "README.md" in siblings else None,
            citation=clean_text(item.get("citation"), 1500),
            doi=parse_doi(next(iter(tagged.get("doi", [])), None)),
            access="auth_required" if gated else "unverified",
            access_note="The owner asks you to accept terms on Hugging Face first." if gated else None,
            popularity=item.get("downloads"),
            raw={
                "id": name,
                "tags": item.get("tags"),
                "downloads": item.get("downloads"),
                "likes": item.get("likes"),
                "papers": [f"https://arxiv.org/abs/{p}" for p in tagged.get("arxiv", [])[:3]],
                "sha": item.get("sha"),
            },
        )

    async def details(self, record: DatasetRecord) -> DatasetRecord:
        if record.access == "auth_required":
            return record
        size = await self.get(
            f"{VIEWER}/size", {"dataset": record.external_id}, self._headers(), optional=True
        )
        summary = (size.get("size") or {}).get("dataset") or {}
        configs = (size.get("size") or {}).get("configs") or []
        update: dict = {
            "rows": to_int(summary.get("num_rows")),
            "size_bytes": to_int(
                summary.get("num_bytes_original_files") or summary.get("num_bytes_parquet_files")
            ),
        }
        # A partial answer covers only the converted part, so its count is not the real total.
        if size.get("partial"):
            update["rows"] = None
        if len(configs) == 1:
            update["feature_count"] = to_int(configs[0].get("num_columns"))
        files = await self.get(
            f"{VIEWER}/parquet", {"dataset": record.external_id}, self._headers(), optional=True
        )
        update["files"] = [
            DatasetFile(
                name=f"{f['config']}/{f['split']}/{f['filename']}",
                url=f["url"],
                size_bytes=f.get("size"),
                format="parquet",
            )
            for f in (files.get("parquet_files") or [])[:20]
        ]
        if update["files"]:
            update["access"] = "direct"
        return record.model_copy(update=update)
