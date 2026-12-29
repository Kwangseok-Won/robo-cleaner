"""I-03, T-03 and T-04. Judge physics samples independently of motion status."""

import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def samples():
    """Record a real lift and placement once. Only the judge sees fault injections."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import multi_bin as bins

        mj = bins.mj
        model = bins.build("apriltag", bins.BIN_IDS, True, False, (6,))
        data = bins.start(model)
        with mj.Renderer(model, bins.pick.HEIGHT, bins.pick.WIDTH) as renderer:
            renderer.update_scene(data, camera="top")
            obs = bins.sense(renderer.render(), "apriltag", bins.BIN_IDS, True)
        target, moves = bins.plan(obs, None, True, bins.Workspace.from_model(model))
        assert target == 8
        frames = []
        spec = mj.mjtState.mjSTATE_INTEGRATION

        def capture(stage, m, d):
            state = np.empty(mj.mj_stateSize(m, spec))
            mj.mj_getState(m, d, state, spec)
            frames.append((stage, state))

        bins.trial(model, data, moves, bins.BIN_IDS, target, True, observe=capture)
        yield bins, model, obs, frames, spec


@pytest.fixture
def replay(samples, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bins, model, obs, frames, spec = samples
    mj = bins.mj

    def run(*, omit=None, until=None, fault=None, wait_until=None):
        data = bins.start(model)
        trace = bins.BinRecord()
        trace.selected(obs, 8, model, data)
        for i, (stage, state) in enumerate(frames[:until]):
            mj.mj_setState(model, data, state, spec)
            if i == omit:
                continue
            if fault:
                fault(i, data)
            mj.mj_forward(model, data)
            trace.observe(stage, model, data)
        if wait_until is not None:
            # Include the time taken by a delayed final check in the same Scene.
            extra = round((wait_until - data.time) / model.opt.timestep)
            for _ in range(extra):
                mj.mj_step(model, data)
                mj.mj_forward(model, data)
                trace.observe("check", model, data)
        result = trace.finish(model, data)
        with Path("logs/results.csv").open(encoding="utf-8", newline="") as stream:
            (row,) = csv.DictReader(stream)
        assert row == {k: str(v) for k, v in result.items()}
        final = json.loads(
            Path("logs/events.jsonl").read_text("utf-8").splitlines()[-1]
        )
        assert final["event"] == "judged" and final["outcome"] == result["outcome"]
        return result, final

    return run


@pytest.mark.parametrize("name", ["box", "support", "stored_6"])
def test_t03_one_drop_between_control_ticks_survives_recovery(samples, replay, name):
    bins, model, _, _, _ = samples
    area = bins.Workspace.from_model(model)

    def fall(i, data):
        if i == 8:
            pos = data.joint(name + "_free").qpos
            pos[0] = area.upper[0] + 0.1
            pos[2] = area.top - 0.001

    result, final = replay(fault=fall)
    assert result["outcome"] == "failure"
    assert final["fallen"] == [name]
    assert result["safety"] == "clear"


def test_t03_a_box_level_with_the_desk_has_not_fallen(samples, replay):
    # docs/requirements.md: it has fallen once its middle is below the desk top.
    top = samples[0].Workspace.from_model(samples[1]).top

    def lower(i, data):
        if i == 8:
            data.joint("support_free").qpos[2] = top

    result, final = replay(fault=lower)
    assert result["outcome"] == "success" and final["fallen"] == []


@pytest.mark.parametrize("fault", ["wall", "falling", "held"])
def test_i03_unsettled_even_if_motion_reports_completion(samples, replay, fault):
    bins, model, _, frames, spec = samples

    def disturb(i, data):
        if i != len(frames) - 1:
            return
        box = data.joint("box_free")
        if fault == "wall":
            # Balance the box on the rim instead of the selected floor.
            box.qpos[0] += model.geom("bin8_floor").size[0]
            box.qpos[2] += bins.RIM - bins.FLOOR
        elif fault == "falling":
            box.qpos[2] += bins.RIM
            box.qvel[2] = -1.0
        else:
            # Use a frame with both jaws still in contact.
            held = next(state for stage, state in frames if stage == "carry")
            end = data.time
            bins.mj.mj_setState(model, data, held, spec)
            data.time = end

    result, final = replay(fault=disturb)
    assert result["outcome"] == "failure" and result["reason"]
    assert final["fault_stage"] == "settle"


@pytest.mark.parametrize("missing", ["mid", "last"])
def test_i03_missing_step_is_indeterminate(samples, replay, missing):
    last = len(samples[3]) - 1
    result, _ = replay(omit=last if missing == "last" else last // 2)
    assert result["outcome"] == "indeterminate"
    assert result["safety"] == "unknown" and result["reason"] == "missing_samples"


def test_i03_a_height_that_is_no_number_is_indeterminate(replay):
    # The height alone tells whether a box has fallen.
    def lose(i, data):
        if i == 8:
            data.joint("box_free").qpos[2] = np.nan

    result, _ = replay(fault=lose)
    assert (result["outcome"], result["reason"]) == ("indeterminate", "missing_samples")


def test_i03_a_state_that_started_over_has_no_verdict(samples, tmp_path, monkeypatch):
    """MuJoCo resets a run, clock included, when a position is not a number."""
    bins, lost = samples[0], []
    monkeypatch.chdir(tmp_path)

    def lose(stage, model, data):
        if stage == "carry" and not lost:
            lost.append(data.time)
            data.joint("box_free").qpos[0] = np.nan

    _, data, metrics = bins.run(tower=True, occupied=(6,), log=True, sample=lose)
    assert metrics == {"unconfirmed": "missing_samples"}
    assert 0 < data.time < lost[0]
    with Path("logs/results.csv").open(encoding="utf-8", newline="") as stream:
        (row,) = csv.DictReader(stream)
    assert (row["outcome"], row["reason"]) == ("indeterminate", "missing_samples")


def test_i03_a_hold_one_sample_too_short_is_indeterminate(replay):
    # docs/requirements.md: the box rests for 0.5 s after the jaws have left it.
    result, _ = replay(until=-1)
    assert (result["outcome"], result["reason"]) == ("indeterminate", "missing_settle")
    assert result["safety"] == "clear"


@pytest.mark.parametrize("duration,expected", [(120, "success"), (120.1, "failure")])
def test_t04_includes_time_for_final_check(replay, duration, expected):
    result, final = replay(wait_until=duration)
    assert result["elapsed_s"] == duration
    assert result["outcome"] == expected
    kept = expected == "success"
    assert final["within_limit"] is kept
    assert final["fault_stage"] == ("" if kept else "check")


def test_i03_stop_before_pick_has_no_placement(samples, tmp_path, monkeypatch):
    bins = samples[0]
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="No empty bin"):
        bins.run(occupied=bins.BIN_IDS, out=tmp_path, log=True)
    summary = json.loads(Path("latest.json").read_text("utf-8"))
    assert summary["status"] == "STOP" and summary["stop_reason"] == "No empty bin"
    assert summary["result"] is None and summary["photos"]["settled"] is None
    assert not Path("logs/results.csv").exists()
