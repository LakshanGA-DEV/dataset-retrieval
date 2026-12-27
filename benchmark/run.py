"""Reproducible evaluation of interpretation, retrieval, ranking, duplicates and metadata.

    cd backend && uv run python ../benchmark/run.py            # print a report
    cd backend && uv run python ../benchmark/run.py --write    # also update benchmark/results.json
    cd backend && uv run python ../benchmark/run.py --check    # fail if results.json is out of date

Retrieval (which datasets the generated queries bring back) and ranking (the order of all datasets)
are measured separately. No network, no randomness apart from a seeded bootstrap.
"""

import argparse
import asyncio
import json
import math
import random
import sys
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from datafindr.config import Settings
from datafindr.intelligence.dedupe import duplicate_reason
from datafindr.intelligence.relevance import RANKER_VERSION, document, idf, score_relevance
from datafindr.intelligence.scoring import SCORING_VERSION, evaluate
from datafindr.intelligence.semantic import similarities
from datafindr.providers.http import ProviderHttp
from datafindr.providers.library import Library, load_library
from datafindr.queries import build_queries
from datafindr.schemas import DatasetRecord, Feature, Understanding
from datafindr.text import tokens
from datafindr.understanding import engine
from datafindr.understanding.engine import rule_based

HERE = Path(__file__).parent
TODAY = datetime(2026, 12, 1, tzinfo=UTC)  # fixed, so freshness cannot change the results
K = 10


# ---------------------------------------------------------------- metrics
def dcg(gains: list[int]) -> float:
    return math.fsum((2**gain - 1) / math.log2(rank + 2) for rank, gain in enumerate(gains))


def metrics(order: list[str], grades: dict[str, int]) -> dict[str, float]:
    gains = [grades.get(item, 0) for item in order]
    ideal = dcg(sorted(grades.values(), reverse=True)[:K])
    first = next((rank for rank, gain in enumerate(gains, 1) if gain), None)
    found = sum(gain > 0 for gain in gains[:K])
    return {
        "precision@5": sum(gain > 0 for gain in gains[:5]) / 5,
        # A project with 3 relevant datasets can reach at most 0.6, so the ceiling is reported too.
        "precision@5_ceiling": min(5, len(grades)) / 5,
        "recall@10": found / min(K, len(grades)),
        "mrr": 1 / first if first else 0.0,
        "ndcg@10": dcg(gains[:K]) / ideal if ideal else 0.0,
    }


def average(rows: list[dict[str, float]]) -> dict[str, float]:
    return {key: round(math.fsum(row[key] for row in rows) / len(rows), 4) for key in rows[0]}


def interval(values: list[float], rounds: int = 2000) -> list[float]:
    """95% bootstrap interval over projects."""
    rng = random.Random(7)  # noqa: S311
    means = sorted(math.fsum(rng.choices(values, k=len(values))) / len(values) for _ in range(rounds))
    return [round(means[int(0.025 * rounds)], 4), round(means[int(0.975 * rounds)], 4)]


# ---------------------------------------------------------------- systems compared
def keyword_overlap(title: str, records: list[DatasetRecord]) -> list[float]:
    """Baseline: number of title words that occur anywhere in the documentation."""
    words = set(tokens(title))
    return [len(words & set(document(r).bag)) for r in records]


def bm25(title: str, records: list[DatasetRecord]) -> list[float]:
    """Baseline: standard BM25 with the raw title as the query (k1=1.2, b=0.75)."""
    docs = [tokens(f"{r.name.replace('_', ' ')} {r.description or ''} {' '.join(r.tags)}") for r in records]
    mean = sum(map(len, docs)) / len(docs)
    words = set(tokens(title))
    out = []
    for doc in docs:
        counts = Counter(doc)
        out.append(
            sum(
                idf(w) * counts[w] * 2.2 / (counts[w] + 1.2 * (0.25 + 0.75 * len(doc) / mean))
                for w in words
                if counts[w]
            )
        )
    return out


def ranked(scores: list[float], records: list[DatasetRecord]) -> list[str]:
    order = sorted(range(len(records)), key=lambda i: (-scores[i], records[i].external_id))
    return [records[i].external_id for i in order if scores[i] > 0]


def without_lexicon(title: str) -> Understanding:
    """Ablation: the same ranker when no topic matches, as for a subject the lexicon lacks."""
    with mock.patch.object(engine, "_match_topics", return_value=[]):
        return rule_based(title)


