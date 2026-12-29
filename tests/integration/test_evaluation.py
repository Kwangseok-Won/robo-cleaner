"""C-01 and C-02 of docs/tests.md: the fixture of a seed and the 30-episode table."""

import csv
import json
import os
import sys
from dataclasses import replace
from functools import partial
from itertools import combinations
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

SETUP = load_config()["evaluation"]
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_layout
        import eval30
    return bin_layout, eval30


def build(layouts, layout):
    bins = layouts.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False, layout.occupied)
    before = model.key_qpos.copy(), model.body_pos.copy()
    layouts.arrange(model, layout)
    return model, before


def test_a_seed_gives_one_layout_under_every_condition(modules):
    layouts, _ = modules
    plain = layouts.draw(104)
    assert plain == layouts.draw(104) and plain != layouts.draw(105)
    for condition in layouts.CONDITIONS[1:]:
        other = layouts.draw(104, condition)
        assert replace(other, condition="layout", camera=plain.camera) == plain
        assert any(other.camera) == (condition == "camera")
    with pytest.raises(ValueError, match="condition"):
        layouts.draw(104, "fixed")


def test_every_layout_keeps_to_the_ranges(modules):
    layouts, _ = modules
    sites = dict(zip(layouts.bins.BIN_IDS, layouts.bins.TASK["sites_m"], strict=True))
    full = set()
    for seed in range(300):
        layout = layouts.draw(seed, "camera")
        for (x, y, turn), site, shift, limit in [
            (
                layout.tower,
                SETUP["tower_m"],
                *[SETUP[f"tower_{k}"] for k in ("shift_m", "turn_deg")],
            ),
            *[
                (place, sites[i], *[SETUP[f"bin_{k}"] for k in ("shift_m", "turn_deg")])
                for i, place in layout.bins.items()
            ],
        ]:
            assert np.abs(np.subtract((x, y), site)).max() <= shift
            assert abs(np.rad2deg(turn)) <= limit
        assert np.abs(layout.camera[:3]).max() <= SETUP["camera_shift_m"]
        assert np.abs(np.rad2deg(layout.camera[3:])).max() <= SETUP["camera_turn_deg"]
        full.add(layout.occupied)
    assert {(), (6, 7, 8)} <= full  # empty and full desks both occur


@pytest.mark.parametrize("first", [0, 100, 200])
def test_the_parts_of_a_layout_keep_their_distance(modules, first):
    """Measured on the compiled model. Fixed parts never appear among its contacts."""
    layouts, _ = modules
    for seed in range(first, first + 10):
        model, _ = build(layouts, layouts.draw(seed))
        data = layouts.bins.start(model)
        names = {model.body(n).id: n for n in ("bin", "bin7", "bin8", "box", "support")}
        parts = [g for g in range(model.ngeom) if model.geom_bodyid[g] in names]
        solid = [g for g in parts if model.geom_type[g] == mj.mjtGeom.mjGEOM_BOX]
        for a, b in combinations(solid, 2):
            pair = {names[model.geom_bodyid[g]] for g in (a, b)}
            if len(pair) == 2 and pair != {"box", "support"}:
                gap = mj.mj_geomDistance(model, data, a, b, 0.01, None)
                assert gap >= SETUP["gap_min_m"] - 1e-9, (seed, pair)


@pytest.mark.parametrize("seed", [100, 103, 113])
def test_arrange_moves_the_fixture_and_nothing_else(modules, seed):
    layouts, _ = modules
    layout = layouts.draw(seed, "camera")
    model, (keys, bodies) = build(layouts, layout)
    np.testing.assert_array_equal(model.key_qpos[:, :6], keys[:, :6])  # the arm
    moved = {
        model.body(i).name
        for i in range(model.nbody)
        if (model.body_pos[i] != bodies[i]).any()
    }
    assert moved == {"bin", "bin7", "bin8"}
    data = layouts.bins.start(model)
    np.testing.assert_allclose(data.body("box").xpos[:2], layout.tower[:2])
    for i in layout.occupied:
        np.testing.assert_allclose(
            data.body(f"stored_{i}").xpos[:2], layout.stored[i][:2]
        )
    # Every box only touches what carries it.
    allowed = [{"box", "support"}, {"support", "desk"}]
    allowed += [
        {f"stored_{i}", layouts.body_name(i) + "_floor"} for i in layout.occupied
    ]
    for contact in data.contact:
        pair = {model.geom(g).name for g in contact.geom}
        assert pair in allowed or not any("box" in n or "stored" in n for n in pair)


