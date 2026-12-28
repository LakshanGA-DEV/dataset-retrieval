from datafindr.intelligence.combine import analyse_pair, combined_license
from datafindr.intelligence.dedupe import duplicate_reason, group_duplicates
from datafindr.schemas import DatasetRecord, Feature, License


def rec(name="A", **kw):
    kw.setdefault("url", f"https://example.org/data/{name}-{len(kw)}")
    features = [Feature(name=n, type=t) for n, t in kw.pop("columns", [])]
    return DatasetRecord(
        provider=kw.pop("provider", "x"), external_id=name, name=name, features=features, **kw
    )


def test_groups_keep_every_source_and_prefer_the_documented_copy():
    thin = rec("Heart Disease", provider="kaggle", doi="10.1/x")
    rich = rec("Heart disease (UCI)", provider="uci", doi="10.1/X", rows=303, description="Clinical data")
    other = rec("Air quality")
    groups = group_duplicates([thin, rich, other])
    assert len(groups) == 2
    merged = next(g for g in groups if g.members)
    assert merged.primary == 1 and merged.members == [(0, "same DOI")]


def test_identical_files_are_duplicates():
    a, b = rec("One thing"), rec("Another thing", rows=5)
    assert len(group_duplicates([a, b], ["abc", "abc"])) == 1
    assert len(group_duplicates([a, b], ["abc", "def"])) == 2


def test_matching_names_do_not_prove_compatibility():
    a = rec("A", columns=[("year", "integer"), ("value", "float")])
    b = rec("B", columns=[("year", "integer"), ("value", "string"), ("x", "float"), ("y", "float")])
    result = analyse_pair(a, b, None, None)
    assert result["verdict"] == "unlikely" and result["type_conflicts"] == ["value"]


def test_shared_key_is_only_a_possibility():
    a = rec("A", columns=[("country_code", "string"), ("gdp", "float")])
    b = rec("B", columns=[("Country Code", "string"), ("yield", "float")])
    result = analyse_pair(a, b, None, None)
    assert result["verdict"] == "join_possible" and "Check" in result["notes"][0]


def test_missing_columns_are_reported():
    assert analyse_pair(rec("A"), rec("B"), None, None)["verdict"] == "unknown"


def test_licence_combinations():
    def pair(one, two):
        return combined_license(
            rec("A", license=License(name=one, category=one)),
            rec("B", license=License(name=two, category=two)),
        )

    assert pair("open", "attribution") == ("Credit both sources", None)
    assert pair("share_alike", "non_commercial")[1]
    assert pair("open", "unknown")[1] and pair("open", "restricted")[1]


def test_one_table_under_two_names_in_two_libraries():
    words = "median income, housing age, rooms, bedrooms, population, households, latitude, longitude"
    left = rec("California Housing", provider="openml", rows=20640, feature_count=8, description=words)
    right = rec(
        "Houses by block group", provider="zenodo", rows=20640, feature_count=8, description=words[:70]
    )
    assert duplicate_reason(left, right) == "same size, columns and subject"
    for change in (
        {"rows": 20600},
        {"feature_count": 9},
        {"description": "Votes for candidates in counties of Ohio."},
    ):
        other = right.model_copy(update=change)
        assert duplicate_reason(left.model_copy(update={"rows": other.rows}), other) is None
