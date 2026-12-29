"""The stored pictures of the evaluations show the tables beside their words."""

import json
import shutil
from importlib import import_module

import pytest

from robo_cleaner.config import ROOT

DEMO, IMAGES = ROOT / "docs/demo", ROOT / "docs/img"


@pytest.fixture(autouse=True)
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))


@pytest.mark.parametrize(
    ("script", "day", "picture"),
    [
        ("draw_eval", "day12", "eval_day12"),
        ("draw_eval", "day13", "eval_day13"),
        ("draw_eval", "day14", "eval_day14"),
        ("draw_ops", "day16", "ops_day16"),
    ],
)
def test_a_stored_picture_shows_its_tables(script, day, picture):
    drawn = import_module(script).draw(DEMO / day / "figure.json")
    stored = (IMAGES / f"{picture}.svg").read_text(encoding="utf-8")
    assert drawn == stored


def test_own_tables_give_another_picture(tmp_path):
    """Who runs the seven days again wants to see the own results."""
    figure = DEMO / "day16/figure.json"
    words = json.loads(figure.read_text(encoding="utf-8"))
    for name in (*words["days"], words["pictures"], words["again"]):
        shutil.copy(DEMO / "day16" / name, tmp_path)
    draw = import_module("draw_ops").draw
    assert draw(figure, tmp_path) == draw(figure)
    table = tmp_path / words["again"]
    lines = table.read_text(encoding="utf-8").splitlines()
    table.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    assert f">{len(lines) - 2}/{len(lines) - 2}<" in draw(figure, tmp_path)