# ---------------------------------------------------------------- evaluation
async def retrieval(title: str, limit: int, corpus: str) -> list[str]:
    """What the generated queries bring back, before any ranking."""
    provider = Library(Settings(_env_file=None), ProviderHttp("library", None))  # type: ignore[arg-type]
    result = await provider.search(build_queries(rule_based(title)), limit)
    found = [record.external_id for record in result.records]
    return [item for item in found if corpus == "full" or item.startswith(CORE)]


def duplicate_record(value: str | dict) -> DatasetRecord:
    if isinstance(value, str):
        return next(r for r in load_library() if r.external_id == value)
    value = dict(value)
    features = [Feature(name=name) for name in value.pop("features", [])]
    name = value["name"]
    url = value.pop("url", f"https://example.org/{abs(hash(name)) % 9999}/{id(value)}")
    provider = value.pop("provider", "test")
    return DatasetRecord(provider=provider, external_id=url, url=url, features=features, **value)


CORE = ("tfds/", "sklearn/", "statsmodels/", "vega/")  # the corpus the first projects were judged on


def run(embedding_model: str | None = None) -> dict:
    data = tomllib.loads((HERE / "judgments.toml").read_text(encoding="utf-8"))
    everything = list(load_library())
    corpora = {"core": [r for r in everything if r.external_id.startswith(CORE)], "full": everything}
    report: dict = {
        "corpus_size": {name: len(records) for name, records in corpora.items()},
        "projects": len(data["project"]),
        "label_status": data["status"],
        "ranker": RANKER_VERSION,
        "scoring": SCORING_VERSION,
        "ranking": {},
        "retrieval": {},
        "interpretation": interpretation(),
        "per_project": [],
    }
    systems = ["keyword_overlap", "bm25", "relevance_without_lexicon", "relevance", "suitability"]
    if embedding_model:
        systems.append("relevance+semantic")
        report["embedding_model"] = embedding_model
    groups = [f"{corpus}_{split}" for corpus in corpora for split in ("dev", "test")]
    collected: dict = {group: {name: [] for name in systems} for group in groups}
    recalls: dict = {group: [] for group in groups}

    for project in data["project"]:
        title, split, corpus = project["title"], project["split"], project.get("corpus", "core")
        group, records = f"{corpus}_{split}", corpora[corpus]
        grades = {item: 2 for item in project["direct"]} | {item: 1 for item in project["related"]}
        unknown = set(grades) - {record.external_id for record in records}
        if unknown:
            sys.exit(f"{project['id']}: not in the catalogue: {', '.join(sorted(unknown))}")
        understood = rule_based(title)
        relevance = [score_relevance(understood, r) for r in records]
        plain = without_lexicon(title)
        scores = {
            "relevance_without_lexicon": [score_relevance(plain, r).score for r in records],
            "keyword_overlap": keyword_overlap(title, records),
            "bm25": bm25(title, records),
            "relevance": [r.score for r in relevance],
            "suitability": [
                evaluate(understood, r, rel, today=TODAY).rank_score
                for r, rel in zip(records, relevance, strict=True)
            ],
        }
        if embedding_model:
            semantic = similarities(understood, records, embedding_model)
            if semantic is None:
                sys.exit("The embedding model could not be loaded.")
            scores["relevance+semantic"] = [
                score_relevance(understood, r, s).score for r, s in zip(records, semantic, strict=True)
            ]
        row = {"id": project["id"], "set": group, "title": title}
        for name in systems:
            order = ranked(scores[name], records)
            result = metrics(order, grades)
            collected[group][name].append(result)
            row[name] = round(result["ndcg@10"], 3)
            if name == "suitability":
                row["top"] = [f"{item}:{grades.get(item, 0)}" for item in order[:5]]
        found = asyncio.run(retrieval(title, 25, corpus))
        recall = len(set(found) & set(grades)) / len(grades)
        recalls[group].append(recall)
        row["retrieval_recall"] = round(recall, 3)
        row["retrieved"] = len(found)
        report["per_project"].append(row)

    for group in groups:
        report["ranking"][group] = {
            name: average(rows) | {"ndcg@10_ci95": interval([r["ndcg@10"] for r in rows])}
            for name, rows in collected[group].items()
        }
        report["retrieval"][group] = {
            "recall_of_candidates": round(math.fsum(recalls[group]) / len(recalls[group]), 4),
            "ci95": interval(recalls[group]),
        }
    report["duplicates"] = duplicates()
    report["metadata_completeness"] = completeness(everything)
    return report


