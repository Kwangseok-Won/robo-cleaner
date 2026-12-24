"""Two separate supporting stacks and one spanning, freely moving box."""

import os
import sys
from itertools import product

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import tower_bridge

    return tower_bridge


def test_span_limits(bridge):
    # A single cap without overlap invalidates the bridge.
    assert bridge.overlaps(0.070, 0, 90, 0) == pytest.approx([0.025, 0.015])
    assert bridge.overlaps(0.070, 90, 90, 90) == pytest.approx([0.005, 0.005])
    for spacing, near, far, beam in [
        (0.060, 0, 0, 0),
        (0.080, 90, 0, 90),
        (0.110, 0, 90, 0),
    ]:
        with pytest.raises(ValueError):
            bridge.overlaps(spacing, near, far, beam)


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
@pytest.mark.parametrize("near,far,beam", list(product((0, 90), repeat=3)))
def test_dual_support(bridge, near, far, beam):
    from pick_poc import touching

    model, data, result = bridge.run(near, far, beam)
    assert model.neq == 0 and model.nu == 6
    assert model.nv == 6 + 5 * 6
    assert result["stable"] * model.opt.timestep == pytest.approx(0.5)
    assert result["drift_mm"] <= 5 and result["error_mm"] <= 5
    assert abs(data.geom("box").xmat[0]) == pytest.approx(
        np.cos(np.deg2rad(beam)), abs=np.sin(np.deg2rad(5))
    )
    assert {"near", "far"} <= touching(model, data, "box")[1]
    for name in ("near", "far"):
        assert model.joint(f"{name}_free").type[0] == mj.mjtJoint.mjJNT_FREE
        assert f"{name}_base" in touching(model, data, name)[1]
        assert "desk" in touching(model, data, f"{name}_base")[1]
    # An apparently level beam still fails if only one cap bears load.
    data.joint("far_free").qpos[0] += 0.080
    mj.mj_forward(model, data)
    with pytest.raises(RuntimeError):
        bridge.check_support(model, data)


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
def test_do_not_build_on_a_single_box(bridge):
    """Lower just marker 6 and its box to the desk. The two heights must match."""
    model = bridge.make_model(0, 0, 0)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    data.joint("near_base_free").qpos[1] -= 0.15
    data.joint("near_free").qpos[2] -= 0.04
    mj.mj_forward(model, data)
    with mj.Renderer(model, 480, 640) as renderer:
        renderer.update_scene(data, camera="top")
        with pytest.raises(ValueError, match="Ambiguous box height"):
            bridge.locate(renderer.render(), 0)
