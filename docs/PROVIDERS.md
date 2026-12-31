# Dataset sources

| Source | Interface used | Contract taken from | Key |
| --- | --- | --- | --- |
| Kaggle | `/api/v1/datasets/list` | Official `kagglesdk` package | `KAGGLE_USERNAME` and `KAGGLE_KEY`, or `KAGGLE_API_TOKEN` |
| UCI | `/api/datasets/list`, `/api/dataset` | Official `ucimlrepo` package | none |
| World Bank | API v2, World Development Indicators | `wbgapi` package | none |
| Data.gov | Catalog API v4 | Official documentation | `DATAGOV_API_KEY` |
| Hugging Face | `/api/datasets` and the dataset viewer | `huggingface_hub` package | `HF_TOKEN` (optional) |
| OpenML | REST API v1 | `openml` package, recorded answers | none |
| Zenodo | `/api/records` | Official documentation | none |
| Open Library Catalogs | bundled file | Documentation inside open-source packages | none |

## Verification status

The adapters are tested offline: OpenML against real recorded answers, the others against answers shaped like the
documented contract. In December 2026 the live checks were also run by hand, with keys for Kaggle and Data.gov:

| Source | Live result |
| --- | --- |
| Hugging Face, UCI, OpenML, Zenodo, Kaggle, Data.gov | Passed |
| World Bank | Answered, but refused a request in which one of the listed indicators was invalid, so no result came back. When that happens the adapter now asks for each indicator separately. This correction is tested offline and **has not been run live yet** |

A service can change at any time. To check again:

```bash
cd backend && uv run pytest -m live -rA
```

Pass criteria: each test returns at least one dataset with a name and a working link. Kaggle and Data.gov are skipped
without a key. These tests are not part of CI, so automated runs never send traffic to the services.

## Particular behaviour

- **OpenML** has no free-text search. Its list of active datasets is cached for a day and matched by name.
- **World Bank** indicators are presented as one dataset each, by country and year.
- **UCI** details are loaded for the first eight matches of a query.
- **Open Library Catalogs** come from packages, and a package can hold an old copy. `scripts/check_library_files.py` compares
  the links with what the publisher offers today. A changed or removed file carries a notice under *Check first*, and the
  current file is listed next to the old one. The link that was there before stays the default.
- **Kaggle** files need a signed-in account, so the app links to the page and does not inspect them.
- **Data.gov.in** is a separate source from Data.gov. Its documented API reads one resource at a time and offers no
  catalogue search, so it is listed as planned and never searched.

## When a source fails

Requests are retried twice with increasing delays, and only for errors that can pass. After four failures in a row a
source is paused for 60 seconds. Extra detail, such as row counts from the Hugging Face viewer, is tried once; if it
fails, the search results stay and the source is not paused. A slow query does not discard the others. Answers are cached for six hours, catalogues for a day. The interface names each
source that did not answer, gives the reason and offers a retry.

## Adding a source

1. Create `backend/datafindr/providers/yourname.py` with a `Provider` subclass: `id`, `label`, `homepage`, `docs`,
   `description` and `search_one(query, limit)`, which returns `DatasetRecord` objects.
2. Leave a field empty when the source does not publish it. Do not fill in a likely value.
3. Add the class to `PROVIDERS` in `registry.py`. If its files may be inspected, add the host to `download_hosts`.
4. Add a parsing test in `tests/test_providers.py` and a live test marked `live`.
