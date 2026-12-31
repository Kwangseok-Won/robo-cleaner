"""The photographs behind the tables of docs/one_mark.md on heights, light and things.

Written by the coding agent and not by QA. QA has to review this file.
"""

import pytest

from robo_cleaner.config import ROOT

TABLES = ROOT / "docs/demo/one_mark"
WORDS = (ROOT / "docs/one_mark.md").read_text(encoding="utf-8")


@pytest.fixture
def tried(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import try_desk

    return try_desk


def case(tried, kind, name):
    """One row for the layout of seed 1000, two of whose bins hold no box."""
    changes = dict(tried.cases(kind))
    return tried.look((name, changes[name], 1000))


def test_a_phone_at_the_middle_of_the_range_sees_everything(tried):
    row = case(tried, "height", "60 cm")
    assert (row["found"], row["as_empty"], row["wrong"]) == (3, 2, 0)
    assert float(row["bins_mm"]) < 2 and float(row["box_mm"]) < 2


def test_what_does_not_fit_into_the_photograph_is_a_stop(tried):
    row = case(tried, "height", "45 cm")
    assert row["found"] == 0
    assert "mark" in row["reason"] or "450 mm" in row["reason"]


def test_a_box_left_in_a_bin_keeps_it_from_being_empty(tried):
    row = case(tried, "thing", "box, gray 0.9")
    assert (row["found"], row["as_empty"], row["wrong"]) == (3, 0, 0)


def test_in_the_sun_no_full_bin_is_called_empty(tried):
    row = case(tried, "light", "sun from 90 deg, 25 deg high, 1 of the lamp")
    assert row["wrong"] == 0
    assert row["as_empty"] < 2  # its shadows are too sharp to be sure


def test_the_usual_lamp_is_back_after_another_one(tried):
    before = tried.plain_desk.LAMP["side_m"]
    with pytest.raises(TypeError):
        tried.photograph(1000, lamp=0.1, unknown=1)
    assert tried.plain_desk.LAMP["side_m"] == before


def test_a_stop_counts_as_nothing_found(tried):
    rows = [
        {"case": "a", "seed": 1, "bins": 3, "without_box": 2, "found": 3}
        | {"elsewhere": 0, "as_empty": 2, "wrong": 0, "bins_mm": "1.25"},
        {"case": "a", "seed": 2, "bins": 3, "without_box": 1, "found": 0}
        | {
            "elsewhere": 0,
            "as_empty": 0,
            "wrong": 0,
            "reason": "No printed mark",
        },
    ]
    first, second = tried.summary(rows)
    assert "looked 1/2" in first and "found 3/6" in first
    assert "called empty 2/3" in first and "farthest 1.2 mm" in first
    assert second.split() == ["1", "x", "No", "printed", "mark"]
