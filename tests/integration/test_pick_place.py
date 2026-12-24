"""Single-box experiment: independent camera and actuator checks."""

import os
import sys

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def experiment(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import pick_place

    return pick_place


def test_one_unconstrained_box(experiment):
    model = experiment.make_model("apriltag")
    assert model.nq == 6 + 7
    assert model.neq == 0
    assert model.body("box").mass[0] == pytest.approx(0.1)
    np.testing.assert_allclose(model.geom("box").size * 2, [0.060, 0.040, 0.040])
    np.testing.assert_allclose(model.geom("bin_floor").size[:2] * 2, 0.110)


def test_missing_and_duplicate_ids_stop(experiment):
    image = np.full((480, 640, 3), 255, np.uint8)
    with pytest.raises(ValueError, match="Missing"):
        experiment.locate(image, "apriltag")
    words = cv2.aruco.getPredefinedDictionary(experiment.TAGS["apriltag"])
    marker = cv2.aruco.generateImageMarker(words, 5, 80)
    for col in (100, 300):
        image[50:130, col : col + 80] = marker[:, :, None]
    with pytest.raises(ValueError, match="Duplicate"):
        experiment.locate(image, "apriltag")


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
def test_monocular_pick(experiment, tag):
    model = experiment.make_model(tag)
    # Move both objects and the camera independently of any controller input.
    model.body("bin").pos[0] += 0.005
    model.camera("top").pos[1] += 0.010
    model.geom("box").rgba[:3] = 0.5
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    data.joint("box_free").qpos[0] += 0.008
    heading = np.deg2rad(55)
    data.joint("box_free").qpos[3:] = [np.cos(heading / 2), 0, 0, np.sin(heading / 2)]
    mj.mj_forward(model, data)
    with mj.Renderer(model, 480, 640) as renderer:
        renderer.update_scene(data, camera="top")
        image = renderer.render()
    spot, yaw, goal = experiment.locate(image, tag)
    np.testing.assert_allclose(spot, data.geom("box").xpos[:2], atol=0.002)
    np.testing.assert_allclose(goal, data.body("bin").xpos[:2], atol=0.002)
    assert abs(np.sin(yaw - heading)) < 0.05
    experiment.move(model, data, (spot, yaw, goal))
    assert data.time <= 120.0
    assert np.linalg.norm(data.geom("box").xpos[:2] - goal) < 0.01


def test_reject_inconsistent_layout(experiment, monkeypatch):
    # Perfect pinhole projection at known height, with one corrupted observation.
    e = experiment
    camera = np.diag([1.0, -1.0, -1.0, 1.0])
    camera[:3, 3] = [0.12, 0, 1.05]

    def project(xy, side, height):
        points = np.column_stack((xy + e.SQUARE * side, [height + e.PAPER] * 4))
        return e.in_picture(camera, points)

    corners = {
        i: project(xy, 0.05, 0.4) for i, xy in enumerate(e.TASK["desk_xy_m"], start=1)
    }
    corners[5] = project([0.165, -0.055], 0.03, 0.44)
    corners[6] = project([0.070, -0.170], 0.05, 0.405)
    monkeypatch.setattr(e, "find_markers", lambda *a, **kw: corners)
    image = np.zeros((480, 640, 3), np.uint8)
    e.locate(image, "apriltag")
    corners[1] += 10
    with pytest.raises(ValueError, match="desk"):
        e.locate(image, "apriltag")
    corners[1] -= 10
    corners[5] = project([0.165, -0.055], 0.05, 0.44)
    with pytest.raises(ValueError, match="marker 5"):
        e.locate(image, "apriltag")
    corners[5] = project([0.070, -0.170], 0.03, 0.44)
    with pytest.raises(ValueError, match="too close"):
        e.locate(image, "apriltag")
