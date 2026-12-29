"""Day 11. Check the installed CLI, all fixtures and replayable evidence."""

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from robo_cleaner import run

render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.mark.parametrize("seed", [-1, True, 1.0, "0", None])
def test_strict_seed_before_writing(tmp_path, monkeypatch, seed):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="seed"):
        run.main(seed)
    assert not list(tmp_path.iterdir())


def launch(tmp_path, *args, env=None):
    command = shutil.which("robo-cleaner")
    assert command
    return subprocess.run(
        [command, *args],
        cwd=tmp_path,
        check=False,
        text=True,
        capture_output=True,
        timeout=120,
        env=env,
    )


@pytest.mark.skipif(sys.platform != "linux", reason="Other systems have a display")
def test_missing_graphics_is_an_error_and_not_a_verdict(tmp_path):
    """An installation on a Linux machine without a display, before MUJOCO_GL is set."""
    screens = ("DISPLAY", "WAYLAND_DISPLAY", "MUJOCO_GL")
    env = {name: value for name, value in os.environ.items() if name not in screens}
    result = launch(tmp_path, env=env)
    assert result.returncode == 2 and not result.stdout
    assert "Episode error: FatalError: " in result.stderr
    assert "Traceback" not in result.stderr
    assert not (tmp_path / "logs/results.csv").exists()


