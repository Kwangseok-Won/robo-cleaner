"""The stored pictures of the evaluations show the tables beside their words."""

import csv
import io
import json
import os
import re
import shutil
import sys
from importlib import import_module
from pathlib import Path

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
        ("draw_marks", "marks", "fewer_marks"),
    ],
)
def test_a_stored_picture_shows_its_tables(script, day, picture):
    drawn = import_module(script).draw(DEMO / day / "figure.json")
    stored = (IMAGES / f"{picture}.svg").read_text(encoding="utf-8")
    assert drawn == stored


def test_an_unread_mark_and_a_lost_box_are_counted_apart(tmp_path):
    """A picture in which only the box is missing says nothing against its marks."""
    marks, name = import_module("draw_marks"), "pictures.csv"
    words = json.loads((DEMO / "marks/figure.json").read_text(encoding="utf-8"))
    rows = marks.read(DEMO / "marks" / name)
    own = [r for r in rows if (r["marks"], r["camera"]) == ("sheet_only", "near")]
    for row, unread in zip(own, ("", "1 2", ""), strict=False):
        row |= {"box_mm": "", "bins_mm": "", "unread": unread}
    with (tmp_path / name).open("w", encoding="utf-8", newline="") as stream:
        table = csv.DictWriter(stream, rows[0])
        table.writeheader()
        table.writerows(rows)

    def told(folder):
        parts, _ = marks.draw_cameras(words["cameras"], folder, 500, 0)
        return re.findall(r">(\d+)/30장 (못 읽음|읽고도 멈춤)<", "".join(parts))

    before, after = told(DEMO / "marks"), told(tmp_path)
    for line in (("1", "못 읽음"), ("2", "읽고도 멈춤")):
        assert after.count(line) == before.count(line) + 1


def test_a_picture_that_stops_the_robot_has_no_error_to_show():
    """Its places are in the table all the same, but the robot goes to none of them."""
    marks = import_module("draw_marks")
    words = json.loads((DEMO / "marks/figure.json").read_text(encoding="utf-8"))
    row = {"box_mm": "1.5", "bins_mm": "2 0.5", "found": "2", "empty_bins": "2"}
    row |= {"reason": "", "unread": ""}
    far = row | {"box_mm": "40", "reason": "Reference in a wrong place"}
    torn = far | {"reason": "Reference not read: [1]", "unread": "1"}
    rows = [row, far, torn, row | {"box_mm": "", "bins_mm": ""}]
    assert marks.worst_of(rows) == [2]
    told = marks.lost(rows, words["cameras"])
    assert told == ["1/4장 못 읽음", "2/4장 읽고도 멈춤"]


def test_the_cameras_tell_of_bins_that_nobody_saw_and_of_large_errors():
    marks, name = import_module("draw_marks"), "pictures.csv"
    words = json.loads((DEMO / "marks/figure.json").read_text(encoding="utf-8"))
    figure = words["cameras"]
    rows = [
        row
        for row in marks.read(DEMO / "marks" / name)
        if (row["marks"], row["camera"]) == ("sheet_only", "wide70")
    ]
    found, empty = (sum(int(r[k]) for r in rows) for k in ("found", "empty_bins"))
    assert marks.lost(rows, figure) == [f"빈 곳 {found}/{empty}"] and found < empty
    assert not marks.lost([row | {"found": row["empty_bins"]} for row in rows], figure)
    parts, _ = marks.draw_cameras(figure, DEMO / "marks", 500, 0)
    arrows = [part for part in parts if "l6 4l-6 4z" in part]
    beyond = figure["ticks_mm"][-1]
    assert [f"/ {max(marks.worst_of(rows)):.2f} mm" in arrow for arrow in arrows] == [1]
    assert max(marks.worst_of(rows)) > beyond
    with pytest.raises(ValueError, match="wide70"):  # half of all is beyond the scale
        marks.draw_cameras(figure | {"ticks_mm": [0, 0.7]}, DEMO / "marks", 500, 0)


def test_the_cameras_are_compared_on_every_layout_once(tmp_path):
    """As many pictures as layouts are not enough, if one of them counts twice."""
    marks, name = import_module("draw_marks"), "pictures.csv"
    words = json.loads((DEMO / "marks/figure.json").read_text(encoding="utf-8"))
    rows = marks.read(DEMO / "marks" / name)
    own = [r for r in rows if (r["marks"], r["camera"]) == ("sheet_only", "near")]
    (last,) = (r for r in own if (r["seed"], r["table"]) == ("489", own[0]["table"]))
    last["seed"] = "460"
    with (tmp_path / name).open("w", encoding="utf-8", newline="") as stream:
        table = csv.DictWriter(stream, rows[0])
        table.writeheader()
        table.writerows(rows)
    with pytest.raises(ValueError, match=r"near.*of the seeds \[460, 460, 461"):
        marks.draw_cameras(words["cameras"], tmp_path, 500, 0)


