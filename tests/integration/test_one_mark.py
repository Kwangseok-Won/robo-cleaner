"""Whole episodes with one printed mark, bins without a number and a plain box.

tests/integration/test_perception.py looks at single photographs.
"""

import json
import os
import sys
from dataclasses import replace
from importlib import import_module

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(ROOT / "scripts")
    bin_errors, bin_layout, bins, eval30, plain_desk = map(
        import_module, ("bin_errors", "bin_layout", "multi_bin", "eval30", "plain_desk")
    )

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)


def events():
    lines = run.LOGS.joinpath("events.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in lines.splitlines()]


@needs_camera
@pytest.mark.parametrize("level", [1, 5])
def test_the_robot_counts_the_bins_by_itself(level):
    """One box and one bin, then a tower and three bins. Nobody tells it a number."""
    seed = 1003
    layout = bin_layout.of_level(bin_layout.draw(seed), level)
    result = run.main(seed, condition="layout", marks="one", level=level)
    assert (result["outcome"], result["reason"]) == ("success", "")
    assert (result["marks"], result["level"]) == ("one", level)
    assert result["layout_bin"] in eval30.asked(layout)
    first = next(event for event in events() if event["event"] == "selected")
    assert first["bin_id"] == result["bin_id"] in first["empty"]
    assert sorted(first["bins"]) == [str(n + 1) for n in range(len(layout.bins))]
    seen = np.array(first["bins"][str(result["bin_id"])])
    true = layout.bins[result["layout_bin"]][:2]
    assert np.linalg.norm(seen - true) < 0.002
    # Nobody has to measure what a person hung and laid down by eye
    record = json.loads(
        (run.RUNS / result["episode_id"] / "episode.json").read_text(encoding="utf-8")
    )
    assert record["result"]["max_error_mm"] < 5
    assert record["result"]["target"] == result["bin_id"]


@needs_camera
def test_when_every_bin_is_full_nothing_moves():
    seed = next(
        seed for seed in range(1000, 1100) if bin_layout.draw(seed).occupied[:1] == (6,)
    )
    result = run.main(seed, condition="layout", marks="one", level=2)
    assert (result["outcome"], result["reason"]) == ("stop", "No empty bin")
    assert [event["event"] for event in events()] == ["stopped"]
    assert "layout_bin" not in result


@needs_camera
def test_the_table_has_the_numbers_of_the_layout(capsys):
    row = eval30.evaluate(1003, "layout", marks="one", level=3)
    layout = bin_layout.of_level(bin_layout.draw(1003), 3)
    assert row["bin"] in eval30.asked(layout) and row["all"] == 1
    assert (row["marks"], row["level"]) == ("one", 3)
    assert row["asked"].split() == [str(n) for n in eval30.asked(layout)]
    eval30.report([row])
    assert "condition layout, marks one, level 3" in capsys.readouterr().out


@needs_camera
@pytest.mark.parametrize("error", [("noise", 8.0), ("lens", 0.1), ("smudge", 0.2)])
def test_errors_of_the_camera_fit_the_photograph_of_the_phone(error):
    result = run.main(1004, condition="layout", marks="one", level=1, error=error)
    assert result["outcome"] == "success", result["reason"]


@needs_camera
def test_a_retry_looks_again_and_goes_to_the_same_bin(monkeypatch):
    """The jaws close on nothing once. The new photograph counts the bins from the other
    side, so the chosen one has another number in it."""
    sense, seen, tries = plain_desk.PlainDesk.sense, [], []

    def counted(self, *what):
        found = sense(self, *what)
        seen.append(found)
        if len(seen) == 1:
            return found
        last = len(found.bins) + 1
        return replace(
            found,
            bins={last - n: place for n, place in found.bins.items()},
            empty=tuple(last - n for n in found.empty),
        )

    def leave_the_jaws_open(moves):
        tries.append(moves)
        if len(tries) > 1:
            return moves
        jaws = moves[0][2][-1]
        return [(stage, s, np.append(goal[:-1], jaws)) for stage, s, goal in moves]

    monkeypatch.setattr(plain_desk.PlainDesk, "sense", counted)
    fixture = run._fixture(1000, "layout", None, "one", 5)
    _, _, result = bins.run(change_moves=leave_the_jaws_open, **fixture)
    assert len(seen) == len(tries) == 2
    chosen = result["target"]
    assert chosen != 2  # the one in the middle keeps its number
    assert np.linalg.norm(seen[1].bins[chosen] - seen[0].bins[chosen]) < 0.002
    assert result["max_error_mm"] < 5  # of the box beside the middle of that bin


@needs_camera
def test_an_arm_that_touches_the_holder_has_failed():
    """Its lower part sinks between the box and the bin after the photograph."""
    fixture, scenes = run._fixture(1003, "layout", None, "one", 1), []

    def arrange(model):
        fixture["arrange"](model)
        scenes.append(model)

    def sink(moves):
        (model,), half = scenes, np.sqrt(0.5)
        part = model.body("neck_low")
        part.pos[:] = 0.13, -0.12, bins.pick.DESK + 0.12
        part.quat[:] = half, 0, half, 0  # it lies along x
        return moves

    with pytest.raises(bins.MotionError, match=r"Unexpected contact .*neck_low"):
        bins.run(change_moves=sink, **fixture | {"arrange": arrange})


def test_a_bin_that_is_gone_is_not_the_same_one():
    fresh = bins.Observation(np.zeros(2), 0.0, {1: np.array([0.2, 0.1])}, (1,))
    again = plain_desk.PlainDesk.again
    assert again(fresh, np.array([0.21, 0.1])) == 1
    with pytest.raises(ValueError, match="The chosen bin is gone"):
        again(fresh, np.array([0.3, 0.1]))
    with pytest.raises(ValueError, match="gone"):
        again(bins.Observation(np.zeros(2), 0.0, {}, ()), np.array([0.3, 0.1]))


@needs_camera
def test_the_drawing_of_the_arm_gives_its_memory_back():
    fixture = run._fixture(1003, "layout", None, "one", 1)
    bins.run(**fixture)
    assert fixture["plain"]._arm._renderer is None


@pytest.mark.parametrize(
    ("options", "words"),
    [
        ({"marks": "two"}, "Expected marks from"),
        ({"level": 3}, "5 without --marks one"),
        ({"marks": "one", "level": 0}, "a level from 1 to 5"),
        ({"marks": "one", "level": 6}, "a level from 1 to 5"),
    ],
)
def test_what_the_desk_cannot_have_is_refused_before_anything_starts(options, words):
    with pytest.raises(ValueError, match=words):
        run.main(1000, condition="layout", **options)
    assert not run.LOGS.exists()


def test_the_commands_have_the_options(monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(
        run,
        "main",
        lambda seed, **options: asked.append(options) or {"outcome": "stop"},
    )
    monkeypatch.setattr(sys, "argv", ["robo-cleaner", "--marks", "one", "--level", "2"])
    assert run.cli() == 1
    assert (asked[0]["marks"], asked[0]["level"]) == ("one", 2)
    monkeypatch.setattr(sys, "argv", ["eval30.py", "--level", "2"])
    with pytest.raises(SystemExit):
        eval30.main()
    assert "--level needs --marks one" in capsys.readouterr().err
    rows = []
    monkeypatch.setattr(
        eval30, "evaluate", lambda *what: rows.append(what) or {"seed": what[0]}
    )
    monkeypatch.setattr(eval30, "fill", lambda stream, found: list(found))
    monkeypatch.setattr(eval30, "report", lambda found: None)
    words = "eval30.py --marks one --level 2 --seeds 1000 1001"
    monkeypatch.setattr(sys, "argv", words.split())
    eval30.main()
    assert [what[-2:] for what in rows] == [("one", 2)] * 2
    assert "one_mark_level2_layout_1000_1001.csv" in capsys.readouterr().out


@needs_camera
def test_the_marked_desk_is_as_before():
    """Its summary, its table and its numbers do not know the other desk."""
    result = run.main(0)
    assert (
        "marks" not in result and "layout_bin" not in result and "level" not in result
    )
    assert result["bin_id"] == 8


def test_a_level_only_takes_things_away():
    layout = bin_layout.draw(1019)
    assert layout.occupied and bin_layout.of_level(layout, 5) == layout
    for level, (numbers, boxes, full) in bin_layout.LEVELS.items():
        less = bin_layout.of_level(layout, level)
        assert tuple(less.bins) == numbers and boxes in (1, 2)
        assert less.bins.items() <= layout.bins.items()
        kept = {n for n in layout.stored if full and n in numbers}
        assert set(less.stored) == kept
        assert (less.tower, less.camera) == (layout.tower, layout.camera)


def test_a_single_box_lies_like_the_upper_one_of_a_tower():
    model = bins.build("apriltag", bins.BIN_IDS, False, False)
    bin_layout.turn_like_a_tower(model)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    long = np.argmax(model.geom("box").size)
    assert abs(data.geom("box").xmat.reshape(3, 3)[1, long]) == pytest.approx(1)
