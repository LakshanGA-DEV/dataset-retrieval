import pytest

from datafindr.normalize import parse_date, parse_format, parse_license, parse_modalities, parse_tasks, to_int
from datafindr.text import clean_text, readable_name, stem


@pytest.mark.parametrize(
    ("value", "category"),
    [
        ("CC0: Public Domain", "open"),
        ("cc-by-4.0", "attribution"),
        ("cc-zero", "open"),
        ("Attribution 4.0 International (CC BY 4.0)", "attribution"),
        ("cc-by-nc-sa-4.0", "non_commercial"),
        ("CC BY-SA 3.0", "share_alike"),
        ("cc-by-nd-4.0", "restricted"),
        ("mit", "open"),
        ("odbl", "share_alike"),
        ("https://creativecommons.org/publicdomain/zero/1.0/", "open"),
        ("Public", "open"),
        ({"id": "cc-by-4.0"}, "attribution"),
        (["apache-2.0"], "open"),
        ("Other (specified in description)", "unknown"),
        ("Unknown", "unknown"),
        (None, "unknown"),
        ("Bespoke terms of our lab", "unknown"),
    ],
)
def test_license_categories(value, category):
    assert parse_license(value).category == category


def test_unrecognised_license_keeps_its_wording():
    assert parse_license("Bespoke terms of our lab").name == "Bespoke terms of our lab"
    assert parse_license(None).name is None


def test_dates():
    assert parse_date("2024-07-19T00:20:24.709434+00:00").year == 2024
    assert parse_date("Thu Mar 07 2024").month == 3
    assert parse_date(1998).year == 1998
    assert parse_date("last spring") is None and parse_date("2024-99-99") is None


def test_numbers_never_become_guesses():
    assert to_int("150.0") == 150 and to_int("1,234") == 1234
    assert to_int("many") is None and to_int(None) is None and to_int(True) is None and to_int(-5) is None


def test_vocabulary():
    assert parse_tasks(["text-classification", "Regression", "???"]) == ["classification", "regression"]
    assert parse_modalities(["Multivariate", "Time-Series"]) == ["tabular", "time_series"]
    assert parse_format("text/csv") == "csv" and parse_format("weird") is None


def test_text_cleaning_strips_markup():
    assert clean_text("<p>Hello &amp; <b>world</b></p>") == "Hello & world"
    assert clean_text("**Bold** [link](http://x.y)") == "Bold link"
    assert clean_text("&lt;script&gt;alert(1)&lt;/script&gt; ok") == "alert(1) ok"
    assert clean_text("   ") is None


def test_stems_join_word_families():
    assert stem("translation") == stem("translated") == stem("translate")
    assert stem("detection") == stem("detected") == stem("detect")
    assert stem("cropped") != stem("crop")


def test_identifiers_become_readable_names():
    assert readable_name("house_prices") == "House Prices"
    assert readable_name("qm9") == "QM9" and readable_name("lfw") == "LFW"
    assert readable_name("imagenet2012 subset") == "Imagenet2012 Subset"
    assert readable_name("iPinYou data") == "iPinYou data", "existing capitals are kept"