def test_the_cameras_are_compared_on_the_level_that_the_words_name(tmp_path):
    """The table holds other levels too, and one of them alone is no substitute."""
    marks, name = import_module("draw_marks"), "pictures.csv"
    words = json.loads((DEMO / "marks/figure.json").read_text(encoding="utf-8"))
    rows = marks.read(DEMO / "marks" / name)
    five = [row for row in rows if row["level"] == "5"]
    other = [row | {"level": "1", "box_mm": "1.2"} for row in five]

    def drawn(table):
        with (tmp_path / name).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, table[0])
            writer.writeheader()
            writer.writerows(table)
        return "".join(marks.draw_cameras(words["cameras"], tmp_path, 500, 0)[0])

    both, alone = drawn([*rows, *other]), drawn(other)
    assert both == drawn(five) and both.count("<g>") > 9
    assert alone.count("<g>") == 0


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


@pytest.mark.parametrize("fault", ["a seventh row", "a lost value", "too many days"])
def test_tables_that_do_not_fit_the_picture_are_refused(tmp_path, fault):
    """Tiles would lie on each other, disappear, or have less than no width."""
    figure = DEMO / "day16/figure.json"
    words = json.loads(figure.read_text(encoding="utf-8"))
    for name in (*words["days"], words["pictures"], words["again"]):
        shutil.copy(DEMO / "day16" / name, tmp_path)

    def change(name, new):
        table = tmp_path / name
        head, *lines = table.read_text(encoding="utf-8").splitlines()
        table.write_text("\n".join(new(head, lines)) + "\n", encoding="utf-8")

    if fault == "a seventh row":
        change(
            words["pictures"],
            lambda head, lines: [head + ",A7", *(line + ",1.000" for line in lines)],
        )
    elif fault == "a lost value":
        at = words["pictures"]
        with (tmp_path / at).open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        rows[0]["D2"] = ""
        change(at, lambda head, _: [head, *(",".join(r.values()) for r in rows)])
    else:
        for name in (words["days"][0], words["pictures"]):
            change(name, lambda head, lines: [head, *lines[:12] * 10, *lines[12:]])
    why = {"a seventh row": "8 by 6 tiles", "a lost value": "same prints"}
    with pytest.raises(ValueError, match=why.get(fault, "no room for 129 episodes")):
        import_module("draw_ops").draw(figure, tmp_path)


def copy_day16(folder):
    """The words of the figure and the names of its tables, which are in the folder."""
    figure = DEMO / "day16/figure.json"
    words = json.loads(figure.read_text(encoding="utf-8"))
    for name in (*words["days"], words["pictures"], words["again"]):
        shutil.copy(DEMO / "day16" / name, folder)
    return figure, words


@pytest.mark.parametrize("lost", ["after success", "last character"])
def test_a_table_that_was_cut_off_is_not_drawn(tmp_path, lost):
    """Its last episode would be green and still not count as a good one."""
    figure, words = copy_day16(tmp_path)
    table = tmp_path / words["again"]
    whole = table.read_text(encoding="utf-8").rstrip("\n")
    end = whole.rindex("success") + len("success") if lost == "after success" else -1
    table.write_text(whole[:end], encoding="utf-8")
    with pytest.raises(ValueError, match=r"cleaned\.csv is damaged"):
        import_module("draw_ops").draw(figure, tmp_path)
    with pytest.raises(ValueError, match=r"cleaned\.csv is damaged"):
        import_module("draw_eval").read(table)


def rewrite(table, new):
    """Change the rows of a table, a list of dicts, in the way of a function."""
    with table.open(encoding="utf-8", newline="") as stream:
        rows = new(list(csv.DictReader(stream)))
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


@pytest.mark.parametrize("table", ["day12/layout.csv", "day13/v09_new_layout.csv"])
def test_a_line_has_the_seeds_of_the_numbers_beside_it(tmp_path, table):
    """The figure of day 13 has two blocks, each with its own seeds."""
    for day in ("day12", "day13"):
        shutil.copytree(DEMO / day, tmp_path / day)
    figure = tmp_path / "day13/figure.json"
    draw = import_module("draw_eval").draw
    assert draw(figure) == draw(DEMO / "day13/figure.json")
    other = "day13/v091_new_layout.csv" if "day12" in table else "day12/layout.csv"
    shutil.copy(DEMO / other, tmp_path / table)
    with pytest.raises(ValueError, match="has other seeds"):
        draw(figure)


def test_every_line_shows_the_seeds_below_the_figure(tmp_path):
    """Seed 105 is missing, so all later cells would stand above another number."""
    shutil.copytree(DEMO / "day12", tmp_path / "day12")
    figure = tmp_path / "day12/figure.json"
    draw = import_module("draw_eval").draw
    assert draw(figure) == draw(DEMO / "day12/figure.json")
    rewrite(tmp_path / "day12/warm.csv", lambda rows: [*rows[:5], *rows[6:]])
    with pytest.raises(ValueError, match=r"warm\.csv has other seeds"):
        draw(figure)


