"""Ensure tip trajectories go around or over the tower without contact."""

import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def paths(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tower_paths

    return tower_paths


def test_shortcut_or_wrong_direction_fails(paths):
    for route in ("cw", "ccw", "lr", "rl"):
        with pytest.raises(RuntimeError):
            paths.check_path(route, np.zeros((200, 3)))
    angles = np.linspace(np.pi / 2, np.pi / 2 + 2 * np.pi, 200)
    ccw = np.column_stack(
        (0.08 * np.cos(angles), 0.08 * np.sin(angles), np.full_like(angles, 0.045))
    )
    with pytest.raises(RuntimeError):
        paths.check_path("cw", ccw)


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)
@pytest.mark.parametrize("route", ["cw", "ccw", "lr", "rl"])
def test_clear_tower(paths, route):
    tips = []
    starts = []

    def measure(model, data, on_path):
        boxes = np.array([data.geom(name).xpos for name in ("box", "support")])
        if not starts:
            starts.append(boxes)
            assert model.neq == 0
            for name in ("box_free", "support_free"):
                assert model.joint(name).type[0] == mj.mjtJoint.mjJNT_FREE
        assert np.max(np.linalg.norm(boxes - starts[0], axis=1)) < 0.005
        for c in data.contact:
            assert {model.geom(i).name for i in c.geom} <= {"box", "support", "desk"}
        if on_path:
            tips.append(data.site("gripperframe").xpos.copy())

    result = paths.run(route, on_step=measure)
    assert result["clearance_mm"] >= 8
    assert result["duration_s"] <= 120
    x, y, z = (np.array(tips) - [*starts[0][0, :2], 0.4]).T
    if route in ("cw", "ccw"):
        theta = np.unwrap(np.arctan2(y, x))
        expected = -360 if route == "cw" else 360
        assert np.rad2deg(theta[-1] - theta[0]) == pytest.approx(expected, abs=5)
        np.testing.assert_allclose(np.hypot(x, y), 0.08, atol=0.005)
        np.testing.assert_allclose(z, 0.045, atol=0.005)
    else:
        start = 0.1 if route == "lr" else -0.1
        np.testing.assert_allclose(y[[0, -1]], [start, -start], atol=0.005)
        np.testing.assert_allclose(z[[0, -1]], 0.035, atol=0.005)
        np.testing.assert_allclose(x, 0, atol=0.005)
        assert z[np.argmin(abs(y))] == pytest.approx(0.135, abs=0.005)