def test_the_tower_starts_from_its_place_in_the_scene(modules):
    layouts, _ = modules
    spec = layouts.bins.pick.load_spec(ROOT / "scenes/top_box.xml")
    for name in ("box", "support"):
        np.testing.assert_allclose(spec.body(name).pos[:2], SETUP["tower_m"])


def test_the_launcher_refuses_an_unknown_condition(tmp_path, monkeypatch, modules):
    layouts, _ = modules
    monkeypatch.chdir(tmp_path)
    assert ("fixed", *layouts.CONDITIONS) == run.CONDITIONS
    with pytest.raises(ValueError, match="condition"):
        run.main(0, condition="dark")
    assert not list(tmp_path.iterdir())


def test_the_rule_is_applied_to_the_true_positions(modules):
    """The nearest empty bin. Bin 8, then bin 6 in the layout of seed 107."""
    layouts, table = modules
    layout = replace(layouts.draw(107), stored={})
    assert table.asked(layout) == [8]
    assert table.asked(replace(layout, stored={8: layout.bins[8]})) == [6]
    assert table.asked(replace(layout, stored=layout.bins)) == []

    x, y, turn = layout.bins[8]
    away = np.subtract((x, y), layout.tower[:2])
    away *= table.TIE / 2 / np.linalg.norm(away)
    near = np.linalg.norm(np.subtract((x, y), layout.tower[:2]) + away)
    level = np.subtract(layout.bins[6][:2], layout.tower[:2])
    level *= near / np.linalg.norm(level)
    tied = {**layout.bins, 6: (*(layout.tower[:2] + level), turn)}
    assert table.asked(replace(layout, bins=tied)) == [6, 8]


@pytest.mark.parametrize("first", [100, 200])
def test_every_bin_of_the_evaluation_is_within_reach(modules, first):
    """The rule may leave the reach out only as long as this holds."""
    layouts, _ = modules
    bins = layouts.bins
    scene = bins.pick.load_spec(ROOT / "scenes/top_box.xml")
    area = bins.Workspace.from_model(scene.compile())
    for seed in range(first, first + 30):
        layout = layouts.draw(seed)
        tower, yaw = np.array(layout.tower[:2]), np.pi / 2 + layout.tower[2]
        for number, place in layout.bins.items():
            goal = {number: np.array(place[:2])}
            seen = bins.Observation(tower, yaw, goal, (number,))
            chosen, moves = bins.plan(seen, None, True, area)
            assert chosen == number and moves


DONE = {"outcome": "success", "reason": "", "elapsed_s": 8.3, "safety": "clear"}


@pytest.mark.parametrize(
    ("verdict", "fallen", "results", "goals", "broken"),
    [
        ({}, [], 1, [8], []),
        ({}, [], 1, [6, 8], []),
        ({}, [], 1, [6], ["chosen"]),
        ({}, [], 0, [8], ["R-06"]),
        ({}, [], 2, [8], ["R-06"]),
        ({"reason": "Off centre 5.1 mm"}, [], 1, [8], ["settled"]),
        ({"reason": "Box fell off the desk"}, ["box"], 1, [8], ["R-02", "settled"]),
        (
            {"reason": "Episode timeout", "elapsed_s": 120.0},
            [],
            1,
            [8],
            ["R-03", "settled"],
        ),
        (
            {"reason": "out_of_bounds", "safety": "violation"},
            [],
            1,
            [8],
            ["R-05", "settled"],
        ),
    ],
)
def test_every_fault_lowers_its_own_count(
    modules, verdict, fallen, results, goals, broken
):
    _, table = modules
    verdict = {"bin_id": 8} | DONE | verdict
    if verdict["reason"]:
        verdict["outcome"] = "failure"
    kept = table.check(verdict, {"fallen": fallen}, results, goals)
    assert kept.keys() == table.CHECKS.keys()
    assert sorted(name for name, good in kept.items() if not good) == broken