@render
def test_recorded_episode_and_atomic_replacement(tmp_path):
    import mujoco as mj
    import numpy as np

    latest = tmp_path / "logs/run_5.csv"
    previous = original = None
    for options in [("--record",), ()]:
        result = launch(tmp_path, "--seed", "5", *options)
        assert result.returncode == 0, result.stderr
        (line,) = result.stdout.splitlines()
        summary = json.loads(line)
        assert summary["outcome"] == "success" and summary["bin_id"] == 7
        episode = tmp_path / "results/runs" / summary["episode_id"]
        trace = episode / latest.name
        assert trace.read_bytes() == latest.read_bytes()
        model_path = episode / "model.mjb"
        frames_path = episode / "frames.jsonl"
        if previous:
            assert previous != trace and previous.read_bytes() == original
            assert not model_path.exists() and not frames_path.exists()
            continue
        previous = trace
        original = trace.read_bytes()
        model = mj.MjModel.from_binary_path(str(model_path))
        data = mj.MjData(model)
        frames = list(map(json.loads, frames_path.read_text().splitlines()))
        assert len(frames) == 1 + round(summary["elapsed_s"] / model.opt.timestep)
        for frame in (frames[0], frames[len(frames) // 2], frames[-1]):
            data.qpos[:] = frame["qpos"]
            mj.mj_forward(model, data)
            np.testing.assert_allclose(data.geom("box").xpos, frame["box"], atol=1e-8)
        assert frames[-1]["stage"] == "settle"
        assert frames[-1]["t"] == summary["elapsed_s"]


@render
def test_unoccupied_fixture_and_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    summary = run.main(1)
    with Path("logs/results.csv").open(newline="") as stream:
        (row,) = csv.DictReader(stream)
    first = json.loads(Path("logs/events.jsonl").read_text().splitlines()[0])
    assert first["empty"] == [6, 7, 8]
    assert first["episode_id"] == summary["episode_id"] == row["episode_id"]
    assert row["outcome"] == summary["outcome"] == "success"
    assert first["bin_id"] == summary["bin_id"]


@render
def test_corrupt_results_cannot_publish_new_trace(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    path = logs / "run_0.csv"
    path.write_text("previous\n")
    (logs / "results.csv").write_text("bad header\n")
    result = launch(tmp_path)
    assert result.returncode != 0 and "result" in result.stderr
    assert not result.stdout
    assert path.read_text() == "previous\n"


@render
@pytest.mark.parametrize("seed", [212, 200])
def test_an_unsaved_summary_cannot_publish_an_end(tmp_path, monkeypatch, capsys, seed):
    """All bins of seed 212 are full. The box of seed 200 settles."""
    monkeypatch.chdir(tmp_path)
    write = Path.write_text

    def refuse(self, *args, **options):
        if self.name == "summary.json":
            raise OSError("The disk is full")
        return write(self, *args, **options)

    monkeypatch.setattr(Path, "write_text", refuse)
    words = ["run.py", "--seed", str(seed), "--condition", "layout"]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        run.cli()
    printed = capsys.readouterr()
    assert stop.value.code == 2 and not printed.out
    assert "Episode error: The disk is full" in printed.err
    latest = json.loads(Path("results/runs/latest.json").read_text())
    own = Path("results/runs", latest["episode_id"], "episode.json")
    assert json.loads(own.read_text()) == latest
    assert (latest["status"], latest["stop_reason"]) == ("ERROR", "The disk is full")
    assert f"\nIts folder: results/runs/{latest['episode_id']}\n" in printed.err

    # The next one does not begin, so it must not point to the folder of another.
    monkeypatch.setattr(sys, "argv", [*words, "--error", "zer0", "1"])
    with pytest.raises(SystemExit) as stop:
        run.cli()
    printed = capsys.readouterr()
    assert stop.value.code == 2 and "Unknown error: zer0" in printed.err
    assert "Its folder" not in printed.err


@render
@pytest.mark.parametrize(
    ("seen", "reason", "safety", "stage"),
    [
        ("fall", "Box fell off the desk", "clear", "carry"),
        ("leave", "out_of_bounds", "violation", "carry"),
        ("late", "Episode timeout", "clear", "unfold"),
    ],
)
def test_a_failure_that_only_the_judge_saw_is_a_verdict(
    tmp_path, monkeypatch, capsys, seen, reason, safety, stage
):
    """The arm finishes all its moves, so nothing but the judge can tell."""
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()
    recorder = sys.modules[bins.BinRecord.__module__]
    observe = bins.BinRecord.observe

    def look(self, now, model, data):
        places = {"fall": data.geom("support"), "leave": data.site(recorder.TIP)}
        if now != "carry" or seen not in places:
            return observe(self, now, model, data)
        place = places[seen].xpos
        true = place.copy()
        place[:] = -1, 0, 0  # beside the desk and on the floor
        observe(self, now, model, data)
        place[:] = true

    monkeypatch.setattr(bins.BinRecord, "observe", look)
    if seen == "late":
        monkeypatch.setattr(recorder, "LIMIT", 1.0)
    words = ["run.py", "--seed", "200", "--condition", "layout"]
    monkeypatch.setattr(sys, "argv", words)
    assert run.cli() == 1
    printed = capsys.readouterr()
    assert not printed.err
    verdict = json.loads(printed.out)
    assert (verdict["outcome"], verdict["reason"]) == ("failure", reason)
    assert verdict["safety"] == safety
    folder = Path("results/runs", verdict["episode_id"])
    assert json.loads((folder / "summary.json").read_text()) == verdict
    latest = json.loads(Path("results/runs/latest.json").read_text())
    assert (latest["status"], latest["stop_reason"]) == ("STOP", reason)
    with Path("logs/results.csv").open(newline="") as stream:
        (row,) = csv.DictReader(stream)
    assert (row["episode_id"], row["outcome"]) == (verdict["episode_id"], "failure")
    last = json.loads(Path("logs/events.jsonl").read_text().splitlines()[-1])
    assert last["fallen"] == (["support"] if seen == "fall" else [])
    assert last["fault_stage"] == stage


@render
def test_a_stop_replaces_the_older_trace_of_its_seed(tmp_path, monkeypatch):
    """Seed 103 leaves an empty bin in the fixed layout, but none in the other one."""
    monkeypatch.chdir(tmp_path)
    moved = run.main(103)
    stop = run.main(103, condition="layout")
    assert (moved["outcome"], stop["outcome"]) == ("success", "stop")
    latest = Path("logs/run_103.csv")
    assert latest.read_text() == "t_s,state\n0.0,SELECT\n"
    older, own = (
        Path("results/runs", e["episode_id"], latest.name) for e in (moved, stop)
    )
    assert own.read_bytes() == latest.read_bytes()
    assert older.read_text().endswith(",FINISH\n")
    with Path("logs/results.csv").open(newline="") as stream:
        (row,) = csv.DictReader(stream)  # nobody judges a stop
    assert row["episode_id"] == moved["episode_id"]


@render
def test_a_stop_without_words_is_still_a_stop(tmp_path, monkeypatch):
    """No code of ours raises such an error, but a library may."""
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()

    def silent(*args, **options):
        raise ValueError

    monkeypatch.setattr(bins, "plan", silent)
    stop = run.main(0)
    assert (stop["outcome"], stop["reason"]) == ("stop", "ValueError")
    latest = json.loads(Path("results/runs/latest.json").read_text())
    assert (latest["status"], latest["stop_reason"]) == ("STOP", "ValueError")


@render
def test_an_interrupted_run_tells_which_episode_it_was(tmp_path, monkeypatch):
    """Ctrl+C while the robot looks at the first photograph."""
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()

    def press(*args, **options):
        raise KeyboardInterrupt

    monkeypatch.setattr(bins, "sense", press)
    with pytest.raises(KeyboardInterrupt) as stop:
        run.main(0)
    assert Path("results/runs", stop.value.episode_id, "top.png").exists()


@render
@pytest.mark.parametrize("failure", ["frames", "shortcut"])
def test_artifact_failure_cannot_publish_pass(tmp_path, monkeypatch, failure):
    monkeypatch.chdir(tmp_path)
    _, replay = run._experiment()
    shortcut = Path("logs/run_0.csv")
    shortcut.parent.mkdir()
    shortcut.write_text("previous\n")
    replace = Path.replace

    def fail_frames(*args):
        raise OSError("Cannot save frames")

    def replace_except_shortcut(self, target):
        if target == shortcut:
            raise PermissionError("Locked shortcut")
        return replace(self, target)

    if failure == "frames":
        monkeypatch.setattr(replay, "save_frames", fail_frames)
    else:
        monkeypatch.setattr(Path, "replace", replace_except_shortcut)
    with pytest.raises(OSError, match=r"Cannot save frames|Locked shortcut"):
        run.main(0, record=True)
    assert shortcut.read_text() == "previous\n"
    latest = json.loads(Path("results/runs/latest.json").read_text())
    assert latest["status"] == "ERROR" and latest["photos"]["settled"] is None
    with Path("logs/results.csv").open(newline="") as stream:
        (verdict,) = csv.DictReader(stream)
    assert verdict["episode_id"] == latest["episode_id"]
    assert verdict["outcome"] == "success"
