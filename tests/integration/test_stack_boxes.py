"""Two identical, free boxes: read the tags and verify a load-bearing stack."""

import os
import sys

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)


@pytest.fixture
def experiment(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import stack_boxes

    return stack_boxes


def test_two_identical_free_boxes(experiment):
    model = experiment.make_model("apriltag")
    assert model.nq == 6 + 2 * 7
    assert model.neq == 0
    for name in ("box", "support"):
        assert model.joint(f"{name}_free").type[0] == mj.mjtJoint.mjJNT_FREE
        assert model.body(name).mass[0] == pytest.approx(0.100)
        np.testing.assert_allclose(model.geom(name).size * 2, [0.060, 0.040, 0.040])
    np.testing.assert_array_equal(model.geom("box").rgba, model.geom("support").rgba)


def test_missing_and_duplicate_markers_stop(experiment):
    image = np.full((480, 640, 3), 255, np.uint8)
    with pytest.raises(ValueError, match="Missing"):
        experiment.locate(image, "apriltag")
    words = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    marker = cv2.aruco.generateImageMarker(words, 6, 80)
    for col in (100, 300):
        image[50:130, col : col + 80] = marker[:, :, None]
    with pytest.raises(ValueError, match="Duplicate"):
        experiment.locate(image, "apriltag")


def standby(model):
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    return data


def photo(model, data):
    with mj.Renderer(model, 480, 640) as renderer:
        renderer.update_scene(data, camera="top")
        return renderer.render()


@needs_camera
def test_support_pose_from_moved_camera(experiment):
    model = experiment.make_model("apriltag")
    model.camera("top").pos[1] += 0.010
    data = standby(model)
    support = data.joint("support_free").qpos
    support[:2] += [0.012, 0.006]
    angle = np.deg2rad(20)
    support[3:] = [np.cos(angle / 2), 0, 0, np.sin(angle / 2)]
    mj.mj_forward(model, data)
    observation = experiment.locate(photo(model, data), "apriltag")
    _, _, goal, yaw = observation
    np.testing.assert_allclose(goal, support[:2], atol=0.002)
    assert abs(np.sin(yaw - angle)) < np.sin(np.deg2rad(3))
    experiment.move(model, data, observation)
    np.testing.assert_allclose(data.geom("box").xpos[:2], goal, atol=0.005)


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
def test_stack_after_release(experiment, tag):
    from pick_poc import JAWS, touching

    model = experiment.make_model(tag)
    data = standby(model)
    box, support = data.geom("box"), data.geom("support")
    initial = support.xpos[:2].copy()
    assert np.linalg.norm(box.xpos[:2] - initial) > 0.060
    observation = experiment.locate(photo(model, data), tag)
    np.testing.assert_allclose(observation[0], box.xpos[:2], atol=0.002)
    experiment.move(model, data, observation)
    assert 0 < data.time <= 120

    # Keep checking for another half second with the last command held.
    for sample in range(11):
        if sample:
            mj.mj_step(model, data, nstep=round(0.05 / model.opt.timestep))
            mj.mj_forward(model, data)
        bodies, geoms = touching(model, data, "box")
        assert "support" in geoms and not bodies & JAWS
        assert "desk" in touching(model, data, "support")[1]
        assert np.linalg.norm(support.xpos[:2] - initial) <= 0.005
        assert np.linalg.norm(box.xpos[:2] - support.xpos[:2]) <= 0.005
        assert box.xpos[2] - support.xpos[2] == pytest.approx(0.040, abs=0.001)
        axes = [geom.xmat.reshape(3, 3)[:, 0] for geom in (box, support)]
        assert abs(axes[0] @ axes[1]) >= np.cos(np.deg2rad(5))
        assert min(box.xmat[8], support.xmat[8]) >= np.cos(np.deg2rad(5))
