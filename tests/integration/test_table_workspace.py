"""Verify the physical table and the closed R-05 limits on independent models."""

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_model, load_spec


@pytest.fixture
def workspace(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from pick_poc import check_workspace

    def measure(model):
        data = mj.MjData(model)
        mj.mj_forward(model, data)
        return check_workspace(model, data)

    return measure


@pytest.mark.parametrize(
    "scene", ["desk_v0", "pick_place", "stack_boxes", "roll_stack", "top_box"]
)
def test_am7_table_and_camera_heights(workspace, scene):
    model = load_model(ROOT / "scenes" / f"{scene}.xml")
    desk, floor = model.geom("desk"), model.geom("floor")
    np.testing.assert_allclose(2 * desk.size, [0.600, 1.000, 0.023])
    assert floor.pos[2] == pytest.approx(-0.320)
    assert desk.pos[2] + desk.size[2] - floor.pos[2] == pytest.approx(0.720)
    assert model.camera("top").pos[2] - floor.pos[2] == pytest.approx(1.370)
    area = workspace(model)
    np.testing.assert_allclose(area.lower, [-0.10, -0.50])
    np.testing.assert_allclose(area.upper, [0.50, 0.50])
    assert area.top == pytest.approx(0.40)
    assert area.contains([-0.10, 0, 0.40])
    assert not area.contains([-0.100001, 0, 0.40])
    assert area.contains([0.0388, 0.30, 0.40])
    assert not area.contains([0.0388, 0.300001, 0.40])
    assert not area.contains([0.0388, 0, 0.399999])
    assert not area.contains([0.0388, 0, np.inf])
    assert not area.contains([0.0388, np.nan, 0.40])


def test_shift_and_resize_without_changing_other_workspaces(workspace):
    original = workspace(load_model())
    spec = load_spec()
    desk = spec.geom("desk")
    # Put all four edges inside the radius so it cannot mask an incorrect bound.
    desk.pos[:] = [0.03, -0.02, 0.435]
    desk.size[:] = [0.15, 0.10, 0.015]
    small = workspace(spec.compile())
    np.testing.assert_allclose(small.lower, [-0.12, -0.12])
    np.testing.assert_allclose(small.upper, [0.18, 0.08])
    assert small.top == pytest.approx(0.45)
    assert not small.contains([0, 0, 0.449999])
    for axis, low, high in [(0, -0.12, 0.18), (1, -0.12, 0.08)]:
        point = [0, 0, 0.45]
        for edge, out in [(low, -1e-6), (high, 1e-6)]:
            point[axis] = edge
            assert small.contains(point)
            point[axis] += out
            assert not small.contains(point)
    assert original.contains([0.19, 0, 0.4])
    assert not original.contains([-0.11, 0, 0.4])


@pytest.mark.parametrize("shape", ["rotated", "sphere"])
def test_unsupported_table_geometry_is_rejected(workspace, shape):
    spec = load_spec()
    desk = spec.geom("desk")
    if shape == "rotated":
        desk.quat[:] = [np.cos(np.pi / 8), 0, 0, np.sin(np.pi / 8)]
    else:
        desk.type = mj.mjtGeom.mjGEOM_SPHERE
    with pytest.raises(ValueError):
        workspace(spec.compile())


def test_isolated_arm_rejects_goal_beyond_smaller_desk(workspace):
    from find_blocks import arm_model
    from pick_by_camera import READY
    from pick_poc import plan

    arm = arm_model(READY)
    goal = [0.07, -0.17]
    assert plan(arm, goal=goal, workspace=workspace(load_model()))

    # The same IK target is reachable, but the narrower table ends at y=-0.12.
    spec = load_spec()
    spec.geom("desk").size[1] = 0.12
    narrow = workspace(spec.compile())
    with pytest.raises(ValueError, match="Target outside workspace"):
        plan(arm, goal=goal, workspace=narrow)
