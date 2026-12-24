"""Check face selection and stability independently of the motion planner."""

import csv
import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def experiment(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import roll_stack

    return roll_stack


def test_reject_intermediate_angle(experiment):
    with pytest.raises(ValueError):
        experiment.run(45)


def test_roll_starts_with_two_free_boxes(experiment):
    model = experiment.make_model("apriltag")
    assert model.nu == 6
    assert model.neq == 0
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    for name in ("box", "support"):
        assert model.joint(f"{name}_free").type[0] == mj.mjtJoint.mjJNT_FREE
        assert model.body(name).mass[0] == pytest.approx(0.100)
        np.testing.assert_allclose(model.geom(name).size * 2, [0.060, 0.040, 0.040])
        assert data.geom(name).xmat[8] == pytest.approx(1.0)
    np.testing.assert_array_equal(model.geom("box").rgba, model.geom("support").rgba)
    for angle in (90, 180):
        with pytest.raises(RuntimeError):
            experiment.check_pose(model, data, angle)


needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)


@needs_camera
def test_unrolled_box_does_not_show_target_marker(experiment):
    import stack_boxes

    model = experiment.make_model("apriltag")
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    with mj.Renderer(model, 480, 640) as renderer:
        renderer.update_scene(data, camera="top")
        image = renderer.render()
    stack_boxes.locate(image, "apriltag", box_id=5)
    for marker in (7, 8):
        with pytest.raises(ValueError, match=f"Missing.*{marker}"):
            stack_boxes.locate(image, "apriltag", box_id=marker)


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize("angle", [90, 180])
def test_target_face_on_free_stack(experiment, angle, tag):
    from pick_poc import JAWS, touching

    phases = []

    def observe(model, data, stage):
        if not phases or phases[-1] != stage:
            phases.append(stage)

    model, data = experiment.run(angle, tag=tag, on_step=observe)
    assert phases.count("unfold") <= 1
    assert "fold" not in phases
    assert 0 < data.time <= 120
    upper, lower = data.geom("box"), data.geom("support")
    start = model.joint("support_free").qposadr[0]
    initial = model.key("standby").qpos[start : start + 2]
    # A stable stack with the wrong face up must fail.
    experiment.check_pose(model, data, angle)
    with pytest.raises(RuntimeError):
        experiment.check_pose(model, data, 180 if angle == 90 else 90)

    # Keep the last servo commands unchanged for a further half second.
    limit = np.cos(np.deg2rad(5))
    for sample in range(1 + round(0.5 / model.opt.timestep)):
        if sample:
            mj.mj_step(model, data)
            mj.mj_forward(model, data)
        a, b = (geom.xmat.reshape(3, 3) for geom in (upper, lower))
        # Local +Y faces up after a quarter turn, local -Z after a half turn.
        assert (a[2, 1] if angle == 90 else -a[2, 2]) >= limit
        assert b[2, 2] >= limit
        assert abs(a[:, 0] @ b[:, 0]) >= limit
        assert np.linalg.norm(lower.xpos[:2] - initial) <= 0.005
        assert np.linalg.norm(upper.xpos[:2] - lower.xpos[:2]) <= 0.005
        assert upper.xpos[2] - lower.xpos[2] == pytest.approx(0.040, abs=0.001)
        for name, base in (("box", "support"), ("support", "desk")):
            bodies, geoms = touching(model, data, name)
            assert base in geoms
            assert not bodies & JAWS


@needs_camera
def test_hold_probes_never_pause_the_real_episode(experiment, tmp_path):
    _, normal = experiment.run(180)
    _, sampled = experiment.run(180, out=tmp_path, probe_hold=True)
    assert sampled.time == normal.time
    np.testing.assert_allclose(sampled.qpos, normal.qpos, atol=1e-9)
    with (tmp_path / "hold.csv").open(encoding="utf-8") as stream:
        samples = {int(r["target_deg"]): r for r in csv.DictReader(stream)}
    assert list(samples) == [15, 30, 45, 60, 75, 105, 120, 135, 150, 165]
    for angle in (45, 135):
        assert float(samples[angle]["peak_error_deg"]) < 5
        assert int(samples[angle]["final_jaws"]) > 0
    for angle in (75, 165):
        assert float(samples[angle]["peak_error_deg"]) > 5
        assert float(samples[angle]["final_deg"]) == pytest.approx(angle + 15, abs=1)
        assert int(samples[angle]["final_jaws"]) == 0


@needs_camera
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize("angle", [90, 180])
def test_roll_back_to_start(experiment, angle, tag, tmp_path):
    import cv2
    import stack_boxes
    from pick_poc import JAWS, TIP, in_workspace, touching

    phases = []
    scans = []
    contacts = []

    def observe(model, data, stage):
        assert in_workspace(data.site(TIP).xpos)
        assert (
            np.linalg.norm(data.geom("support").xpos[:2] - origin(model, "support"))
            <= 0.005
        )
        if not phases or phases[-1] != stage:
            phases.append(stage)
            if stage == "touch":
                contacts.append(False)
            if stage == "scan":
                scans.append(None)
        if stage in ("touch", "push", "roll"):
            contacts[-1] |= bool(touching(model, data, "box")[0] & JAWS)
        if stage == "scan":
            scans[-1] = data.geom("box").xmat[6:].copy()

    def origin(model, name):
        start = model.joint(f"{name}_free").qposadr[0]
        return model.key("standby").qpos[start : start + 2]

    model, data = experiment.run(
        angle, tag=tag, out=tmp_path, on_step=observe, return_to_start=True
    )
    assert 0 < data.time <= 120
    assert phases.count("unfold") <= 1
    assert "fold" not in phases
    side, bottom, top = np.eye(3)[1], -np.eye(3)[2], np.eye(3)[2]
    expected = [side, top] if angle == 90 else [side, bottom, side, top]
    markers = [("top_0", 5), ("top_90", 7)]
    if angle == 180:
        markers.extend([("top_180", 8), ("back_90", 7)])
    markers.append(("back_0", 5))
    for name, marker in markers:
        image = cv2.imread(str(tmp_path / f"{name}.png"))
        stack_boxes.locate(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), tag, box_id=marker)
    assert contacts == [True] * len(expected)
    assert len(scans) == len(expected)
    limit = np.cos(np.deg2rad(5))
    for normal, face in zip(scans, expected, strict=True):
        assert normal @ face >= limit

    for _ in range(round(0.5 / model.opt.timestep)):
        mj.mj_step(model, data)
        mj.mj_forward(model, data)
        for name in ("box", "support"):
            geom = data.geom(name)
            assert np.linalg.norm(geom.xpos[:2] - origin(model, name)) <= 0.005
            assert geom.xpos[2] == pytest.approx(0.42, abs=0.001)
            assert (np.trace(geom.xmat.reshape(3, 3)) - 1) / 2 >= limit
            bodies, geoms = touching(model, data, name)
            assert "desk" in geoms
            assert not bodies & JAWS

    # A level upper face cannot mask a wrong location or rotation about z.
    center = data.geom("box").xpos.copy()
    offset = center + np.array([0.006, 0, 0])
    with pytest.raises(RuntimeError, match="original pose"):
        experiment.check_return(model, data, {"box": (offset, np.eye(3))})
    with pytest.raises(RuntimeError, match="original pose"):
        experiment.check_return(model, data, {"box": (center, np.diag([-1, -1, 1]))})