@pytest.mark.parametrize(
    ("reason", "goals", "right"),
    [
        ("No empty bin", [], True),
        ("No reachable empty bin", [], False),
        ("No empty bin", [6], False),
        ("Missing marker IDs: [8]", [], False),
    ],
)
def test_a_stop_is_right_only_when_the_rule_leaves_no_bin(
    modules, reason, goals, right
):
    _, table = modules
    kept = table.check({"outcome": "stop", "reason": reason}, {}, 0, goals)
    assert kept["chosen"] == right and kept.get("settled", True) == right
    assert "R-06" not in kept  # a stop has no result to log


def test_the_same_fault_has_one_name(modules):
    _, table = modules

    def kind(reason, outcome="failure", **row):
        return table.kind({"reason": reason, "outcome": outcome, **row})

    assert kind("Off centre 5.77 mm") == kind("Off centre 6.1 mm")
    assert kind("Missing marker IDs: [8]") == "Missing marker IDs"
    assert kind("Lost grip at carry") == "Lost grip at carry"
    assert kind("", "success", **dict.fromkeys(table.CHECKS, 1) | {"chosen": 0}) == (
        "chosen"
    )


@render
def test_the_table_repeats_the_verdict_of_the_judge(tmp_path, monkeypatch, modules):
    """Seed 100 settles a box. All bins of seed 103 are full, so it must stop."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    settled, full = (table.evaluate(seed, "layout") for seed in (100, 103))
    with Path("logs/results.csv").open(newline="") as stream:
        (verdict,) = csv.DictReader(stream)
    assert settled["episode_id"] == verdict["episode_id"]
    assert settled["outcome"] == verdict["outcome"] == "success"
    assert float(verdict["elapsed_s"]) == settled["elapsed_s"]
    assert settled["all"] == settled["settled"] == 1 and settled["attempts"] == 1
    assert settled["asked"] == str(settled["bin"]) and full["asked"] == ""
    assert full["outcome"] == "stop" and full["reason"] == "No empty bin"
    assert full["all"] == full["chosen"] == 1
    assert full["settled"] == full["R-06"] == ""
    assert full["attempts"] == 0 and full["elapsed_s"] == 0
    assert (settled["stage"], full["stage"]) == ("", "SELECT")
    assert json.loads(Path("results/runs/latest.json").read_text())["status"] == "STOP"


@render
def test_an_episode_that_breaks_off_does_not_end_the_table(
    tmp_path, monkeypatch, modules
):
    """The first of two episodes ends without a verdict that anyone can use."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    publish = run._publish

    def break_off(seed, trace):
        if seed == 100:
            raise RuntimeError("missing_samples")
        publish(seed, trace)

    monkeypatch.setattr(run, "_publish", break_off)
    monkeypatch.setattr(sys, "argv", ["eval30.py", "--seeds", "100", "101"])
    table.main()
    with Path("results/eval/layout_100_101.csv").open(newline="") as stream:
        broken, whole = csv.DictReader(stream)
    assert (broken["outcome"], broken["reason"]) == ("error", "missing_samples")
    assert broken["stage"] == "FINISH"  # the arm was done
    assert broken["all"] == "0" and broken["settled"] == broken["R-02"] == ""
    assert whole["all"] == "1"


