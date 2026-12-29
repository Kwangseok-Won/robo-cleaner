"""docs/uat.md: what a user sees when a bin stands askew or the room is dark."""

import os
import sys
from dataclasses import replace

import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def layouts():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_layout
    return bin_layout


@pytest.mark.parametrize("degrees", [4, 6])
def test_uat_4_bins_put_back_askew(layouts, degrees):
    """All three bins are turned. The rules accept up to 5 degrees."""
    bins, layout = layouts.bins, layouts.draw(200)
    askew = {i: (x, y, np.deg2rad(degrees)) for i, (x, y, _) in layout.bins.items()}
    layout = replace(layout, bins=askew)

    def tidy():
        return bins.run(
            tower=True,
            occupied=layout.occupied,
            arrange=lambda model: layouts.arrange(model, layout),
        )[2]

    if degrees < 5:
        assert tidy()["max_error_mm"] < 5
        return
    with pytest.raises(bins.StartError, match="Rim marker is not aligned"):
        tidy()


def test_uat_3_and_5_full_bins_and_a_dark_room_sound_the_same(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    full = run.main(212, condition="layout")
    dark = run.main(200, condition="dim")
    assert full["outcome"] == dark["outcome"] == "stop"
    assert full["reason"] == dark["reason"] == "No empty bin"