def test_an_episode_before_the_fault_does_not_show_the_repair(tmp_path):
    """The same layout ran on day 4 as well, and its good result is used again."""
    figure, words = copy_day16(tmp_path)
    days = rewrite(
        tmp_path / words["days"][0],
        lambda rows: [*rows[:-1], rows[-1] | {"seed": "313"}],
    )
    draw = import_module("draw_ops").draw
    assert draw(figure, tmp_path)
    rewrite(tmp_path / words["again"], lambda rows: [rows[0], days[-1], *rows[2:]])
    with pytest.raises(ValueError, match="does not show new episodes"):
        draw(figure, tmp_path)


def test_a_missing_day_is_not_drawn_under_the_words_of_seven(tmp_path):
    figure, words = copy_day16(tmp_path)
    rewrite(tmp_path / words["days"][0], lambda rows: rows[:-3])
    rewrite(tmp_path / words["pictures"], lambda rows: [*rows[:9], *rows[12:]])
    with pytest.raises(ValueError, match="about 4 and 3 days"):
        import_module("draw_ops").draw(figure, tmp_path)


@pytest.mark.parametrize("value", ["nan", "inf", "-0.5"])
def test_a_number_that_is_no_share_is_not_drawn(tmp_path, value):
    figure, words = copy_day16(tmp_path)
    at = tmp_path / words["pictures"]
    rewrite(at, lambda rows: [rows[0] | {"D2": value}, *rows[1:]])
    with pytest.raises(ValueError, match="D2 of episode"):
        import_module("draw_ops").draw(figure, tmp_path)


def test_only_a_counted_episode_is_green():
    """The box settled, but the log has two results of it, so R-06 is broken."""
    module = import_module("draw_eval")
    state, hint = module.state, module.hint
    row = {"outcome": "success", "chosen": "1", "R-06": "0", "all": "0"}
    row |= {"seed": "200", "reason": "", "settled": "1"}
    assert state(row) == "fail" and state(row | {"chosen": "0"}) == "farther"
    assert hint(row) == "200  success  R-06"  # nothing else tells why it is red
    good = row | {"R-06": "1", "all": "1"}
    assert state(good) == "pass" and hint(good) == "200  success"
    failed = row | {"outcome": "failure", "reason": "Lost grip at carry"}
    assert hint(failed) == "200  failure  Lost grip at carry"


def test_an_alarm_at_another_limit_is_not_drawn(tmp_path):
    """Somebody raised alarm_share to 0.8, but the line of the figure is at 70 %."""
    figure, words = copy_day16(tmp_path)
    table = tmp_path / words["pictures"]
    with table.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))

    def draw_with(state, share):
        changed = [rows[0] | {"state": state, "pair_share": share}, *rows[1:]]
        with table.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(changed)
        return import_module("draw_ops").draw(figure, tmp_path)

    for state, share in (("BLURRED", "0.750"), ("BLURRED", "0.700"), ("", "0.699")):
        with pytest.raises(ValueError, match="another limit than 70%"):
            draw_with(state, share)
    for state, share in (("", "nan"), ("BLURRED", "-0.1"), ("", "")):
        with pytest.raises(ValueError, match="pair_share of episode"):
            draw_with(state, share)
    assert draw_with("soft", "0.700") and draw_with("BLURRED", "0.699")


@pytest.mark.parametrize(
    ("last", "alarm"),
    [
        *(
            (last, 0.7)
            for last in ("0.700", "0.720", "0.680", "1.000", "0.527", "1.300")
        ),
        *((last, 0.85) for last in ("0.900", "0.925", "0.850")),  # no room in between
        *((last, 0.99) for last in ("0.527", "0.990", "0.950", "1.050")),
    ],
)
def test_the_names_beside_the_lines_do_not_cover_each_other(tmp_path, last, alarm):
    figure, words = copy_day16(tmp_path)
    words["words"]["alarm"] = alarm
    figure = tmp_path / "figure.json"
    figure.write_text(json.dumps(words), encoding="utf-8")
    table = tmp_path / words["pictures"]
    with table.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[-1]["D2"] = last
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    drawn = import_module("draw_ops").draw(figure, tmp_path)
    places = [
        float(re.search(rf'y="([\d.]+)" font-size="12"[^>]*>{name}<', drawn)[1])
        for name in ("다른 칸", "알림 70%", "D2칸")
    ]
    rest, alarm, own = places
    lines = 130 * (1 - words["words"]["alarm"])  # both names stay at them, if possible
    assert alarm - rest == pytest.approx(max(lines, 14), abs=0.1)
    assert min(abs(own - rest), abs(own - alarm)) >= 13, places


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
    """A short text reaches the disk only when the file is closed."""
    picture = tmp_path / "picture.svg"
    picture.write_text("<svg>older</svg>", encoding="utf-8")
    real, failed = Path.open, []

    class Full(io.StringIO):
        def close(self):
            super().close()
            if not failed:
                failed.append(self)
                raise OSError("No space left on device")

    def open_full(self, *args, **options):
        real(self, *args, **options).close()
        return Full()

    monkeypatch.setattr(Path, "open", open_full)
    with pytest.raises(OSError, match="No space left"):
        import_module("draw_eval").save(picture, "<svg>newer</svg>")
    monkeypatch.undo()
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