@render
def test_an_episode_without_a_record_is_not_a_result(tmp_path, monkeypatch, modules):
    """The disk is full for this episode, while another one could store its record."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    run.main(103, condition="layout")
    write = Path.write_text

    def refuse(self, *args, **options):
        if self.name in ("pending.json", "summary.json"):
            raise OSError("The disk is full")
        return write(self, *args, **options)

    monkeypatch.setattr(Path, "write_text", refuse)
    with pytest.raises(OSError, match="The disk is full"):
        table.evaluate(212, "layout")


@render
def test_a_lost_last_event_is_no_fault_of_the_arm(tmp_path, monkeypatch, modules):
    """The box settled and the result is stored, but the event after it is not."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()
    emit = bins.BinRecord.emit

    def lose(self, stage, event, *args, **options):
        if (stage, event) == ("FINISH", "judged"):
            raise OSError("The disk is full")
        return emit(self, stage, event, *args, **options)

    monkeypatch.setattr(bins.BinRecord, "emit", lose)
    row = table.evaluate(200, "layout")
    assert (row["outcome"], row["stage"], row["R-06"]) == ("error", "FINISH", 1)


@render
@pytest.mark.parametrize(("seen", "broken"), [("fall", "R-02"), ("leave", "R-05")])
def test_the_table_names_the_stage_in_which_only_the_judge_saw_a_fault(
    tmp_path, monkeypatch, modules, seen, broken
):
    """The first sample while carrying is bad. The arm still settles the box."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()
    recorder = sys.modules[bins.BinRecord.__module__]
    observe = bins.BinRecord.observe
    bad = []

    def look(self, stage, model, data):
        if stage != "carry" or bad:
            return observe(self, stage, model, data)
        bad.append(stage)
        part = data.geom("support") if seen == "fall" else data.site(recorder.TIP)
        true = part.xpos.copy()
        part.xpos[:] = -1, 0, 0  # beside the desk and on the floor
        observe(self, stage, model, data)
        part.xpos[:] = true

    monkeypatch.setattr(bins.BinRecord, "observe", look)
    row = table.evaluate(200, "layout")
    assert (row["outcome"], row["stage"]) == ("failure", "carry")
    kept = {name for name in ("R-02", "R-03", "R-05", "R-06") if row[name]}
    assert kept == {"R-02", "R-03", "R-05", "R-06"} - {broken}


@render
@pytest.mark.parametrize(
    ("seed", "error", "limit", "stage"),
    [
        pytest.param(200, None, 6.0, "carry", id="timeout"),
        pytest.param(204, ("height", 0.004), None, "carry", id="lost grip"),
        pytest.param(229, ("zero", 0.5), None, "settle", id="off centre"),
    ],
)
def test_the_log_names_the_stage_of_every_failure(
    tmp_path, monkeypatch, modules, seed, error, limit, stage
):
    """The operator looks at one place, whoever saw the fault first."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    if limit:  # the arm stops at the limit, so no sample is later than that
        bins, _ = run._experiment()
        monkeypatch.setitem(bins.pick.CONFIG, "episode_limit_s", limit)
    row = table.evaluate(seed, "layout", error)
    last = json.loads(Path("logs/events.jsonl").read_text().splitlines()[-1])
    assert (row["outcome"], last["event"]) == ("failure", "judged")
    assert last["fault_stage"] == row["stage"] == stage


def test_a_run_that_never_began_is_not_a_result(tmp_path, monkeypatch, modules):
    _, table = modules
    monkeypatch.chdir(tmp_path)

    def refuse(seed, **options):
        raise OSError("No renderer")

    monkeypatch.setattr(run, "main", refuse)
    with pytest.raises(OSError, match="No renderer"):
        table.evaluate(100, "layout")

    monkeypatch.setattr(sys, "argv", ["eval30.py", "--out", "new.csv"])
    with pytest.raises(OSError, match="No renderer"):
        table.main()
    assert not list(tmp_path.iterdir())  # no empty table either


