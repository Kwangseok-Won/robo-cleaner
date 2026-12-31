"""The lamp and the arm of the simulated desk with one mark, see scripts/plain_desk.py.

MuJoCo draws a few lights only, and does not tell when it leaves one out.
"""

import os
import sys
from importlib import import_module

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(ROOT / "scripts")
    bins, draw_desk, plain_desk, see_desk = map(
        import_module, ("multi_bin", "draw_desk", "plain_desk", "see_desk")
    )

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
LAMP, DESK = plain_desk.LAMP, bins.pick.DESK
HIGH, EYE = 0.4, 0.35  # metres from the desk to a board, and to the camera below it
SIZE = 90, 160


def room(board=True, more=0):
    """A bare desk right below the lamp, and a board above the left half of it."""
    spec = mj.MjSpec()
    grey = {"type": mj.mjtGeom.mjGEOM_BOX, "rgba": [0.7, 0.7, 0.7, 1]}
    spec.worldbody.add_geom(size=[1, 1, DESK / 2], pos=[0, 0, DESK / 2], **grey)
    if board:
        place = {"size": [0.4, 0.8, 0.001], "pos": [-0.4, 0, DESK + HIGH]}
        spec.worldbody.add_geom(**place, **grey)
    plain_desk.hang_lamp(spec)
    for light in spec.lights:
        light.pos[:2] -= np.array((LAMP["ahead_m"], LAMP["aside_m"]))
    for _ in range(more):
        light = spec.worldbody.add_light(pos=[0, 0, 2], dir=[0, 0, -1])
        light.diffuse = [0.5] * 3
    spec.worldbody.add_camera(name="top", pos=[0, 0, DESK + EYE], fovy=45)
    spec.visual.quality.shadowsize = 2048
    return spec.compile()


def seen(model, take=mj.Renderer.render):
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    with mj.Renderer(model, *SIZE) as renderer:
        renderer.update_scene(data, camera="top")
        return take(renderer).astype(float)


@needs_camera
def test_every_light_of_the_lamp_is_drawn_and_no_other_one():
    """More of them would be left out without a word."""

    def without(renderer):
        scene, less = renderer.scene, []
        whole = renderer.render().astype(float).mean()
        for light in scene.lights[1 : scene.nlight]:
            keep = light.diffuse.copy()
            light.diffuse[:] = 0
            less.append(whole - renderer.render().astype(float).mean())
            light.diffuse[:] = keep
        return np.array(less)

    less = seen(room(board=False), without)
    assert len(less) == plain_desk.DRAWN
    assert less.min() > 0.5 * less.max() > 1
    # The day this fails MuJoCo draws more, and the lamp needs fewer rounds
    np.testing.assert_array_equal(seen(room(more=1)), seen(room()))


@needs_camera
def test_a_shadow_ends_as_softly_as_the_lamp_is_wide():
    picture = seen(room(), plain_desk.shine).mean(axis=2)
    line = picture[SIZE[0] // 2 - 3 : SIZE[0] // 2 + 3].mean(axis=0)
    dark, bright = line[:10].mean(), line[-10:].mean()
    assert bright > 1.3 * dark
    share = (line - dark) / (bright - dark)
    pixel = 2 * EYE * np.tan(np.deg2rad(45) / 2) / SIZE[0]
    soft = ((share > 0.1) & (share < 0.9)).sum() * pixel
    # From where the board hides nothing of the lamp to where it hides all of it
    wide = LAMP["side_m"] * HIGH / (LAMP["above_m"] - HIGH)
    assert 0.5 * wide < soft < wide
    assert np.abs(np.diff(share)).max() < 0.08  # no single light has an edge of its own


def test_the_arm_moves_as_before_with_its_coarser_shapes(monkeypatch):
    known = "apriltag", bins.BIN_IDS, True, False, (6,)
    coarse = bins.build(*known, plain=plain_desk.PlainDesk())
    monkeypatch.setattr(plain_desk, "simplify", lambda spec: None)
    fine = bins.build(*known, plain=plain_desk.PlainDesk())
    assert coarse.nmeshface < 0.3 * fine.nmeshface
    solid = (fine.geom_contype | fine.geom_conaffinity) > 0
    assert solid.sum() > 20
    for name in ("size", "pos", "quat", "contype", "conaffinity", "friction"):
        one, other = (getattr(model, f"geom_{name}")[solid] for model in (coarse, fine))
        np.testing.assert_array_equal(one, other, name)
    parts = ("mass", "inertia", "ipos", "iquat", "pos", "quat", "invweight0")
    same = [f"body_{name}" for name in parts]
    same += ["dof_damping", "dof_armature", "dof_invweight0", "actuator_gainprm"]
    for name in same:
        one, other = (getattr(model, name) for model in (coarse, fine))
        np.testing.assert_allclose(one, other, rtol=1e-12, err_msg=name)


@needs_camera
def test_the_documents_get_their_pictures_from_here(monkeypatch, tmp_path):
    """One of the desk from the side, and the photograph with all that was found."""
    monkeypatch.setattr(plain_desk, "SPREAD", plain_desk.SPREAD[: 2 * plain_desk.DRAWN])

    def draw(view, name, *more):
        path = tmp_path / "그림" / name
        words = ["draw_desk.py", "--view", view, "--out", str(path), "--width", "640"]
        monkeypatch.setattr(sys, "argv", [*words, "--level", "1", *more])
        draw_desk.main()
        return cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR_RGB)

    assert draw("side", "side.png").shape == (400, 640, 3)
    found = draw("found", "found.jpg").astype(int)
    assert found.shape == (480, 640, 3)
    pink = np.abs(found - see_desk.PINK).max(axis=2) < 40
    assert pink.sum() > 300  # around the box and the only bin
    with pytest.raises(SystemExit):
        draw("side", "side.gif")
    assert sorted(file.name for file in (tmp_path / "그림").iterdir()) == [
        "found.jpg",
        "side.png",
    ]
