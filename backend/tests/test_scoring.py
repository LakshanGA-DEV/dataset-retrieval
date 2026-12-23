from datetime import UTC, datetime

import pytest

from datafindr.intelligence.explain import explain, model_candidates, preprocessing
from datafindr.intelligence.gaps import find_gaps
from datafindr.intelligence.relevance import score_relevance
from datafindr.intelligence.scoring import (
    DEFAULT_WEIGHTS,
    combine,
    evaluate,
    normalise_weights,
    quality_from_profile,
)
from datafindr.schemas import DatasetRecord, DimensionScore, Feature, License, ProviderRunOut, Refinement
from datafindr.understanding.engine import apply_refinement, rule_based

TODAY = datetime(2026, 12, 1, tzinfo=UTC)


def record(**changes) -> DatasetRecord:
    base = {
        "provider": "test",
        "external_id": "1",
        "name": "House sales",
        "url": "https://example.org/a/1",
        "description": "House prices with location, area, rooms and year built. " * 6,
        "modalities": ["tabular"],
        "tasks": ["regression"],
        "rows": 20_000,
    }
    return DatasetRecord(**(base | changes))


def score(project, item, profile=None, **kwargs):
    return evaluate(project, item, score_relevance(project, item), profile, today=TODAY, **kwargs)


def profile(**changes):
    column = {
        "name": "price",
        "type": "float",
        "missing": 0,
        "missing_share": 0,
        "unique": 90,
        "issues": [],
        "stats": {"min": 1, "max": 9, "median": 4},
        "top_values": [],
    }
    return {
        "rows": 100,
        "verified_rows": 100,
        "column_count": 1,
        "columns": [column],
        "missing_cells": 0,
        "duplicate_rows": 0,
        "level": "full",
    } | changes


HOUSE = rule_based("House Price Prediction")


def test_default_weights_match_the_specification():
    assert DEFAULT_WEIGHTS == {
        "relevance": 0.25,
        "task": 0.20,
        "schema": 0.15,
        "quality": 0.15,
        "sufficiency": 0.10,
        "documentation": 0.05,
        "freshness": 0.05,
        "access": 0.05,
    }
    assert sum(DEFAULT_WEIGHTS.values()) == pytest.approx(1)


def test_weights_are_configurable_and_normalised():
    assert sum(normalise_weights({"relevance": 3}).values()) == pytest.approx(1)
    for bad in ({"task": -1}, {"task": float("nan")}, dict.fromkeys(DEFAULT_WEIGHTS, 0)):
        with pytest.raises(ValueError):
            normalise_weights(bad)


def test_overall_is_the_documented_formula():
    dims = [
        DimensionScore(key="relevance", label="", weight=0, score=0.8, evidence_level=1),
        DimensionScore(key="task", label="", weight=0, score=0.5, evidence_level=0.5),
        DimensionScore(key="schema", label="", weight=0),
    ]
    share = {"relevance": 0.5, "task": 0.3, "schema": 0.2}
    overall, rank, evidence = combine(dims, share, relevance=0.8)
    mean = (0.5 * 0.8 + 0.3 * 0.5) / 0.8
    assert overall == pytest.approx(mean, abs=1e-4)
    assert evidence == pytest.approx(0.5 + 0.15)
    assert rank == pytest.approx(mean * 0.65 + 0.5 * 0.35, abs=1e-4)


def test_missing_evidence_is_not_a_low_score():
    known, unknown = score(HOUSE, record()), score(HOUSE, record(rows=None, tasks=[]))
    dims = {d.key: d for d in unknown.dimensions}
    assert dims["sufficiency"].score is None and dims["sufficiency"].missing
    assert dims["quality"].score is None
    assert unknown.evidence < known.evidence


def test_negative_evidence_is_a_low_score():
    wrong = {d.key: d for d in score(HOUSE, record(modalities=["audio"], tasks=["translation"])).dimensions}
    assert wrong["schema"].score < 0.2 and wrong["task"].score < 0.4