@render
@pytest.mark.parametrize("fault", ["no renderer", "full disk", "damaged results"])
def test_an_error_that_leaves_nothing_is_not_replaced_by_another(
    tmp_path, monkeypatch, modules, fault
):
    """The episode has begun, but its record or its first event is missing."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    replace = Path.replace

    def refuse(self, target):
        if Path(target).name == "episode.json":
            raise OSError("No space left on device")
        return replace(self, target)

    def no_renderer(*args, **options):
        raise OSError("No renderer")

    if fault == "full disk":
        monkeypatch.setattr(Path, "replace", refuse)
    elif fault == "no renderer":
        monkeypatch.setattr(mj, "Renderer", no_renderer)
    else:
        Path("logs").mkdir()
        Path("logs/results.csv").write_text("bad,header\nx,y\n")
    with pytest.raises(OSError, match=r"No space left|No renderer|results header"):
        table.evaluate(100 if fault == "damaged results" else 103, "layout")


@render
def test_a_stop_does_not_need_the_file_of_results(tmp_path, monkeypatch, modules):
    """All bins of seed 103 are full. Another program damaged logs/results.csv."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    Path("logs").mkdir()
    Path("logs/results.csv").write_text("bad,header\nx,y\n")
    row = table.evaluate(103, "layout")
    assert (row["outcome"], row["all"], row["R-06"]) == ("stop", 1, "")


def test_other_lines_in_the_log_do_not_matter(tmp_path, monkeypatch, modules):
    """Somebody else runs episodes at the same time, and some lines are broken."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    log = Path("logs/events.jsonl")
    log.parent.mkdir()

    def write(*events):
        keys = "episode_id", "seq", "stage", "event"
        with log.open("a", encoding="utf-8") as stream:
            for event in events:
                if isinstance(event, tuple):
                    event = json.dumps(dict(zip(keys, event, strict=True)))
                stream.write(event + "\n")

    write(("z", 1, "carry", "started"), "", "not JSON", '"a"', '["a"]')
    write(("a", 1, "close", "started"), ("b", 1, "SELECT", "stopped"), "null", "[]")
    write('{"episode_id": "b", "se', ("c", 1, "SELECT", "selected"))
    write(("a", 2, "FINISH", "judged"), ("c", 3, "lift", "started"))
    write(("e", 1, "SELECT", "selected"), ("e", 2, "close", "started"))
    write('{"episode_id": "f"}')
    write(("g", 1, None, "started"), ("g", 2, "FINISH", "judged"))
    write(("h", 1, "  ", "started"), ("h", 2, "FINISH", "judged"))
    own = table.own_events("a", "failure")
    assert [event["stage"] for event in own] == ["close", "FINISH"]
    assert table.broke_off({"outcome": "failure"}, own, 1) == "close"
    assert table.broke_off({"outcome": "error"}, own, 0) == "FINISH"
    assert table.broke_off({"outcome": "error"}, own[:1], 0) == "close"
    assert len(table.own_events("b", "stop")) == 1
    assert len(table.own_events("e", "error")) == 2  # it may end anywhere
    # One line of c is gone, all of d and the judgement of e. That of f says nothing,
    # and the first ones of g and h do not tell their stage.
    lost = {"c": "error", "d": "error", "e": "success", "f": "error"}
    lost |= dict.fromkeys("gh", "failure")
    for episode, outcome in lost.items():
        with pytest.raises(RuntimeError, match=f"episode {episode} are missing"):
            table.own_events(episode, outcome)


@render
def test_another_run_at_the_same_time_does_not_get_into_the_row(
    tmp_path, monkeypatch, modules
):
    """Seed 103 stops while the table still waits for the verdict of seed 100."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    play = run.main

    def disturbed_run(seed, begins=True, **options):
        verdict = play(seed, **options) if begins else None
        assert play(103, condition="layout")["outcome"] == "stop"
        if not begins:
            raise OSError("No renderer")
        return verdict

    monkeypatch.setattr(run, "main", disturbed_run)
    row = table.evaluate(100, "layout")
    assert (row["outcome"], row["all"], row["attempts"]) == ("success", 1, 1)
    assert (
        row["center_error_mm"]
        and row["episode_id"]
        != json.loads(Path("results/runs/latest.json").read_text())["episode_id"]
    )

    # Seed 100 does not begin at all, so the only new episode is not this one.
    monkeypatch.setattr(run, "main", partial(disturbed_run, begins=False))
    with pytest.raises(OSError, match="No renderer"):
        table.evaluate(100, "layout")


