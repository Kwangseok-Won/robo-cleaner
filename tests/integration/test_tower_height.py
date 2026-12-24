"""Check the SO-101 vertical placement bound and both free-box placements."""

import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def height(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tower_height

    return tower_height


def test_vertical_limit(height):
    limit = height.vertical_limit()
    assert 0.090 < limit < 0.091
    assert limit < height.vertical_limit(5) < height.release_height(3)
    assert height.release_height(2) < limit < height.release_height(3)


needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="A MuJoCo rendering backend is needed",
)


@needs_camera
@pytest.mark.parametrize("crossed", [False, True])
def test_place_and_probe_next(height, crossed):
    model, data, result = height.run(crossed)
    for name in ("box_free", "support_free"):
        assert model.joint(name).type[0] == mj.mjtJoint.mjJNT_FREE
    assert model.neq == 0
    top, lower = data.geom("box"), data.geom("support")
    assert np.linalg.norm(top.xpos[:2] - lower.xpos[:2]) <= 0.005
    assert top.xpos[2] - lower.xpos[2] == pytest.approx(0.04, abs=0.001)
    delta = np.rad2deg(np.arccos(np.clip(abs(top.xmat[::3] @ lower.xmat[::3]), 0, 1)))
    assert delta == pytest.approx(90 if crossed else 0, abs=5)
    assert result["stable_steps"] == 100
    assert result["next_vertical_blocked"]


def test_static_support_loss(height):
    assert height.standing(4, False, [0, 0])
    assert not height.standing(8, True, [0.005, 0])


@needs_camera
@pytest.mark.parametrize("crossed", [False, True])
def test_inclined_placement(height, crossed):
    _, data, result = height.run(crossed, 4)
    assert result["stable_steps"] == 100
    assert result["drift_mm"] <= 5
    assert data.geom("box").xpos[2] > 0.535


@needs_camera
@pytest.mark.parametrize("crossed", [False, True])
def test_fifth_disturbs_prebuilt_support(height, crossed):
    with pytest.raises(
        height.SupportShiftError, match=r"support moved .* during release"
    ):
        height.run(crossed, 5)
