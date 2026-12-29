"""The stored pictures of the evaluations show the tables beside their words."""

import json
import os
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


def test_the_last_strip_shows_new_episodes_of_the_same_layouts():
    """Only those tell whether the repair helped."""
    ops, tables = import_module("draw_ops"), DEMO / "day16"
    words = json.loads((tables / "figure.json").read_text(encoding="utf-8"))
    faulty, again = (ops.read(tables / n) for n in (words["days"][1], words["again"]))
    twice = ops.repeated([faulty[0], *faulty[:2]], again[:2])
    assert twice == [again[0], None, again[1]]  # one run does not count for two days

    changes = {"error": "smudge 1"}, {"episode_id": "one"}, {"episode_id": ""}
    for rows in (faulty, *([row | change for row in again] for change in changes)):
        with pytest.raises(ValueError, match="new episodes without an error"):
            ops.repeated(faulty, rows)
    for change in ({}, {"seed": "999"}):
        rows = [*again, again[0] | {"episode_id": "new"} | change]
        with pytest.raises(ValueError, match="twice or one of its own"):
            ops.repeated(faulty, rows)


def test_the_map_is_not_drawn_for_another_grid(tmp_path):
    """Nine rows of tiles would lie on the results below them."""
    figure = DEMO / "day16/figure.json"
    words = json.loads(figure.read_text(encoding="utf-8"))
    for name in (*words["days"], words["pictures"], words["again"]):
        shutil.copy(DEMO / "day16" / name, tmp_path)
    table = tmp_path / words["pictures"]
    lines = table.read_text(encoding="utf-8").splitlines()
    more = [lines[0] + ",A7", *(line + ",1.000" for line in lines[1:])]
    table.write_text("\n".join(more) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="8 by 6 tiles"):
        import_module("draw_ops").draw(figure, tmp_path)


@pytest.mark.parametrize("link", [os.link, os.symlink])
@pytest.mark.parametrize(
    ("script", "day"), [("draw_eval", "day12"), ("draw_ops", "day16")]
)
def test_a_drawing_leaves_the_file_behind_a_link(
    tmp_path, monkeypatch, script, day, link
):
    table, picture = tmp_path / "cleaned.csv", tmp_path / "picture.svg"
    table.write_text("the only copy", encoding="utf-8")
    try:
        link(table, picture)
    except OSError:
        pytest.skip("Links need more rights here")
    figure = str(DEMO / day / "figure.json")
    monkeypatch.setattr(sys, "argv", [script, figure, str(picture)])
    import_module(script).main()
    assert picture.read_text(encoding="utf-8").startswith("<svg")
    assert table.read_text(encoding="utf-8") == "the only copy"


def test_a_full_disk_leaves_the_older_drawing(tmp_path, monkeypatch):
    picture = tmp_path / "picture.svg"
    picture.write_text("<svg>older</svg>", encoding="utf-8")

    class Full:
        def __str__(self):
            raise OSError("No space left on device")

    with pytest.raises((OSError, TypeError)):
        import_module("draw_eval").save(picture, Full())
    assert [path.name for path in tmp_path.iterdir()] == ["picture.svg"]
    assert picture.read_text(encoding="utf-8") == "<svg>older</svg>"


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