ROW = {"bin": 6, "outcome": "success", "elapsed_s": 8.3, "reason": ""}


def test_a_full_disk_costs_the_newest_line_only(tmp_path, modules):
    _, table = modules
    path = tmp_path / "table.csv"

    class Full:
        """A file on a disk without room for the third line."""

        def __init__(self, stream):
            self.stream, self.flush = stream, stream.flush

        def write(self, line):
            if line.startswith("202"):
                raise OSError("No space left on device")
            return self.stream.write(line)

    rows = [{"seed": seed} | ROW for seed in (200, 201, 202)]
    with table.create(path, numbered=False) as stream:
        with pytest.raises(OSError, match="No space"):
            table.fill(Full(stream), rows)
        # Before the file is closed, as after a power cut.
        with path.open(encoding="utf-8", newline="") as saved:
            assert [row["seed"] for row in csv.DictReader(saved)] == ["200", "201"]


def test_only_the_own_empty_table_is_removed(tmp_path, monkeypatch, modules):
    """The table was moved away, and another run took its name meanwhile."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    path = Path("results/eval/layout_100_129.csv")

    def swapped(*args):
        try:
            path.rename("moved.csv")
        except PermissionError:
            pytest.skip("An open file cannot be moved here")
        path.write_text("", encoding="utf-8")
        raise OSError("No renderer")

    monkeypatch.setattr(table, "evaluate", swapped)
    monkeypatch.setattr(sys, "argv", ["eval30.py"])
    with pytest.raises(OSError, match="No renderer"):
        table.main()
    assert path.exists() and Path("moved.csv").exists()


def test_an_empty_table_in_use_does_not_hide_the_first_error(
    tmp_path, monkeypatch, modules
):
    """Windows does not remove a file that another program reads."""
    _, table = modules
    monkeypatch.chdir(tmp_path)

    def no_renderer(*args):
        raise OSError("No renderer")

    def in_use(self, **options):
        raise PermissionError(13, "Another program reads it", str(self))

    monkeypatch.setattr(table, "evaluate", no_renderer)
    monkeypatch.setattr(Path, "unlink", in_use)
    monkeypatch.setattr(sys, "argv", ["eval30.py"])
    with pytest.raises(OSError, match="No renderer"):
        table.main()


@pytest.mark.parametrize("linked", [False, True])
def test_no_table_is_ever_overwritten(tmp_path, monkeypatch, modules, linked):
    """Not an older one, also behind a link, and not the one of another run."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(table, "report", lambda rows: None)
    monkeypatch.setattr(table, "evaluate", lambda seed, *_: {"seed": seed} | ROW)
    folder, name = Path("results/eval"), "layout_100_100.csv"
    older = Path("results/runs" if linked else folder) / name
    for own in {folder, older.parent}:
        own.mkdir(parents=True)
    older.write_text("an older table", encoding="utf-8")
    if linked:
        try:
            (folder / name).symlink_to(older.resolve())
        except OSError:
            pytest.skip("Links need more rights here")
    with table.create(folder / name, numbered=True) as other:
        assert Path(other.name).name == "layout_100_100_2.csv"
        monkeypatch.setattr(sys, "argv", ["eval30.py", "--seeds", "100", "100"])
        table.main()
    names = [f"layout_100_100{number}.csv" for number in ("", "_2", "_3")]
    assert sorted(os.listdir(folder)) == names
    older, others, own = ((folder / name).read_text("utf-8") for name in names)
    assert (older, others) == ("an older table", "") and own.startswith("seed,bin")


