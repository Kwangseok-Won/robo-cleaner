"""The stored pictures of the evaluations show the tables beside their words."""

import json
import shutil
import sys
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
    head, first, *others = table.read_text(encoding="utf-8").splitlines(keepends=True)
    table.write_text(head + "".join(others), encoding="utf-8")
    whole, own = (draw(figure, where).splitlines() for where in (None, tmp_path))
    cell, score = (line for line in whole if line not in own)
    assert first.split(",")[0] in cell  # it leaves a gap, and no other cell moves
    assert ">9/9<" in score and ">8/8<" in "".join(own)

    days = tmp_path / words["days"][0]
    whole = days.read_text(encoding="utf-8")
    days.write_text("".join(whole.splitlines(keepends=True)[:-1]), encoding="utf-8")
    pictures = tmp_path / words["pictures"]
    lines = pictures.read_text(encoding="utf-8").splitlines(keepends=True)
    pictures.write_text("".join(lines[:12] + lines[13:]), encoding="utf-8")
    with pytest.raises(ValueError, match="fewer than 3 episodes"):
        draw(figure, tmp_path)  # day 5 would begin on day 4
    days.write_text(whole, encoding="utf-8")
    pictures.write_text("".join(lines), encoding="utf-8")

    for wrong in (others[0], first.replace("312", "999", 1)):
        table.write_text(head + "".join([*others, wrong]), encoding="utf-8")
        with pytest.raises(ValueError, match="twice or one of its own"):
            draw(figure, tmp_path)


@pytest.mark.parametrize("script", ["draw_eval", "draw_ops"])
def test_a_drawing_replaces_no_table(tmp_path, monkeypatch, capsys, script):
    table = tmp_path / "pictures.csv"
    table.write_text("the only copy", encoding="utf-8")
    figure = DEMO / "day16/figure.json"
    monkeypatch.setattr(sys, "argv", [script, str(figure), str(table)])
    with pytest.raises(SystemExit) as stop:
        import_module(script).main()
    assert stop.value.code == 2 and "does not end in .svg" in capsys.readouterr().err
    assert table.read_text(encoding="utf-8") == "the only copy"
