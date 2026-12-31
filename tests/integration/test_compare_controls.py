"""The comparison of controllers: its numbers, its picture and its document."""

import csv
import json
import os
import re
import sys
from importlib import import_module
from itertools import product

import pytest

from robo_cleaner.config import ROOT

CHECKS = ("chosen", "settled", "R-02", "R-03", "R-05", "R-06")
DEMO = ROOT / "docs/demo/robust"
GUIDE = ROOT / "docs/robust_control.md"
FOLDERS = {
    "released": "",
    "learned_released": "learned released",
    "steady": "steady",
    "learned": "learned",
}
# The photograph depends a little on the graphics driver. In the layout that is repeated
# below a very different one moved these columns by 0.03 mm at most. A network that does
# not see its own offset, or takes the last cycles from the wrong plan, moves the box by
# 0.3 to 0.5 mm.
NEAR = {"elapsed_s": 0.1, "center_error_mm": 0.2}
NEAR |= {"wall_gap_mm": 0.1, "lower_box_shift_mm": 0.05}
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def tool():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        yield import_module("compare_controls")


@pytest.fixture(scope="module")
def study(tool):
    return tool.Study(DEMO / "figure.json")


def write(path, rows):
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def small(folder, kept):
    """A study with one condition. kept: a text of 0 and 1 for every controller.

    In the last layout all bins are full, so the robot stops there and has kept all.
    """
    for (name, control), marks in zip(FOLDERS.items(), kept, strict=True):
        rows = []
        for number, mark in enumerate(marks + "1"):
            stop = number == len(marks)
            rows.append(
                {
                    "seed": 500 + number,
                    "condition": "layout",
                    "error": "push 10",
                    **({"control": control} if control else {}),
                    "code": "abc1234",
                    "full_bins": "6 7 8" if stop else "",
                    "asked": "" if stop else "7",
                    "outcome": "stop" if stop else "success" if mark == "1" else "fail",
                    "reason": "" if mark == "1" else "Off centre 5.48 mm",
                    "stage": "" if mark == "1" else "settle",
                    "elapsed_s": "0.0" if stop else "8.3",
                    **dict.fromkeys(CHECKS, "1"),
                    "all": mark,
                }
            )
        write(folder / name / "push.csv", rows)
    words = json.loads((DEMO / "figure.json").read_text(encoding="utf-8"))
    words["conditions"] = [{"name": "one", "table": "push"}]
    figure = folder / "figure.json"
    figure.write_text(json.dumps(words), encoding="utf-8")
    return figure


