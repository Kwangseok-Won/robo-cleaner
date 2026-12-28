"""I-01 and I-05. Correlate real exposures and verify camera-guided placement."""

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture
def experiment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import bin_recheck

    return bin_recheck


@pytest.mark.parametrize(
    "fault",
    ["stale", "episode_id", "time_s", "camera_time_s", "joint_time_s", "blind"],
)
def test_i01_second_capture_must_match(experiment, monkeypatch, fault):
    import bin_capture

    frames = []
    expose = bin_capture.expose

    def corrupt(*args, **kwargs):
        frame = expose(*args, **kwargs)
        frames.append(frame)
        if len(frames) == 1:
            return frame
        if fault == "stale":
            return frames[0]
        if fault == "blind":
            return replace(frame, rgb=np.zeros_like(frame.rgb))
        return replace(frame, **{fault: "other" if fault == "episode_id" else 1.0})

    def no_motion(*args, **kwargs):
        pytest.fail("A failed capture must not start motion")

    monkeypatch.setattr(bin_capture, "expose", corrupt)
    monkeypatch.setattr(mj, "mj_step", no_motion)
    result = experiment.run("apriltag", Path("photos"))
    assert len(frames) == 2 and frames[0].time_s == frames[1].time_s == 0
    assert result["status"] == "STOP" and result["result"] is None
    previous, failed = result["observations"]
    assert previous["target"] == 8 and failed["target"] is None
    assert failed["empty"] is None and not failed["bins"]
    assert failed["reason"] == result["stop_reason"]
    if fault != "blind":
        assert failed["photo"] is None
    lines = Path("logs/events.jsonl").read_text(encoding="utf-8").splitlines()
    events = list(map(json.loads, lines))
    assert [e["row"] for e in events] == [1, 10, 14, 22]
    assert all(e["episode_id"] == result["episode_id"] for e in events)
    assert all(e["bin_id"] is None and e["capture_seq"] == 2 for e in events[-2:])
    assert not Path("logs/results.csv").exists()


def test_i01_invalid_capture_cannot_start_a_pick(experiment, monkeypatch):
    import bin_capture

    expose = bin_capture.expose

    def wrong_sequence(*args, **kwargs):
        return replace(expose(*args, **kwargs), capture_seq=2)

    def no_pick(*args, **kwargs):
        pytest.fail("A stale image must not reach the planner")

    monkeypatch.setattr(bin_capture, "expose", wrong_sequence)
    monkeypatch.setattr(experiment.bins, "plan", no_pick)
    with pytest.raises(ValueError, match="capture"):
        experiment.bins.run(tower=True, log=True, out="photos")
    latest = json.loads(Path("photos/latest.json").read_text(encoding="utf-8"))
    assert latest["status"] == "STOP" and latest["result"] is None
    assert not any(latest["photos"].values())
    assert not Path("logs/results.csv").exists()


def confirm_from_above(bins, model, data, key):
    """I-05 only. Fold the empty arm after the trial so it cannot hide the tag."""
    import bin_capture
    from bin_motion import _check_contacts, check_result
    from pick_poc import PERIOD, TIP, Workspace, drive_stage

    standby = model.key("standby").ctrl
    area = Workspace.from_model(model)
    duration = bins.pick.CONFIG["wrist_place"]["unfold_s"]
    for _ in drive_stage(
        model, data, duration, standby, round(PERIOD / model.opt.timestep)
    ):
        mj.mj_forward(model, data)
        assert area.contains(data.site(TIP).xpos)
        _check_contacts(model, data, "settle", "bin8_floor", {"stored_6": "bin_floor"})
        check_result(model, data, 8)
    pick = bins.pick
    assert data.time <= pick.CONFIG["episode_limit_s"]
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
        rgb = bin_capture.read(renderer, data, key, 2)
    height = bins.FLOOR + bins.stack.HEIGHT
    camera, found = pick.calibrate_frame(
        rgb, "apriltag", (*bins.BIN_IDS, pick.BOX), height
    )
    side = pick.TASK["box_marker_m"]
    box, _ = pick.marker_pose(camera, found, pick.BOX, height, side, verify_height=True)
    rim, _ = pick.marker_pose(camera, found, 8, bins.RIM, side)
    center = rim + np.array([bins.OFFSET, 0])
    assert np.linalg.norm(box - center) <= bins.stack.STACK["center_max_m"]
    limit = pick.TASK["max_marker_error_m"]
    assert np.linalg.norm(box - data.geom("box").xpos[:2]) < limit
    assert np.linalg.norm(center - data.geom("bin8_floor").xpos[:2]) < limit


def test_i05_release_follows_the_moved_bin(experiment, monkeypatch):
    from pick_poc import TIP, touching

    bins = experiment.bins
    build = bins.build
    placements = []
    for shift in (0.0, -0.016):

        def fixture(*args, dx=shift, **kwargs):
            model = build(*args, **kwargs)
            model.body("bin8").pos[0] += dx
            return model

        commands = {}

        def sample(stage, model, data, commands=commands):
            if stage == "release":
                commands["goal"] = data.ctrl.copy()
            if stage == "lower":
                commands["tip"] = data.site(TIP).xpos.copy()

        monkeypatch.setattr(bins, "build", fixture)
        model, data, result = bins.run(
            tower=True, occupied=(6,), out="photos", log=True, sample=sample
        )
        assert result["target"] == 8 and result["empty"] == (7, 8)
        assert touching(model, data, "box")[1] == {"bin8_floor"}
        record = json.loads(Path("photos/latest.json").read_text(encoding="utf-8"))
        assert record["status"] == "PASS"
        assert record["photos"]["settled"]["sim_time_s"] == pytest.approx(data.time)
        # FK on a separate data object recovers the TCP of the actual command.
        command = mj.MjData(model)
        command.qpos[: model.nu] = commands["goal"]
        mj.mj_forward(model, command)
        placements.append(
            np.stack(
                [data.geom("bin8_floor").xpos, command.site(TIP).xpos, commands["tip"]]
            )
        )
        confirm_from_above(bins, model, data, record["episode_id"])

    delta, goal, measured = placements[1] - placements[0]
    assert np.linalg.norm(delta) >= 0.015
    assert np.linalg.norm(goal - delta) <= 0.005
    assert np.linalg.norm(measured - delta) <= 0.005
