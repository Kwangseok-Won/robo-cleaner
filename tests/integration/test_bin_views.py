"""Check the overhead vacancy decision and independent box-height observations."""

import os
import sys

import numpy as np
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture
def views(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import bin_views

    return bin_views


def test_default_overhead_s8(views):
    """Use only the rear lens, vertically above the documented tabletop point."""
    np.testing.assert_allclose(views.SETUP["aim_m"], [0.120, 0, 0])
    np.testing.assert_allclose(views.SETUP["s8"]["position_m"], [0.120, 0, 0.650])
    assert views.SETUP["s8"]["fovy_deg"] == 53
    frames = views.capture("apriltag", True, (6,))
    assert list(frames) == ["s8"]
    assert frames["s8"].shape == (720, 960, 3)
    seen, heights = views.inspect_views(frames, "apriltag", True)
    assert heights == {}
    assert seen.empty == (7, 8)
    assert views.bins.plan(seen, None, True, views.default_workspace())[0] == 8


@pytest.mark.parametrize(
    "position", [[0.12, 0, 0.65], [0.12, 0.01, 0.65], [0.13, -0.01, 0.65]]
)
def test_the_picture_from_above_never_turns_around(views, position):
    """A few millimetres to one side would do that to a level picture."""
    axes = views.axes_of(position, above=True)
    np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
    away = np.subtract(position, views.SETUP["aim_m"])
    np.testing.assert_allclose(axes[:, 2], away / np.linalg.norm(away))
    assert axes[0, 0] > 0.99 and np.linalg.det(axes) > 0  # x is on the right


@pytest.mark.parametrize("light", ["lamp", "cold", "warm", "dim"])
@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
@pytest.mark.parametrize("tower, height", [(False, 0.040), (True, 0.080)])
def test_one_to_three_views(views, tag, tower, height, light):
    frames = views.capture(tag, tower, (6,), views=3, light=light)
    area = views.default_workspace()
    active = {}
    for name in ("s8", "s7", "grand"):
        active[name] = frames[name]
        seen, heights = views.inspect_views(active, tag, tower)
        if light == "dim":
            assert not seen.empty
            with pytest.raises(ValueError, match="No empty bin"):
                views.bins.plan(seen, None, tower, area)
        else:
            assert seen.empty == (7, 8)
            assert views.bins.plan(seen, None, tower, area)[0] == 8
        initial = (0.190, -0.080) if tower else (0.165, -0.055)
        np.testing.assert_allclose(seen.spot, initial, atol=0.005)
        for i, site in enumerate(views.bins.TASK["sites_m"], start=6):
            np.testing.assert_allclose(seen.bins[i], site, atol=0.005)
        assert heights.keys() == active.keys() - {"s8"}
        for measured in heights.values():
            assert measured == pytest.approx(height, abs=0.005)


def test_missing_dark_or_mismatched_views_stop(views):
    frames = views.capture("apriltag", True, (6,), views=3)
    single = views.capture("apriltag", False, (6,), views=3)
    for bad in [
        {},
        {"s7": frames["s7"]},
        {"s8": frames["s8"], "grand": frames["grand"]},
        {**frames, "s7": frames["s8"]},
        {**frames, "grand": frames["grand"][:-1]},
        {**frames, "s7": single["s7"]},
        {**frames, "grand": single["grand"]},
        *({**frames, key: np.zeros_like(image)} for key, image in frames.items()),
    ]:
        with pytest.raises(ValueError):
            views.inspect_views(bad, "apriltag", True)


def test_auxiliary_views_cannot_clear_an_occupied_bin(views):
    current = views.capture("4x4", True, (6, 7, 8), views=3)
    previous = views.capture("4x4", True, (), views=3)
    for image in (current["s8"], previous["s8"] // 2):
        mixed = {**previous, "s8": image}
        seen, _ = views.inspect_views(mixed, "4x4", True)
        assert not seen.empty
        with pytest.raises(ValueError, match="No empty bin"):
            views.bins.plan(seen, None, True, views.default_workspace())