def change(path, new):
    """Change the rows of a table, a list of dicts, in the way of a function."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    write(path, new(rows))


@pytest.mark.parametrize(
    ("kept", "total", "low", "high"),
    [
        (81, 263, 0.2553, 0.3662),
        (15, 148, 0.0624, 0.1605),
        (0, 20, 0.0, 0.1611),
        (1, 29, 0.0061, 0.1718),
    ],
)
def test_the_interval_is_the_one_of_wilson(tool, kept, total, low, high):
    """Four examples of a well-known paper: Newcombe 1998, doi 10.1002/(SICI)1097-0258
    (19980430)17:8<857::AID-SIM777>3.0.CO;2-E, table I, method 3."""
    assert tool.interval(kept, total) == pytest.approx((low, high), abs=5e-5)
    mirrored = tool.interval(total - kept, total)
    assert mirrored == pytest.approx((1 - high, 1 - low), abs=5e-5)


@pytest.mark.parametrize("gained", range(8))
@pytest.mark.parametrize("lost", range(4))
def test_the_chance_counts_every_way_in_which_the_layouts_could_differ(
    tool, gained, lost
):
    """Equally good: whoever keeps one of these layouts is like the toss of a coin."""
    ways = list(product((-1, 1), repeat=gained + lost))
    as_far = [way for way in ways if abs(sum(way)) >= abs(gained - lost)]
    assert tool.chance(gained, lost) == pytest.approx(len(as_far) / len(ways))


def test_only_layouts_with_an_empty_bin_count_and_pairs_are_of_one_layout(
    tool, tmp_path
):
    figure = small(tmp_path, ["0000000000", "0000011111", "1111100000", "1111111000"])
    study = tool.Study(figure)
    assert len(study.seeds) == 11 and len(study.counted) == 10
    assert [len(study.kept("push", name)) for name in FOLDERS] == [0, 5, 5, 7]
    assert study.pair("push", "steady", "learned") == (2, 0, 0.5)
    assert study.pair("push", "learned", "steady") == (0, 2, 0.5)
    assert study.pair("push", "steady", "learned_released") == (5, 5, 1)
    assert study.pair("push", "released", "learned_released") == (5, 0, 0.0625)
    lines = "\n".join(tool.report(study))
    assert "10 episodes count, 1 more have no empty bin" in lines
    assert "steady -> learned: +2 -0, p = 0.5" in lines
    assert "10 x Off centre in settle" in lines  # whatever distances they had
    assert "NO STOP" not in lines


def test_a_box_in_another_bin_than_asked_is_not_kept(tool, tmp_path):
    """It has settled, so the outcome alone would count it."""
    figure = small(tmp_path, ["11", "11", "11", "11"])
    change(
        tmp_path / "learned/push.csv",
        lambda rows: [rows[0] | {"chosen": "0", "all": "0"}, *rows[1:]],
    )
    study = tool.Study(figure)
    assert study.kept("push", "learned") == {"501"}
    assert study.faults("push", "learned") == [(("the end", "chosen"), 1)]


def test_it_tells_how_soon_after_the_push_an_episode_was_lost(tool, tmp_path):
    figure = small(tmp_path, ["0000", "0000", "0000", "0000"])
    moments = [
        tool.bin_errors.prepare(seed, "push", 10).push(tool.moves()).moment
        for seed in range(500, 504)
    ]
    assert len(set(moments)) == 4 and all(2.5 < at < 7.0 for at in moments)
    # The push begins with the step next to that moment, and episodes end after a step
    moments = [round(round(at / 0.005) * 0.005, 9) for at in moments]
    ends = [moments[0] + 0.03, moments[1] + 0.19, moments[2] + 0.21, moments[3] - 0.01]
    change(
        tmp_path / "steady/push.csv",
        lambda rows: [
            *(r | {"elapsed_s": end} for r, end in zip(rows[:4], ends, strict=True)),
            rows[4],
        ],
    )
    study = tool.Study(figure)
    found = study.after_push("push", "steady")
    assert found == pytest.approx([0.03, 0.19, 0.21, -0.01])
    lines = [line for line in tool.report(study) if "after the push" in line]
    assert lines[2].strip() == "2 of 4 lost within 0.2 s after the push"
    # An error ends an episode at a time that nobody knows, see eval30.evaluate().
    change(
        tmp_path / "steady/push.csv",
        lambda rows: [
            rows[0] | {"outcome": "error", "elapsed_s": "", "stage": "carry"},
            *rows[1:],
        ],
    )
    study = tool.Study(figure)
    found = study.after_push("push", "steady")
    assert found[0] is None and found[1:] == pytest.approx([0.19, 0.21, -0.01])
    lines = [line for line in tool.report(study) if "after the push" in line]
    assert lines[2].strip() == (
        "1 of 3 lost within 0.2 s after the push, 1 more at an unknown time"
    )
    for folder in FOLDERS:
        change(
            tmp_path / folder / "push.csv",
            lambda rows: [row | {"error": "zero 0.5"} for row in rows],
        )
    assert tool.Study(figure).after_push("push", "steady") == []


@pytest.mark.parametrize(
    ("drawn", "end", "after"),
    [(3.999, "4.2", 0.2), (4.0024, "4.2", 0.2), (4.0026, "4.21", 0.205)],
)
def test_a_push_begins_with_a_step(tool, tmp_path, monkeypatch, drawn, end, after):
    """Not at the moment that was drawn. That lies up to half a step beside it."""
    figure = small(tmp_path, ["1111", "1111", "0111", "1111"])
    change(
        tmp_path / "steady/push.csv",
        lambda rows: [rows[0] | {"elapsed_s": end}, *rows[1:]],
    )
    push = tool.bin_errors.Push(None, drawn)
    faults = tool.bin_errors.prepare(500)._replace(push=lambda moves: push)
    monkeypatch.setattr(tool.bin_errors, "prepare", lambda seed, *error: faults)
    assert tool.Study(figure).after_push("push", "steady") == [after]


def test_a_robot_that_moves_without_an_empty_bin_is_not_forgotten(tool, tmp_path):
    figure = small(tmp_path, ["11", "11", "11", "11"])
    change(
        tmp_path / "learned/push.csv",
        lambda rows: [*rows[:-1], rows[-1] | {"outcome": "failure", "all": "0"}],
    )
    lines = list(tool.report(tool.Study(figure)))
    assert [line for line in lines if "seed 502" in line] == [
        "NO STOP in seed 502 of learned/push.csv"
    ]


@pytest.mark.parametrize(
    ("outcome", "reason", "what"),
    [
        ("stop", "Unexpected markers", "STOP FOR ANOTHER REASON (Unexpected markers)"),
        ("error", "disk full", "ERROR (disk full)"),
        ("success", "", "NO STOP"),
    ],
)
def test_a_wrong_end_without_an_empty_bin_is_called_by_its_name(
    tool, tmp_path, outcome, reason, what
):
    """Only a robot that went on has moved. A stop for another reason is still one."""
    figure = small(tmp_path, ["11", "11", "11", "11"])
    wrong = {"outcome": outcome, "reason": reason, "all": "0"}
    change(tmp_path / "learned/push.csv", lambda rows: [*rows[:-1], rows[-1] | wrong])
    lines = list(tool.report(tool.Study(figure)))
    assert [line for line in lines if "seed 502" in line] == [
        f"{what} in seed 502 of learned/push.csv"
    ]


def test_without_a_layout_that_counts_there_is_nothing_to_compare(tool, tmp_path):
    figure = small(tmp_path, ["", "", "", ""])
    with pytest.raises(ValueError, match="None of these layouts has an empty bin"):
        tool.Study(figure)


@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"seed": "900"}, "other layouts"),
        ({"asked": "8"}, "other layouts"),
        ({"control": "steady lag"}, "another controller"),
        ({"error": "push 20"}, "other errors"),
        ({"code": "1234abc"}, "different code"),
        ({"condition": "camera"}, "different --condition"),
        ({"all": ""}, "is damaged"),
    ],
)
def test_tables_that_do_not_belong_together_are_refused(tool, tmp_path, changes, why):
    figure = small(tmp_path, ["01", "01", "01", "01"])
    tool.Study(figure)
    table = tmp_path / "steady/push.csv"
    change(table, lambda rows: [rows[0] | changes, *rows[1:]])
    with pytest.raises(ValueError, match=why):
        tool.Study(figure)


def test_the_order_of_errors_and_parts_makes_no_other_table(tool, tmp_path):
    """The words stand in a table as somebody typed them."""
    figure = small(tmp_path, ["01", "01", "01", "01"])
    words = json.loads(figure.read_text(encoding="utf-8"))
    words["controls"][2]["control"] = "steady sag lag"
    words["conditions"].append({"name": "two", "table": "other"})
    figure.write_text(json.dumps(words), encoding="utf-8")

    def write_all(table, *errors):
        """The same rows, with one error in two folders and another one in the rest."""
        for number, folder in enumerate(FOLDERS):
            new = {"error": errors[number // 2]}
            if folder == "steady":
                new["control"] = "steady lag sag"
            path = tmp_path / folder / "push.csv"
            with path.open(encoding="utf-8", newline="") as stream:
                rows = [row | new for row in csv.DictReader(stream)]
            write(path.with_name(f"{table}.csv"), rows)

    write_all("push", "push 10 zero 0.5", "zero 0.50 push 10")
    write_all("other", "push 10", "push 10")
    study = tool.Study(figure)
    assert len(study.kept("push", "steady")) == 1
    # These two would count the same episodes as two conditions.
    write_all("other", "zero 0.5 push 10", "zero 0.5 push 10")
    with pytest.raises(ValueError, match="other errors than one alone"):
        tool.Study(figure)


@pytest.mark.parametrize("code", ["5748bae+", "unknown"])
def test_code_that_no_commit_has_is_told(tool, tmp_path, code):
    """Two such tables may come from different code although they name the same one."""
    figure = small(tmp_path, ["01", "01", "01", "01"])
    assert "no commit" not in "\n".join(tool.report(tool.Study(figure)))
    for folder in FOLDERS:
        change(
            tmp_path / folder / "push.csv",
            lambda rows: [row | {"code": code} for row in rows],
        )
    assert f"Code {code} is no commit" in "\n".join(tool.report(tool.Study(figure)))


def test_pushes_of_another_length_are_not_counted_from_these_settings(
    tool, tmp_path, monkeypatch
):
    figure = small(tmp_path, ["01", "01", "01", "01"])
    tool.Study(figure)
    monkeypatch.setitem(tool.bin_errors.SETUP, "push_s", 0.5)
    with pytest.raises(ValueError, match=r"push_s was 0\.1 for these tables"):
        tool.Study(figure)


def test_a_layout_that_counts_twice_is_refused(tool, tmp_path):
    figure = small(tmp_path, ["01", "01", "01", "01"])
    change(tmp_path / "steady/push.csv", lambda rows: [*rows, rows[0]])
    with pytest.raises(ValueError, match="other layouts"):
        tool.Study(figure)


def test_the_dots_stand_where_the_axis_says(tool, tmp_path):
    figure = small(tmp_path, ["0000000000", "0000011111", "1111111111", "1111111000"])
    drawn = tool.draw(figure)
    ends = [float(re.search(rf'x="([\d.]+)"[^>]*>{p}%<', drawn)[1]) for p in (0, 100)]
    dots = [float(x) for x in re.findall(r'<circle cx="([\d.]+)"', drawn)]
    shares = [(x - ends[0]) / (ends[1] - ends[0]) for x in dots]
    assert shares == pytest.approx([0, 0.5, 1, 0.7], abs=0.001)
    lines = re.findall(r"</title>\n<path d=\"M([\d.]+) [\d.]+L([\d.]+) ", drawn)
    for kept, line in zip((0, 5, 10, 7), lines, strict=True):
        found = [(float(x) - ends[0]) / (ends[1] - ends[0]) for x in line]
        assert found == pytest.approx(tool.interval(kept, 10), abs=0.001)


def test_the_colour_belongs_to_the_controller_and_not_to_its_place(tool, tmp_path):
    figure = small(tmp_path, ["01", "01", "01", "01"])
    words = json.loads(figure.read_text(encoding="utf-8"))
    dot = re.compile(r'<circle [^>]*fill="(#\w+)" stroke="(#\w+)"')
    v10, steady, white = tool.V10, tool.STEADY, "#ffffff"
    looks = [(white, v10), (v10, white), (white, steady), (steady, white)]
    assert v10 != steady and dot.findall(tool.draw(figure)) == looks
    for order in ((0, 2, 1, 3), (3, 0), (1,)):  # and it need not be four of them
        some = words | {"controls": [words["controls"][k] for k in order], "pairs": []}
        figure.write_text(json.dumps(some), encoding="utf-8")
        assert dot.findall(tool.draw(figure)) == [looks[k] for k in order]


def test_the_stored_picture_shows_the_stored_tables(tool, study):
    stored = (ROOT / "docs/img/robust_control.svg").read_text(encoding="utf-8")
    assert tool.draw(DEMO / "figure.json") == stored
    assert f"상자를 옮겨야 하는 {len(study.counted)}회" in study.words["note"]


def test_the_document_has_the_numbers_of_the_tables(tool, study):
    """The counts of every condition, what the network changed on top of the rival, and
    how many of the lost episodes ended right after the push."""
    guide = GUIDE.read_text(encoding="utf-8")
    lines = guide.splitlines()
    first = [line.startswith("| 조건 | v0.9.1") for line in lines].index(True)
    shown = [
        [cell.strip(" *") for cell in line.strip("|").split("|")]
        for line in lines[first + 2 : first + 2 + len(study.conditions)]
    ]
    for row, (table, condition) in zip(shown, study.conditions.items(), strict=True):
        assert row[0].startswith(condition["name"])
        assert row[1:5] == [str(len(study.kept(table, name))) for name in FOLDERS]
        gained, lost, p = study.pair(table, "steady", "learned")
        assert row[5:] == [f"+{gained} \N{MINUS SIGN}{lost}", f"{p:.2g}"], table
    assert lines[first + 2 + len(study.conditions)] == ""  # no row is left over
    assert f"상자를 옮겨야 하는 {len(study.counted)}회" in guide
    for folder in ("steady", "learned"):
        times = study.after_push("together_1", folder)
        soon = sum(0 <= time <= tool.SOON for time in times)
        assert f"놓친 {len(times)}회 가운데 {soon}회" in guide


def test_the_answer_at_the_top_has_the_numbers_of_the_tables(study):
    """Most people read no further."""
    answer = GUIDE.read_text(encoding="utf-8").partition("![")[0]
    kept = {name: len(study.kept("together_1", name)) for name in FOLDERS}
    gained, lost, p = study.pair("together_1", "steady", "learned")
    for words in (
        f"상자를 {len(study.counted)}회 옮기게",
        f"고전 보정은 {kept['steady']}회",
        f"신경망을 더하면 {kept['learned']}회",
        f"{gained}회를 더 해내는 대신 {lost}회를 새로 놓쳤습니다",
        f"p = {p:.2g}",
        f"v0.9.1은 같은 {len(study.counted)}회에서 {kept['released']}회만",
    ):
        assert words in answer, words


@render
@pytest.mark.parametrize("folder", FOLDERS)
def test_a_stored_episode_comes_out_again(tool, study, tmp_path, monkeypatch, folder):
    """The code, the settings and the weights are still those of the tables.

    All four controllers kept this box, so every column has a number. An arm, a
    correction or a network that works in another way lays it down in another place.
    """
    monkeypatch.chdir(tmp_path)
    stored = study.rows["together_1", folder]["580"]
    error = tool.bin_errors.read(stored["error"].split())
    control = FOLDERS[folder].split()
    row = sys.modules["eval30"].evaluate(580, stored["condition"], error, control)
    assert row.keys() == stored.keys()
    words = stored.keys() - {"episode_id", "code", *NEAR}
    assert {name: str(row[name]) for name in words} == {n: stored[n] for n in words}
    for name, most in NEAR.items():
        assert float(row[name]) == pytest.approx(float(stored[name]), abs=most), name


def test_the_final_comparison_ran_once_on_the_seeds_of_the_plan(study):
    assert study.seeds == [str(seed) for seed in range(500, 600)]
    assert len(study.rows) == 32
    assert list(study.not_as_asked()) == []
