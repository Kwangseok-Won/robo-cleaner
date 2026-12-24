"""Distinguish yaw from a change of face on a free, gripped box."""

import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def air(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import air_turn

    return air_turn


def test_yaw_is_not_a_flip(air):
    yaw = np.diag([-1.0, -1.0, 1.0])
    assert air.tilt(yaw) == pytest.approx(0)
    with pytest.raises(RuntimeError, match="face"):
        air.check_face(yaw, 180)
    with pytest.raises(RuntimeError, match="face"):
        air.check_face(yaw, 90)
    # Another edge can be up while the top marker still points horizontally.
    with pytest.raises(RuntimeError, match="face"):
        air.check_face(np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]]), 90)


def test_reject_unknown_turn(air):
    with pytest.raises(ValueError):
        air.run(45)


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A rendering backend is needed",
)
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize("angle", [90, 180])
def test_gripped_turn(air, tag, angle):
    from pick_poc import JAWS, TIP, touching

    stages, tilts, normals, base = [], [], [], []

    def sample(model, data, phase):
        stages.append(phase)
        box, support = data.geom("box"), data.geom("support")
        tilts.append(air.tilt(box.xmat))
        normals.append(box.xmat[6:].copy())
        base.append(support.xpos.copy())
        if phase.startswith(("turn", "hold_")):
            assert touching(model, data, "box")[0] == JAWS
            assert touching(model, data, "support")[1] == {"desk"}
            low = box.xpos[2] - abs(box.xmat[6:]) @ model.geom("box").size
            high = support.xpos[2] + abs(support.xmat[6:]) @ model.geom("support").size
            assert low - high >= 0.020
            tip = data.site(TIP).xpos
            assert np.linalg.norm(tip[:2] - [0.0388, 0]) <= 0.3
            assert tip[2] >= 0.4

    model, data = air.run(angle, tag, on_step=sample)
    assert len(stages) * model.opt.timestep == pytest.approx(data.time)
    assert model.neq == 0 and model.nu == 6
    for joint in ("box_free", "support_free"):
        assert model.joint(joint).type[0] == mj.mjtJoint.mjJNT_FREE
    assert np.max(np.linalg.norm(np.array(base) - base[0], axis=1)) <= 0.005
    assert ("turn_180" in stages) == (angle == 180)
    assert max(tilts[: stages.index("turn_90")]) <= 5
    for step in range(90, angle + 1, 90):
        assert stages.index("lift") < stages.index(f"turn_{step}")
        hold = np.flatnonzero(np.array(stages) == f"hold_{step}")
        assert len(hold) >= 100 and np.all(np.diff(hold) == 1)
        axis = 1 if step == 90 else 2
        assert np.max(np.array(normals)[hold[-100:], axis]) <= -np.cos(np.deg2rad(5))
        np.testing.assert_allclose(np.array(tilts)[hold[-100:]], step, atol=5)
