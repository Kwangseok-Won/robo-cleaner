"""Lift only the upper box. Check the entire trajectory and both free bodies."""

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
def tower(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import top_box

    return top_box


def test_reject_invalid_choices(tower):
    for destination, angle in (("stack", 0), ("home", 45)):
        with pytest.raises(ValueError):
            tower.run(destination, angle)


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
def test_recognize_tier_from_the_image(tower, tag):
    model = tower.make_model("bin", tag)
    model.camera("top").pos[1] += 0.010
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    for name in ("box_free", "support_free"):
        data.joint(name).qpos[0] += 0.006
    with mj.Renderer(model, 480, 640) as camera:

        def image():
            mj.mj_forward(model, data)
            camera.update_scene(data, camera="top")
            return camera.render()

        spot, yaw, goal = tower.locate(image(), "bin", tag)
        np.testing.assert_allclose(spot, data.geom("box").xpos[:2], atol=0.002)
        np.testing.assert_allclose(goal, data.body("bin").xpos[:2], atol=0.002)
        assert yaw == pytest.approx(np.pi / 2, abs=0.05)
        # A marker one tier higher must also fail before motion begins.
        data.joint("box_free").qpos[2] += 0.04
        with pytest.raises(ValueError, match="Ambiguous box height"):
            tower.locate(image(), "bin", tag)
        data.joint("box_free").qpos[2] -= 0.04
        # A single box with the same marker on the table must not trigger a pick.
        data.joint("support_free").qpos[1] += 0.12
        data.joint("box_free").qpos[0] = 0.175
        data.joint("box_free").qpos[2] -= 0.04
        with pytest.raises(ValueError, match="Ambiguous box height"):
            tower.locate(image(), "bin", tag)
        with pytest.raises(ValueError, match="Missing"):
            tower.locate(np.zeros((480, 640, 3), np.uint8), "bin", tag)


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize("destination", ["home", "desk", "bin"])
@pytest.mark.parametrize("angle", [0, -90])
def test_lift_top_only(tower, tag, destination, angle):
    from pick_poc import JAWS, touching

    stages, positions, yaws, wrists, supports = [], [], [], [], []

    def sample(model, data, stage):
        box = data.geom("box")
        support = data.geom("support")
        positions.append(box.xpos.copy())
        supports.append(support.xpos.copy())
        yaws.append(np.arctan2(box.xmat[3], box.xmat[0]))
        wrists.append(data.joint("wrist_roll").qpos[0])
        stages.append(stage)
        assert not touching(model, data, "support")[0] & JAWS
        bodies, geoms = touching(model, data, "box")
        if stage in ("lift", "turn", "dwell", "center", "carry", "lower"):
            assert bodies >= JAWS
        if stage in ("turn", "dwell", "carry"):
            bottom = box.xpos[2] - abs(box.xmat[6:]) @ model.geom("box").size
            top = support.xpos[2] + abs(support.xmat[6:]) @ model.geom("support").size
            assert bottom > top
        if stage == "settle":
            assert {"home": "support", "bin": "bin_floor", "desk": "desk"}[
                destination
            ] in geoms
            assert "desk" in touching(model, data, "support")[1]
            assert not bodies & JAWS
            assert box.xmat[8] > np.cos(np.deg2rad(5))

    model, data = tower.run(destination, angle, tag, on_step=sample)
    assert model.neq == 0 and model.nu == 6
    for name in ("box_free", "support_free"):
        assert model.joint(name).type[0] == mj.mjtJoint.mjJNT_FREE
    assert stages.count("settle") * model.opt.timestep >= 0.5
    assert len(stages) * model.opt.timestep == pytest.approx(data.time)
    assert np.max(np.linalg.norm(np.array(supports) - supports[0], axis=1)) < 0.005
    assert ("carry" in stages) == (destination != "home")
    assert ("turn" in stages) == bool(angle)
    lifted = len(stages) - 1 - stages[::-1].index("lift")
    assert positions[lifted][2] - positions[0][2] >= 0.020
    assert np.linalg.norm(positions[lifted][:2] - positions[0][:2]) <= 0.005
    changes = np.rad2deg(np.unwrap(yaws) - yaws[0])
    assert np.max(np.abs(changes[: lifted + 1])) <= 5
    if angle:
        end = len(stages) - 1 - stages[::-1].index("dwell")
        assert lifted < stages.index("turn") < end < stages.index("lower")
        assert changes[end] == pytest.approx(angle, abs=5)
        assert np.rad2deg(wrists[end] - wrists[lifted]) == pytest.approx(angle, abs=5)
    stable = stages.index("settle")
    np.testing.assert_allclose(changes[stable:], angle, atol=5)
    goal = positions[0] if destination == "home" else data.geom("marker_6").xpos
    offset = np.array(positions[stable:])[:, :2] - goal[:2]
    assert np.max(np.linalg.norm(offset, axis=1)) <= 0.005


@pytest.mark.parametrize("angle", [0, -90])
def test_reject_twisted_support(tower, angle):
    """A shifted support heading can hide behind a correct upper-box yaw."""
    model = tower.make_model("home", "apriltag")
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    origin = data.joint("box_free").qpos[:2].copy()
    for name, yaw in (("box_free", 90 + angle), ("support_free", 110)):
        half = np.deg2rad(yaw / 2)
        data.joint(name).qpos[3:] = [np.cos(half), 0, 0, np.sin(half)]
    mj.mj_step(model, data, nstep=200)
    mj.mj_forward(model, data)
    with pytest.raises(RuntimeError, match="aligned"):
        tower.final_offset(model, data, "home", origin, angle)