@pytest.mark.parametrize(
    ("own", "reason"),
    [
        ("logs/run_201.csv", "logs"),
        ("results/runs/../runs/a.csv", "results/runs"),
        ("results", "results/runs"),  # a folder is needed there
        ("./MUJOCO_LOG.TXT", "MUJOCO_LOG.TXT"),
        ("MUJOCO_LOG.TXT/a.csv", "MUJOCO_LOG.TXT"),  # and a file here
    ],
)
def test_a_table_does_not_go_among_the_files_of_the_episodes(
    tmp_path, monkeypatch, capsys, modules, own, reason
):
    _, table = modules
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["eval30.py", "--out", own])
    monkeypatch.setattr(run, "main", lambda *args, **options: pytest.fail("It ran"))
    with pytest.raises(SystemExit) as stop:
        table.main()
    printed = capsys.readouterr().err
    assert stop.value.code == 2 and f"every episode writes to {reason}\n" in printed
    assert not list(tmp_path.iterdir())


def test_the_way_to_a_table_blocks_no_log(tmp_path, monkeypatch, capsys, modules):
    """The folders on the way are made, and logs/events.jsonl must not be one."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(table, "report", lambda rows: None)
    monkeypatch.setattr(table, "evaluate", lambda seed, *_: {"seed": seed} | ROW)
    way = "logs/events.jsonl/../../table.csv"
    monkeypatch.setattr(sys, "argv", ["eval30.py", "--seeds", "1", "1", "--out", way])
    table.main()
    assert [path.name for path in tmp_path.iterdir()] == ["table.csv"]


@pytest.mark.parametrize("fault", ["a folder", "a table", "a link", "its folder"])
def test_an_output_that_is_not_new_is_refused_before_the_first_episode(
    tmp_path, monkeypatch, capsys, modules, fault
):
    _, table = modules
    monkeypatch.chdir(tmp_path)
    out = Path("table.csv")

    def refuse(*args, **options):
        raise PermissionError(13, "Permission denied")

    if fault == "a folder":
        out.mkdir()
    elif fault == "a table":
        out.write_text("the reference", encoding="utf-8")
    elif fault == "a link":
        try:
            out.symlink_to("nowhere.csv")
        except OSError:
            pytest.skip("Links need more rights here")
    else:  # root may write everywhere, so the refusal of the system is played
        monkeypatch.setattr(Path, "open", refuse)
    before = sorted(os.listdir())
    monkeypatch.setattr(sys, "argv", ["eval30.py", "--out", "table.csv"])
    monkeypatch.setattr(run, "main", lambda *args, **options: pytest.fail("It ran"))
    with pytest.raises(SystemExit) as stop:
        table.main()
    monkeypatch.undo()
    assert stop.value.code == 2 and "--out: " in capsys.readouterr().err
    assert sorted(os.listdir(tmp_path)) == before
    if fault == "a table":
        assert (tmp_path / out).read_text(encoding="utf-8") == "the reference"


@render
@pytest.mark.parametrize(
    ("seed", "stage", "attempts", "reason"),
    [
        (1000, "approach", 0, "Upper box turned"),  # the open jaws hit it
        (1002, "descend", 0, "Upper box turned"),
        (1010, "close", 1, "Not a vertical lift"),
    ],
)
def test_the_table_tells_where_an_episode_broke_off(
    tmp_path, monkeypatch, modules, seed, stage, attempts, reason
):
    """With an arm that sits 2 mm too low, see docs/pilot.md."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    row = table.evaluate(seed, "layout", ("height", -0.002))
    assert (row["outcome"], row["reason"]) == ("failure", reason)
    assert (row["stage"], row["attempts"]) == (stage, attempts)
