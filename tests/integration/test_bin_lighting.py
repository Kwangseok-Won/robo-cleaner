"""Can a single RGB frame still justify a safe destination under changing light?"""

import os
import sys

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
IDS = (6, 7, 8)


@pytest.fixture(scope="module", params=["apriltag", "4x4"])
def captures(request):
    """Use the same tower and occupied bin 6 for every exposure."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import multi_bin
        from bin_views import illuminate
        from find_blocks import camera_pose, in_picture
        from pick_poc import Workspace

    tag = request.param
    model = multi_bin.build(tag, IDS, tower=True, swap=False, occupied=(6,))
    data = multi_bin.start(model)
    lamp, head = model.light(0), model.vis.headlight
    channels = (lamp.diffuse, lamp.specular, head.diffuse, head.ambient)
    base = np.array(channels)
    images = {}
    with mj.Renderer(model, 480, 640) as renderer:
        for name in ("lamp", "warm", "cold", "dim"):
            for channel, rgb in zip(channels, base, strict=True):
                channel[:] = rgb
            illuminate(model, name)
            renderer.update_scene(data, camera="top")
            images[name] = renderer.render()

    # Only the test fixture uses simulator coordinates to place light artifacts.
    def patch_at(geom):
        pixel = in_picture(camera_pose(data, "top"), data.geom(geom).xpos)
        x, y = np.rint(pixel).astype(int)
        return np.s_[y - 16 : y + 16, x - 16 : x + 16]

    normal = images["lamp"]
    images["exposure_75"] = (normal * 0.75).astype(np.uint8)
    images["exposure_50"] = normal // 2
    images["bands"] = normal.copy()
    images["bands"][np.arange(len(normal)) % 24 < 6] //= 4
    images["shadow"] = normal.copy()
    images["shadow"][patch_at("bin8_floor")] //= 4
    for name, geom in (("glare", "bin8_floor"), ("rim_glare", "marker_8")):
        images[name] = normal.copy()
        images[name][patch_at(geom)] = 255
    return multi_bin, tag, images, Workspace.from_model(model)


@pytest.mark.parametrize("light", ["lamp", "warm", "cold", "exposure_75"])
def test_nearest_visible_empty_bin(captures, light):
    bins, tag, images, area = captures
    seen = bins.sense(images[light], tag, IDS, tower=True)
    assert seen.empty == (7, 8)
    assert bins.plan(seen, None, True, area)[0] == 8


@pytest.mark.parametrize("light", ["shadow", "glare"])
def test_obscured_floor_excludes_only_that_bin(captures, light):
    bins, tag, images, area = captures
    seen = bins.sense(images[light], tag, IDS, tower=True)
    assert seen.empty == (7,)
    assert bins.plan(seen, None, True, area)[0] == 7
    with pytest.raises(ValueError, match="occupied or obscured"):
        bins.plan(seen, 8, True, area)


@pytest.mark.parametrize("light", ["dim", "exposure_50"])
def test_no_verifiable_floor_stops_planning(captures, light):
    bins, tag, images, area = captures
    seen = bins.sense(images[light], tag, IDS, tower=True)
    assert not seen.empty
    with pytest.raises(ValueError, match="No empty bin"):
        bins.plan(seen, None, True, area)


@pytest.mark.parametrize("light", ["bands", "rim_glare"])
def test_missing_identity_stops_sensing(captures, light):
    bins, tag, images, _ = captures
    with pytest.raises(ValueError, match="Missing marker IDs"):
        bins.sense(images[light], tag, IDS, tower=True)
