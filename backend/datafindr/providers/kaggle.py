"""Kaggle public API. Contract: the official `kagglesdk` package, `/api/v1/datasets/*`."""

import base64

from ..normalize import parse_date, parse_license, parse_modalities, parse_tasks
from ..schemas import DatasetRecord
from ..text import clean_text
from .base import Provider

API = "https://www.kaggle.com/api/v1"


class Kaggle(Provider):
    id = "kaggle"
    label = "Kaggle"
    homepage = "https://www.kaggle.com/datasets"
    docs = "https://www.kaggle.com/docs/api"
    description = "Large community catalogue covering most applied machine learning topics."
    auth = "required"
    auth_hint = "Add KAGGLE_USERNAME and KAGGLE_KEY (or KAGGLE_API_TOKEN) to search Kaggle."

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(s.kaggle_api_token or (s.kaggle_username and s.kaggle_key))

    def _headers(self) -> dict[str, str]:
        s = self.settings
        if s.kaggle_api_token:
            return {"Authorization": f"Bearer {s.kaggle_api_token.get_secret_value()}"}
        if s.kaggle_username and s.kaggle_key:
            pair = f"{s.kaggle_username}:{s.kaggle_key.get_secret_value()}"
            return {"Authorization": "Basic " + base64.b64encode(pair.encode()).decode()}
        return {}

    async def search_one(self, query, limit):
        records: list[DatasetRecord] = []
        for page in range(1, 4):  # the list endpoint returns 20 per page
            answer = await self.get(f"{API}/datasets/list", {"search": query, "page": page}, self._headers())
            items = answer.get("datasets") or [] if isinstance(answer, dict) else answer
            records += [self.parse(item) for item in items if not item.get("isPrivate")]
            if len(items) < 20 or len(records) >= limit:
                break
        return records[:limit], None

    @staticmethod
    def parse(item: dict) -> DatasetRecord:
        def pick(name: str):
            # Older responses suffix optional fields with "Nullable".
            return item.get(name) if item.get(name) is not None else item.get(f"{name}Nullable")

        ref = item["ref"]
        tags = [tag.get("name") or tag.get("ref") or "" for tag in item.get("tags") or []]
        version = item.get("currentVersionNumber")
        return DatasetRecord(
            provider="kaggle",
            external_id=ref,
            name=clean_text(pick("title"), 200) or ref.split("/")[-1].replace("-", " "),
            url=f"https://www.kaggle.com/datasets/{ref}",
            description=clean_text(pick("description") or pick("subtitle"), 3000),
            publisher=pick("ownerName") or ref.split("/")[0],
            tags=[t for t in tags if t][:20],
            tasks=parse_tasks(tags),
            modalities=parse_modalities(tags),
            license=parse_license(pick("licenseName")),
            updated_at=parse_date(pick("lastUpdated")),
            size_bytes=pick("totalBytes"),
            access="auth_required",
            access_note="Kaggle downloads need a free Kaggle account.",
            popularity=item.get("downloadCount"),
            raw={
                "ref": ref,
                "usabilityRating": pick("usabilityRating"),
                "voteCount": item.get("voteCount"),
                "currentVersionNumber": version,
            },
        )
