"""Separate rim identity, visual evidence of vacancy, and actual floor contact."""

import os
import sys

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
FLOORS = {6: "bin_floor", 7: "bin7_floor", 8: "bin8_floor"}


@pytest.fixture
def bins(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import multi_bin

    return multi_bin


def test_rim_ids_are_clear_of_the_openings(bins):
    model = bins.build("apriltag", (6, 7, 8), False, False)
    data = bins.start(model)
    for number, floor in FLOORS.items():
        label = data.geom(f"marker_{number}")
        center = data.geom(floor).xpos
        assert label.xpos[2] - center[2] == pytest.approx(0.0275, abs=0.001)
        offset = abs(label.xpos[:2] - center[:2])
        assert np.max(offset - model.geom(label.id).size[:2]) >= 0.055 - 1e-6


def test_wall_contact_identifies_the_bin(bins):
    from bin_motion import _check_contacts

    model = bins.build("apriltag", (6, 7), False, False)
    data = bins.start(model)
    # Penetrate the +x wall by 1 mm while staying 5 mm above the floor.
    pose = data.joint("box_free").qpos
    pose[:3] = data.body("bin7").xpos + np.array([0.026, 0, 0.030])
    pose[3:] = [1, 0, 0, 0]
    mj.mj_forward(model, data)
    with pytest.raises(RuntimeError, match="bin7"):
        _check_contacts(model, data, "lower", FLOORS[6], {})


def test_equidistant_bins_use_lower_id(bins):
    from pick_poc import default_workspace

    area = default_workspace()
    centers = {7: np.array([0.070, -0.170]), 6: np.array([0.070, 0.170])}
    seen = bins.Observation(np.array([0.165, 0]), np.pi / 3, centers, (7, 6))
    assert bins.plan(seen, 7, False, area)[0] == 7
    assert bins.plan(seen, None, False, area)[0] == 6


def test_only_auto_can_skip_unreachable_nearest_bin(bins):
    from pick_poc import default_workspace

    area = default_workspace()
    spot = np.array([0.165, -0.055])
    centers = {6: np.array([0.340, -0.133]), 7: np.array([0.070, 0.170])}
    assert np.linalg.norm(centers[6] - spot) < np.linalg.norm(centers[7] - spot)
    assert not area.contains([*centers[6], area.top])
    seen = bins.Observation(spot, np.pi / 3, centers, (6, 7))
    assert bins.plan(seen, None, False, area)[0] == 7
    with pytest.raises(ValueError, match="No reachable empty bin"):
        bins.plan(seen, 6, False, area)
    only_near = bins.Observation(spot, np.pi / 3, centers, (6,))
    with pytest.raises(ValueError, match="No reachable empty bin"):
        bins.plan(only_near, None, False, area)


@needs_camera
@pytest.mark.parametrize(
    "tag,count,tower,swap,occupied,target,expected",
    [
        ("apriltag", 2, False, True, (), None, 7),
        ("4x4", 3, True, False, (6,), None, 8),
        ("apriltag", 3, False, False, (6, 8), None, 7),
        ("4x4", 2, True, False, (), 7, 7),
    ],
)
def test_selected_floor(bins, tag, count, tower, swap, occupied, target, expected):
    from pick_poc import touching

    model, data, metrics = bins.run(
        tag=tag, count=count, tower=tower, swap=swap, occupied=occupied, target=target
    )
    assert model.neq == 0 and model.nu == 6
    assert metrics["target"] == expected
    # 5 mm is the limit. The plan knows how the jaws take the box along, so less is left
    assert metrics["min_gap_mm"] > 0 and metrics["max_error_mm"] < 2.5
    assert metrics["settle_steps"] * model.opt.timestep == pytest.approx(0.5)
    assert touching(model, data, "box")[1] == {FLOORS[expected]}
    for i in occupied:
        assert touching(model, data, f"stored_{i}")[1] == {FLOORS[i]}
    if tower:
        assert metrics["support_shift_mm"] <= 5
        assert touching(model, data, "support")[1] == {"desk"}


@needs_camera
def test_off_center_box_and_uncertain_floor(bins):
    from pick_poc import Workspace

    ids = (6, 7)
    model = bins.build("apriltag", ids, False, False, occupied=(6,))
    # Detector input must follow the photo even if the fixture moved.
    model.camera("top").pos[0] += 0.004
    model.body("bin7").pos[0] += 0.008
    model.geom("stored_6").rgba[:3] = 0.5
    data = bins.start(model)
    stored = model.geom("stored_6").bodyid[0]
    joint = model.joint(model.body(stored).jntadr[0])
    assert joint.type[0] == mj.mjtJoint.mjJNT_FREE
    floor = data.geom(FLOORS[6]).xpos
    data.joint(joint.id).qpos[:2] = floor[:2] + np.array([0.020, 0.025])
    mj.mj_forward(model, data)
    with mj.Renderer(model, 480, 640) as camera:
        camera.update_scene(data, camera="top")
        image = camera.render()
        # Move the same unmarked box to the other bin without changing IDs.
        data.joint(joint.id).qpos[:2] = data.geom(FLOORS[7]).xpos[:2]
        mj.mj_forward(model, data)
        camera.update_scene(data, camera="top")
        moved = camera.render()

    assert tuple(bins.sense(moved, "apriltag", ids, False).empty) == (6,)
    seen = bins.sense(image, "apriltag", ids, False)
    assert tuple(seen.empty) == (7,)
    area = Workspace.from_model(model)
    for i in ids:
        np.testing.assert_allclose(
            seen.bins[i], data.geom(FLOORS[i]).xpos[:2], atol=0.002
        )
    for target, reason in ((6, "occupied or obscured"), (8, "Unknown destination")):
        with pytest.raises(ValueError, match=reason):
            bins.plan(seen, target, False, area)
    assert bins.plan(seen, None, False, area)[0] == 7

    # Hide the remaining floor without affecting the rim marker or any box.
    cam = data.camera("top")
    delta = data.geom(FLOORS[7]).xpos - cam.xpos
    focal = 240 / np.tan(np.deg2rad(model.camera("top").fovy[0] / 2))
    x, y = np.rint([320, 240] + focal * delta[:2] * [1, -1] / -delta[2]).astype(int)
    image[y - 25 : y + 25, x - 25 : x + 25] = 128
    hidden = bins.sense(image, "apriltag", ids, False)
    assert not hidden.empty
    with pytest.raises(ValueError, match="No empty bin"):
        bins.plan(hidden, None, False, area)


@needs_camera
def test_all_full_and_corrupt_ids(bins):
    from find_blocks import TAGS, find_markers
    from pick_poc import Workspace

    ids = (6, 7)
    model = bins.build("4x4", ids, False, True, occupied=ids)
    data = bins.start(model)
    with mj.Renderer(model, 480, 640) as camera:
        camera.update_scene(data, camera="top")
        image = camera.render()
    full = bins.sense(image, "4x4", ids, False)
    assert set(full.bins) == set(ids) and not full.empty
    with pytest.raises(ValueError, match="No empty bin"):
        bins.plan(full, None, False, Workspace.from_model(model))
    found = find_markers(image, TAGS["4x4"], unique=True)
    missing = image.copy()
    cv2.fillConvexPoly(missing, found[7].round().astype(np.int32), (255, 255, 255))
    with pytest.raises(ValueError):
        bins.sense(missing, "4x4", ids, False)

    words = cv2.aruco.getPredefinedDictionary(TAGS["4x4"])
    image[:90, :90] = 255
    image[10:80, 10:80] = cv2.aruco.generateImageMarker(words, 6, 70)[:, :, None]
    with pytest.raises(ValueError, match="Duplicate"):
        bins.sense(image, "4x4", ids, False)
