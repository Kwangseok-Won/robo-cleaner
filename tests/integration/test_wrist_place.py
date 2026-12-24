"""A box must turn in the grasp before transport, with the top face still up."""

import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)


@pytest.fixture
def wrist(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import wrist_place

    return wrist_place


def test_refuse_invalid_tasks(wrist):
    for goal, angle in (("shelf", -90), ("home", 0), ("bin", -360)):
        with pytest.raises(ValueError):
            wrist.run(goal, angle)
    with pytest.raises(ValueError):
        wrist.run("stack", -90, undo=True)


def test_stack_refuses_wrong_support_axis(wrist):
    source = np.array([0.165, -0.055])
    goal = np.array([0.070, -0.170])
    # A quarter turn from +Y needs a support along X.
    with pytest.raises(ValueError, match="Support axis"):
        wrist.plan("stack", -90, (source, np.pi / 2, goal, np.pi / 2))


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize(
    "goal, angle, undo",
    [
        ("home", -90, False),
        ("home", -180, False),
        ("home", -90, True),
        ("home", -180, True),
        ("bin", -30, False),
        ("bin", -45, False),
        ("bin", -60, False),
        ("bin", -90, False),
        ("bin", -180, False),
        ("stack", -90, False),
        ("stack", -180, False),
    ],
)
def test_turn_before_carry(wrist, goal, angle, tag, undo):
    from pick_poc import JAWS, touching

    history = []
    stages = []
    angles = []
    positions = []
    joints = []

    def sample(model, data, stage):
        upper = data.geom("box")
        angles.append(np.arctan2(upper.xmat[3], upper.xmat[0]))
        positions.append(upper.xpos.copy())
        joints.append(data.joint("wrist_roll").qpos[0])
        stages.append(stage)
        if stage in ("lift", "turn", "dwell", "undo", "center", "carry", "lower"):
            assert touching(model, data, "box")[0] >= JAWS
        if stage in ("turn", "dwell", "undo"):
            assert np.linalg.norm(positions[-1][:2] - positions[0][:2]) <= 0.020
            bottom = upper.xpos[2] - abs(upper.xmat[6:]) @ model.geom("box").size
            assert bottom > 0.420
            assert upper.xmat[8] > np.cos(np.deg2rad(5))
        if stage == "settle":
            assert upper.xmat[8] > np.cos(np.deg2rad(5))
            bodies, geoms = touching(model, data, "box")
            assert not bodies & JAWS
            assert {"home": "desk", "bin": "bin_floor", "stack": "support"}[
                goal
            ] in geoms
            history.append(upper.xpos.copy())

    model, data = wrist.run(goal, angle, tag, on_step=sample, undo=undo)
    assert model.neq == 0 and model.nu == 6
    assert model.joint("box_free").type[0] == mj.mjtJoint.mjJNT_FREE
    assert len(history) * model.opt.timestep >= 0.5
    assert stages.index("lift") < stages.index("turn") < stages.index("lower")
    after = stages.index("undo" if undo else "center" if goal == "home" else "carry")
    rotation = np.rad2deg(np.unwrap(angles) - angles[0])
    lifted = stages.index("turn") - 1
    assert abs(rotation[lifted]) <= 5
    assert rotation[after - 1] - rotation[lifted] == pytest.approx(angle, abs=5)
    assert rotation[after - 1] == pytest.approx(angle, abs=5)
    joint_turn = joints[after - 1] - joints[lifted]
    assert np.rad2deg(joint_turn) == pytest.approx(angle, abs=5)
    assert np.linalg.norm(positions[after - 1][:2] - positions[0][:2]) < 0.015
    expected = 0 if undo else angle
    np.testing.assert_allclose(rotation[-len(history) :], expected, atol=5)
    destination = (
        positions[0]
        if goal == "home"
        else data.geom("support" if goal == "stack" else "bin_floor").xpos
    )
    error = np.linalg.norm(np.asarray(history)[:, :2] - destination[:2], axis=1)
    assert np.max(error) <= 0.005
