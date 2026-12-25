# DataFindr

Type a project title. DataFindr works out what kind of data the project needs, searches several public
dataset sources, removes duplicates, and ranks what it finds with a score you can open and check.

[![CI](https://github.com/LakshanGA-DEV/dataset-retrieval/actions/workflows/ci.yml/badge.svg)](https://github.com/LakshanGA-DEV/dataset-retrieval/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

**[Live demo](https://datafindr-khaki.vercel.app/)** (demonstration data, temporary storage) · **[See it in action](docs/images)**: screenshots on laptop and phone.

![The Discover page with results for House Price Prediction](docs/images/discover.jpg)

*Screenshots use demonstration mode, which is labelled at the top of every page.*

## Why I built it

Finding a dataset usually means opening six websites, repeating the same search and guessing from a title
whether the data fits. A single "quality score" does not help much either, because it hides what is known and
what is missing. DataFindr keeps those things apart:

- **Relevance**: does the documentation cover the subject of the project?
- **Task fit**: can it support the task, for example regression or segmentation?
- **Data quality**: measured from the file itself, and left empty until a file has been inspected.
- **Suitability**: the weighted combination for *this* project, shown with how much evidence it rests on.

Missing information is shown as missing. It is never turned into a low score or a guess. Suitability does not
predict how accurate a model will be.

## What it does

- Reads a title, a description, or a PDF, DOCX, TXT, Markdown or CSV file, and shows how it understood the
  project. Every field can be corrected before searching again.
- Searches the sources in parallel. One slow or broken source never stops the others.
- Merges the same dataset from different sources without merging different versions of it.
- Explains each result: strengths, what to check first, and how every part of the score was calculated.
- Lists research gaps, meaning project needs that no result meets.
- Inspects a published file on request: rows, columns, types, missing values, duplicates and distributions. You can
  choose which file. Archives of pictures are read too: sizes, damaged files, duplicates and class balance.
- Lets you say what matters most, for example enough data or an easy licence, and reorders the results at once.
- Gives Python code that loads each dataset with the source's own library, and a BibTeX entry to cite it.
- Compares up to five datasets and checks carefully whether they could be combined.
- Keeps history and collections, and exports reports as Markdown, CSV, JSON or BibTeX.
- Works on phones, by keyboard and with screen readers.

| Results | Dataset details |
| --- | --- |
| ![Search results](docs/images/results.jpg) | ![Dataset details with an inspected file](docs/images/dataset.jpg) |

## Quick start

You need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer.

```bash
git clone https://github.com/LakshanGA-DEV/dataset-retrieval.git
cd dataset-retrieval
make install
make demo      # sample data, nothing to configure
```

Open <http://localhost:8000>. To search the real sources, use `make run` instead. Kaggle and Data.gov need a
free key: copy `.env.example` to `backend/.env` and fill in the lines you need.

With Docker: `docker compose up --build`.

## Sources

| Source | Key | Status |
| --- | --- | --- |
| Open Library Catalogs (377 datasets documented in TensorFlow Datasets, scikit-learn, statsmodels and Vega) | none, bundled | Working, also offline |
| UCI, OpenML, World Bank, Zenodo | none | Built and tested against sample answers, **not yet run against the live service** |
| Hugging Face | optional | Same as above |
| Kaggle, Data.gov | required, free | Same as above |
| Data.gov.in | | Not integrated: its API has no catalogue search |

The machine used for development could not reach these services, so I am stating it plainly here. This command
checks all seven from your own computer:

```bash
cd backend && uv run pytest -m live -rA
```

Details for each source are in [docs/PROVIDERS.md](docs/PROVIDERS.md).

## How well does the ranking work?

Measured on 32 held-out project titles against the bundled catalogue. Only the 12 development titles were used
for tuning.

| Ranking | nDCG@10 | MRR | Recall@10 |
| --- | --- | --- | --- |
| Keyword overlap | 0.612 | 0.786 | 0.609 |
| BM25 | 0.758 | 0.964 | 0.716 |
| DataFindr relevance | 0.814 | 0.927 | 0.817 |
| **DataFindr suitability** | **0.824** (95% interval 0.747 to 0.895) | 0.930 | 0.820 |

Two honest limits: the relevance labels come from a single pass and nobody has checked them independently yet,
and the interval overlaps with BM25's (0.683 to 0.824). BM25 also has the better MRR. Method, data and further
results are in [docs/EVALUATION.md](docs/EVALUATION.md). Reproduce them with `make benchmark`.

## How it is built

```mermaid
flowchart LR
  A[Title or document] --> B[Interpretation]
  B --> C[Queries]
  C --> D[Source adapters]
  D --> E[Normalise and merge duplicates]
  E --> F[Score and explain]
  F --> G[Results, gaps, comparison]
  G --> H[File inspection]
  H --> F
```

FastAPI, SQLAlchemy and pandas on the server; React and TypeScript in the browser; SQLite by default or
PostgreSQL. Interpretation uses rules and a lexicon out of the box. A language model can be connected for that
one step, but it never produces or changes a score.

| Read | For |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Modules, data flow and decisions |
| [Scoring](docs/SCORING.md) | Every formula and threshold |
| [Evaluation](docs/EVALUATION.md) | Benchmark, baselines and limits |
| [Providers](docs/PROVIDERS.md) | Each source and how to add one |
| [API](docs/API.md) | Endpoints |
| [Deployment](docs/DEPLOYMENT.md) and [Operations](docs/OPERATIONS.md) | Running it, backups, monitoring |
| [Security and privacy](SECURITY.md) | Threats, controls, what is stored |
| [Project report](docs/REPORT.md) | What is done, what is not, and why |

## Development

```bash
make dev        # interface on :5173 with reload, API on :8000
make check      # lint, format and types
make test       # server and interface unit tests
make e2e        # browser tests, including accessibility checks
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT, see [LICENSE](LICENSE). Datasets keep their publishers' licences: DataFindr links to data and does not
re-host it. Third-party material is listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Lakshan G A, [@LakshanGA-DEV](https://github.com/LakshanGA-DEV)