def test_quality_needs_an_inspection():
    item = record(missing_values=0, has_missing_values=False)
    assert score(HOUSE, item).quality is None
    assert score(HOUSE, item, profile()).quality == pytest.approx(1)


def test_quality_formula():
    columns = profile()["columns"][0]
    data = profile(columns=[columns, columns | {"issues": ["constant"]}], missing_cells=40, duplicate_rows=10)
    value, reasons = quality_from_profile(data)
    assert value == pytest.approx(0.45 * 0.8 + 0.25 * 0.9 + 0.15 * 1 + 0.15 * 0.5)
    assert any("duplicate" in r for r in reasons)


def test_irrelevant_but_tidy_dataset_cannot_score_high():
    tidy = record(
        name="Bird songs",
        description="Recordings of birds. " * 30,
        license=License(name="CC0", category="open"),
    )
    result = score(HOUSE, tidy, profile())
    assert result.relevance < 0.1 and result.overall < 0.3


def test_scores_are_reproducible_and_bounded():
    first, second = score(HOUSE, record()), score(HOUSE, record())
    assert first == second
    for item in first.dimensions:
        assert item.score is None or 0 <= item.score <= 1
        assert item.score is None or item.reasons, f"{item.key} needs a reason"


def test_requested_size_and_place_change_sufficiency():
    project = apply_refinement(
        rule_based("House Price Prediction"), Refinement(min_rows=1_000_000, geography="India")
    )
    small = {d.key: d for d in score(project, record(geography="United States")).dimensions}["sufficiency"]
    assert small.score < 0.2 and any("not India" in r for r in small.reasons)


def test_explanation_uses_only_evidence():
    item = record(license=License(name="CC BY-NC 4.0", category="non_commercial"))
    text = explain(HOUSE, item, score(HOUSE, item))
    assert text["summary"].startswith("Recommended because")
    assert "openly licensed" not in text["summary"]
    assert any("commercial" in t for t in text["limitations"])
    assert text["preprocessing"] == [], "no preparation advice without an inspection"
    bare = DatasetRecord(provider="t", external_id="2", name="x", url="https://example.org/a/2")
    weak = explain(HOUSE, bare, score(HOUSE, bare))
    assert weak["summary"].startswith("A weak match") and not weak["use_cases"]


def test_preprocessing_follows_the_profile():
    columns = [
        profile()["columns"][0] | {"name": "price", "missing": 10, "missing_share": 0.1},
        profile()["columns"][0] | {"name": "id", "type": "identifier"},
    ]
    steps = " ".join(s["step"] for s in preprocessing(HOUSE, profile(columns=columns, duplicate_rows=3)))
    assert "missing values" in steps and "duplicate" in steps and "identifiers" in steps


def test_model_candidates_need_a_fitting_data_type():
    assert model_candidates(HOUSE, record(), None)
    assert model_candidates(HOUSE, record(modalities=["audio"]), None) == []


def run(status):
    return ProviderRunOut(provider="x", label="X", status=status)


def test_gaps_distinguish_empty_from_failed():
    assert find_gaps(HOUSE, [], [run("failed")])["outcome"] == "not_searched"
    empty = find_gaps(HOUSE, [], [run("success"), run("failed")])
    assert empty["outcome"] == "no_results" and "does not mean" in empty["headline"]
    other = record(name="Bird songs", description="Recordings of birds.", tasks=[])
    assert find_gaps(HOUSE, [(other, score(HOUSE, other))], [run("success")])["outcome"] == "no_match"


def test_gaps_report_unmet_needs():
    project = apply_refinement(
        rule_based("House Price Prediction"), Refinement(min_rows=10**6, geography="India")
    )
    item = record(features=[Feature(name="price", role="target")])
    needs = {
        g["requirement"] for g in find_gaps(project, [(item, score(project, item))], [run("success")])["gaps"]
    }
    assert {"Dataset size", "Geographic coverage", "Clear licence"} <= needs