def interpretation() -> dict:
    """Share of titles read correctly, for the titles used while writing the rules and for the others."""
    titles = tomllib.loads((HERE / "interpretation.toml").read_text(encoding="utf-8"))["title"]
    out: dict = {}
    for split in ("dev", "test"):
        fields: dict = {}
        for field in ("domain", "task", "modality", "place"):
            right = wrong = unknown = 0
            for item in titles:
                if item["split"] != split or not item[field]:
                    continue
                if field == "place":
                    value = understood_place(item["text"])
                    accepted = [item["place"]]
                else:
                    value, accepted = getattr(rule_based(item["text"]), field).value, item[field]
                if value in accepted:
                    right += 1
                elif value in (None, "none"):
                    unknown += 1
                else:
                    wrong += 1
            total = right + wrong + unknown
            fields[field] = {
                "correct": right,
                "wrong": wrong,
                "left_unknown": unknown,
                "accuracy": round(right / total, 4),
            }
        out[split] = fields
    return out


def understood_place(title: str) -> str:
    return rule_based(title).geography.value or "none"


def duplicates() -> dict:
    pairs = tomllib.loads((HERE / "duplicates.toml").read_text(encoding="utf-8"))["pair"]
    counts = Counter()
    errors = []
    for pair in pairs:
        reason = duplicate_reason(duplicate_record(pair["left"]), duplicate_record(pair["right"]))
        same = pair["label"] == "same"
        counts[(same, bool(reason))] += 1
        if same != bool(reason):
            errors.append(pair["why"])
    tp, fp, fn = counts[(True, True)], counts[(False, True)], counts[(True, False)]
    return {
        "pairs": len(pairs),
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "errors": errors,
    }


def completeness(records: list[DatasetRecord]) -> dict[str, float]:
    fields = {
        "description": lambda r: r.description,
        "data type": lambda r: r.modalities,
        "task": lambda r: r.tasks,
        "records": lambda r: r.rows,
        "columns": lambda r: r.features,
        "licence": lambda r: r.license.name,
        "citation": lambda r: r.citation,
    }
    return {name: round(sum(bool(get(r)) for r in records) / len(records), 3) for name, get in fields.items()}


def show(report: dict) -> None:
    print(f"{report['projects']} projects, labels {report['label_status']}\n")
    for group, rows in report["ranking"].items():
        corpus, split = group.split("_")
        size = report["corpus_size"][corpus]
        print(
            f"RANKING {split}, {size} datasets".ljust(29) + "P@5   (max)  R@10  MRR   nDCG@10  95% interval"
        )
        for name, row in rows.items():
            low, high = row["ndcg@10_ci95"]
            print(
                f"  {name:26} {row['precision@5']:.3f} {row['precision@5_ceiling']:.3f}  "
                f"{row['recall@10']:.3f} {row['mrr']:.3f}  {row['ndcg@10']:.3f}    {low:.3f} to {high:.3f}"
            )
        got = report["retrieval"][group]
        print(f"  retrieval: {got['recall_of_candidates']:.3f} of relevant datasets reached the ranker\n")
    for split, fields in report["interpretation"].items():
        print(f"INTERPRETATION {split}")
        for field, row in fields.items():
            print(
                f"  {field:9} {row['accuracy']:.1%} correct, {row['wrong']} wrong, "
                f"{row['left_unknown']} unknown"
            )
    d = report["duplicates"]
    print(
        f"\nDUPLICATES  precision {d['precision']}, recall {d['recall']} on {d['pairs']} pairs"
        f" {d['errors'] or ''}"
    )
    print("METADATA    " + ", ".join(f"{k} {v:.0%}" for k, v in report["metadata_completeness"].items()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--details", action="store_true")
    parser.add_argument(
        "--embedding-model", help="also test a Model2Vec model, e.g. minishlab/potion-base-8M"
    )
    args = parser.parse_args()
    report = run(args.embedding_model)
    show(report)
    if args.details:
        for row in report["per_project"]:
            print(row)
    target = HERE / "results.json"
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.write:
        target.write_text(text, encoding="utf-8")
    if args.check and target.read_text(encoding="utf-8") != text:
        sys.exit("benchmark/results.json is out of date. Run with --write and review the change.")


if __name__ == "__main__":
    main()
