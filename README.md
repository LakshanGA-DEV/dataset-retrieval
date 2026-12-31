# DataFindr

Type a project title. DataFindr works out what kind of data the project needs, searches several public
dataset sources, removes duplicates, and ranks what it finds with a score you can open and check.

[![CI](https://github.com/LakshanGA-DEV/dataset-retrieval/actions/workflows/ci.yml/badge.svg)](https://github.com/LakshanGA-DEV/dataset-retrieval/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

**[Live demo](https://datafindr-khaki.vercel.app/)** (demonstration data, temporary storage) · **[See it in action](docs/images)**: screenshots on laptop and phone.

![The Discover page with results for House Price Prediction](docs/images/discover.jpg)

*Every feature in pictures: [Screenshots](#screenshots).*

## Landing page

Open `/landing.html` in the running app. Everything on it moves and can be tried out.

![DataFindr landing page](docs/images/landing-page.webp)

<details>
<summary>On a phone</summary>

<img src="docs/images/landing-page-phone.webp" alt="DataFindr landing page on a phone" width="300">

</details>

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
- Searches all sources in parallel, or only the ones you choose. One slow or broken source never stops the others.
- Merges the same dataset from different sources without merging different versions of it.
- Explains each result: strengths, what to check first, and how every part of the score was calculated.
- Lists research gaps, meaning project needs that no result meets.
- Inspects a published file on request: rows, columns, types, missing values, duplicates and distributions. You can
  choose which file. Archives of pictures are read too: sizes, damaged files, duplicates and class balance.
- **Warns when a catalogue links to an old copy** that the publisher has changed since, and lists the current file too.
- Points out problems that are easy to miss: gaps written as "?" or -999, decimal commas, prices such as "$1,200", columns
  that repeat each other, and columns that give the answer away.
- Shows which columns go together, starting with the one you want to predict.
- **Checks a file of your own** in the same way. The file is read once and never stored.
- Writes a **starter notebook** for a dataset or for your own file: load, clean, split, and train a first baseline.
- Suggests similar datasets among those already found.
- Lets you say what matters most, for example enough data or an easy licence, and reorders the results at once.
- Gives Python code that loads each dataset with the source's own library, and a BibTeX entry to cite it.
- Compares up to five datasets and checks carefully whether they could be combined.
- Keeps history and collections, and exports reports as Markdown, CSV, JSON or BibTeX.
- Works on phones, by keyboard and with screen readers.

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
| Open Library Catalogs: 575 datasets documented in TensorFlow Datasets, scikit-learn, statsmodels, Vega, PMLB, PyTorch Geometric, torchvision and torchaudio | none, bundled | Working, also offline |
| UCI, OpenML, Zenodo | none | Confirmed live in December 2026 |
| Hugging Face | optional | Confirmed live |
| Kaggle, Data.gov | required, free | Confirmed live |
| World Bank | none | Reached live, but it returned nothing because one indicator code was refused. That is corrected; **the corrected version has not been run live yet** |
| Data.gov.in | | Not integrated: its API has no catalogue search |

The live checks are run by hand, so automated tests never send traffic to these services. To repeat them:

```bash
cd backend && uv run pytest -m live -rA
```

Details for each source are in [docs/PROVIDERS.md](docs/PROVIDERS.md).

## How well does it work?

**Ranking.** Two sets of project titles that were not used for tuning, measured against the bundled catalogue
(nDCG@10, where 1.0 is a perfect order):

| Ranking | First set, 32 projects | Second set, 24 projects |
| --- | --- | --- |
| Keyword overlap | 0.612 | 0.632 |
| BM25 | 0.759 | 0.796 |
| DataFindr 0.2 | 0.830 | 0.706 |
| **DataFindr 0.3** | **0.847** | **0.860** |

On the second set version 0.2 ranked *worse* than plain BM25. Version 0.3 corrects that.

**Understanding a title.** 38 real graduate projects from [Duke University](https://datascience.duke.edu/capstones/),
labelled before the program read them and not used to improve it. They are hard titles, full of company names:

| Read correctly | 0.2 | 0.3 |
| --- | --- | --- |
| Research field | 61% | **84%** |
| Task | 72% | **83%** |
| Data type | 53% | **78%** |
| Place | 95% | **100%** |

Ordinary titles such as "Crop Yield Prediction Using Machine Learning" are read better, but about one hard title in five
still needs a correction. That is why every field can be changed under **Refine**.

**Duplicates.** 40 labelled pairs: nothing merged by mistake, 15 of 16 real duplicates found.

Limits: the labels come from a single pass, made alongside the rules they test, and **no independent person has checked them
yet**. The ranking intervals still overlap with BM25's. Method, data and further results are in
[docs/EVALUATION.md](docs/EVALUATION.md). Reproduce the benchmark with `make benchmark`.

## Screenshots

Pictures labelled "Demonstration data, not live results" come from demonstration mode, which has sample answers for every
source. The others show a normal run with the bundled catalogue and real public files: the Adult census table from PMLB
and the Titanic passenger list.

### Finding datasets

| Discover: ranked matches for a project title | A description and the choice of sources |
| --- | --- |
| ![Discover: ranked matches for a project title](docs/images/discover.jpg) | ![A description and the choice of sources](docs/images/sources.jpg) |
| **Correcting how the project was understood** | **All results with relevance, task fit, quality and evidence** |
| ![Correcting how the project was understood](docs/images/refine.jpg) | ![All results with relevance, task fit, quality and evidence](docs/images/results.jpg) |
| **Your own priorities reorder the results** | **Research gaps: what no dataset covers** |
| ![Your own priorities reorder the results](docs/images/priorities.jpg) | ![Research gaps: what no dataset covers](docs/images/gaps.jpg) |

### Understanding one dataset

| Suitability, strengths and what to check first | How every part of the score was calculated |
| --- | --- |
| ![Suitability, strengths and what to check first](docs/images/dataset.jpg) | ![How every part of the score was calculated](docs/images/scores.jpg) |
| **Inspection of a real file with 48,842 rows** | **Which columns go together** |
| ![Inspection of a real file with 48,842 rows](docs/images/inspection.jpg) | ![Which columns go together](docs/images/relationships.jpg) |
| **Distribution of every column** | **Suggested preparation, loading code and starter notebook** |
| ![Distribution of every column](docs/images/columns.jpg) | ![Suggested preparation, loading code and starter notebook](docs/images/prepare-and-load.jpg) |
| **Similar datasets** | **Files and licence before a download** |
| ![Similar datasets](docs/images/similar.jpg) | ![Files and licence before a download](docs/images/download.jpg) |
| **An outdated copy is named, and the current file is offered** | |
| ![An outdated copy is named, and the current file is offered](docs/images/outdated-file.jpg) | |

### Your own data

| Checking a file of your own | A column that gives the answer away |
| --- | --- |
| ![Checking a file of your own](docs/images/check.jpg) | ![A column that gives the answer away](docs/images/leak.jpg) |

### Keeping and comparing

| Comparing up to five datasets | Scores side by side, and whether tables can be combined |
| --- | --- |
| ![Comparing up to five datasets](docs/images/compare.jpg) | ![Scores side by side, and whether tables can be combined](docs/images/combine.jpg) |
| **Saving to a collection** | **Collections with notes and exports** |
| ![Saving to a collection](docs/images/save.jpg) | ![Collections with notes and exports](docs/images/collections.jpg) |
| **Explorer: everything found so far** | **History of searches** |
| ![Explorer: everything found so far](docs/images/explorer.jpg) | ![History of searches](docs/images/history.jpg) |
| **Finished searches and inspections** | |
| ![Finished searches and inspections](docs/images/notifications.jpg) | |

### On a phone

| Discover | Results | Relationships |
| --- | --- | --- |
| ![Discover on a phone](docs/images/phone.jpg) | ![Results on a phone](docs/images/phone-results.jpg) | ![Relationships on a phone](docs/images/phone-relationships.jpg) |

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
