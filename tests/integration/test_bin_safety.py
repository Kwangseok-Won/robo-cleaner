"""I-02, T-05 and T-06. Exercise the motion guard with real SO-101 trajectories."""

import csv
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture
def bins(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import multi_bin

    return multi_bin


@pytest.fixture
def tower(bins):
    """Obtain the plan from the camera before injecting a fault."""
    ids = bins.BIN_IDS
    model = bins.build("apriltag", ids, True, False, occupied=(6,))
    data = bins.start(model)
    with mj.Renderer(model, bins.pick.HEIGHT, bins.pick.WIDTH) as camera:
        camera.update_scene(data, camera="top")
        picture = camera.render()
    seen = bins.sense(picture, "apriltag", ids, True)
    target, moves = bins.plan(seen, None, True, bins.Workspace.from_model(model))
    return model, data, moves, ids, target, True


def logs():
    events = [
        json.loads(line)
        for line in Path("logs/events.jsonl").read_text("utf-8").splitlines()
    ]
    with Path("logs/results.csv").open(encoding="utf-8", newline="") as stream:
        (result,) = csv.DictReader(stream)
    return events, result


def with_open_jaws(moves):
    """Simulate the close command being ignored, without moving either box."""
    opened = next(q for stage, _, q in moves if stage == "descend")
    return [
        (stage, duration, opened if stage in ("close", "hold") else q)
        for stage, duration, q in moves
    ]


@needs_camera
@pytest.mark.parametrize("failures", [1, 2])
def test_t05_empty_grasp_retries_once_after_a_fresh_scan(bins, failures):
    from pick_poc import TIP

    calls, samples, tips = [], [], []

    def miss(moves):
        calls.append(1)
        return moves if len(calls) > failures else with_open_jaws(moves)

    def sample(stage, model, data):
        tips.append(data.site(TIP).xpos.copy())
        samples.append(round(data.time / model.opt.timestep))

    options = {
        "tower": True,
        "occupied": (6,),
        "log": True,
        "change_moves": miss,
        "sample": sample,
    }
    if failures == 1:
        _, _, metrics = bins.run(**options)
        assert metrics["target"] == 8
    else:
        with pytest.raises(bins.MotionError, match="empty_grasp"):
            bins.run(**options)
    events, result = logs()
    assert len(calls) == 2
    assert samples == list(range(len(samples)))
    assert len(samples) == 1 + round(float(result["elapsed_s"]) / 0.005)
    for x, y, z in tips:
        assert -0.10 <= x <= 0.50 and -0.50 <= y <= 0.50 and z >= 0.40
        assert np.hypot(x - 0.0388, y) <= 0.30
    assert [e["attempt"] for e in events if e["stage"] == "close"] == [1, 2]
    retries = [e for e in events if e["stage"] == "retry" and e["event"] == "started"]
    assert [e["reason"] for e in retries] == ["empty_grasp"] * failures
    assert [e["attempt"] for e in retries] == list(range(1, failures + 1))
    assert {e["episode_id"] for e in events} == {result["episode_id"]}
    assert {e["bin_id"] for e in events if e["stage"] == "close"} == {8}
    assert [e["capture_seq"] for e in events if e["stage"] == "close"] == [1, 2]
    looks = [(e["capture_seq"], e["stage"], e["event"]) for e in events if "empty" in e]
    chosen = [(1, "SELECT", "selected"), (2, "SELECT", "selected")]
    assert looks == chosen + [(3, "CHECK", "checked")] * (failures - 1)
    assert result["safety"] == "clear"
    assert result["outcome"] == ("success" if failures == 1 else "failure")
    assert result["reason"] == ("" if failures == 1 else "empty_grasp")
    assert events[-1]["attempt"] == 2


@needs_camera
def test_t05_no_second_try_without_a_usable_photograph(bins):
    """The first grasp misses the box, and the second photograph is black."""
    photos = []

    def spoil(image):
        photos.append(image)
        return image if len(photos) == 1 else np.zeros_like(image)

    options = {"change_moves": with_open_jaws, "spoil": spoil, "log": True}
    with pytest.raises(bins.MotionError, match="Missing marker IDs"):
        bins.run(tower=True, occupied=(6,), **options)
    events, result = logs()
    (rejected,) = [e for e in events if e["event"] == "rejected"]
    assert (rejected["stage"], rejected["capture_seq"]) == ("SELECT", 2)
    assert rejected["empty"] is None and rejected["reason"] == result["reason"]
    assert result["outcome"] == "failure"
    assert [e["attempt"] for e in events if e["stage"] == "close"] == [1]


def test_t06_closed_limits_and_rejected_rear_target(bins):
    from pick_poc import PAN, RADIUS, waypoint

    m = bins.build("apriltag", (6, 7), False, False)
    area = bins.Workspace.from_model(m)
    assert area.contains([-0.10, 0, 0.40])
    assert area.contains([PAN[0], RADIUS, area.top])
    arm = bins.pick.arm_model(bins.pick.READY)
    for point in (
        [-0.20, 0, 0.40],
        [-0.1001, 0, 0.40],
        [PAN[0], RADIUS + 0.0001, area.top],
        [*PAN, area.top - 0.0001],
    ):
        with pytest.raises(ValueError, match="outside workspace"):
            waypoint(arm, point, 0, 0, workspace=area)


@needs_camera
def test_t06_unsafe_later_goal_prevents_first_motion(bins, tower):
    model, data, moves, *_ = tower
    initial = data.ctrl.copy()
    # All six limits permit zero angles, but this tip is beyond 300 mm.
    moves[-1] = ("settle", moves[-1][1], np.zeros(model.nu))
    with pytest.raises(bins.MotionError, match="out_of_bounds"):
        bins.trial(*tower)
    assert data.time == 0
    np.testing.assert_array_equal(data.ctrl, initial)


@needs_camera
@pytest.mark.parametrize("reason", ["canceled", "command_timeout"])
def test_i02_stop_holds_current_gripper_and_pose(bins, tower, reason):
    from bin_guard import MotionGuard

    clock = [0.0]
    deadline = load_config()["safety"]["stop_after_s"]
    goal = uuid4()
    guard = MotionGuard(deadline, goal_id=goal, clock=lambda: clock[0])
    assert not guard.cancel(uuid4())
    stopped = []

    def interrupt(stage, model, data):
        if stage != "carry" or stopped:
            return
        stopped.append((data.time, data.qpos.copy(), data.ctrl.copy()))
        if reason == "canceled":
            assert guard.cancel(goal)
        else:
            # Replaying state messages must not reset the wall-clock watchdog.
            period = load_config()["io"]["resend_period_s"]
            while clock[0] + period < deadline:
                clock[0] += period
                guard.check()
            clock[0] = deadline

    with pytest.raises(bins.MotionError, match=reason):
        bins.trial(*tower, observe=interrupt, guard=guard)
    ((time, pose, control),) = stopped
    data = tower[1]
    assert data.time == time
    np.testing.assert_array_equal(data.ctrl, control)
    np.testing.assert_array_equal(data.qpos, pose)
    with pytest.raises(bins.MotionError, match=reason):
        guard.progress()


@needs_camera
def test_i02_boundary_has_priority_over_lost_grip(bins, tower):
    from compare_episodes import early_release
    from pick_poc import JAWS, TIP, touching

    model, data, moves, *rest = tower
    seen = []

    def cross_boundary(stage, model, data):
        if stage == "carry" and not touching(model, data, "box")[0] >= JAWS:
            # Inject both faults into a single observation.
            seen.append(stage)
            data.site(TIP).xpos[0] = -0.20

    with pytest.raises(bins.MotionError, match="out_of_bounds"):
        bins.trial(model, data, early_release(moves), *rest, observe=cross_boundary)
    assert seen == ["carry"]


@needs_camera
def test_unreadable_grip_never_retries(bins, tower):
    def lose_signal(stage, model, data):
        if stage == "hold":
            data.actuator_force[-1] = np.nan

    def forbidden(attempt):
        pytest.fail("An unknown grip must not trigger a retry")

    with pytest.raises(bins.MotionError, match="holding_unknown"):
        bins.trial(*tower, observe=lose_signal, replan=forbidden)


@needs_camera
def test_no_extra_step_when_motion_is_pending_at_the_deadline(bins, tower):
    model, data, *_ = tower
    deadline = load_config()["episode_limit_s"]
    data.time = deadline - model.opt.timestep
    with pytest.raises(bins.MotionError, match="Episode timeout"):
        bins.trial(*tower)
    assert data.time == pytest.approx(deadline)
