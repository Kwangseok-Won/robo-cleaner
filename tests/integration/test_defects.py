"""The faults of docs/defects.md that docs/fixes.md repaired must not come back."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from functools import partial

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_layout
        import eval30
        import find_blocks
    return bin_layout, eval30, find_blocks


def photograph(layouts, layout):
    """The picture that the controller gets, and the scene to compare it with."""
    bins = layouts.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False, layout.occupied)
    layouts.arrange(model, layout)
    data = bins.start(model)
    with mj.Renderer(model, bins.pick.HEIGHT, bins.pick.WIDTH) as renderer:
        renderer.update_scene(data, camera="top")
        return renderer.render(), data


@pytest.mark.parametrize(
    ("condition", "seed"),
    [
        pytest.param("layout", 106, id="D-01-off-centre-106"),
        pytest.param("layout", 113, id="D-01-stop-113"),
        pytest.param("layout", 114, id="D-01-off-centre-114"),
        pytest.param("layout", 124, id="D-01-stop-124"),
        pytest.param("layout", 104, id="D-02-marker-104"),
        pytest.param("layout", 120, id="D-02-marker-120"),
        pytest.param("layout", 107, id="D-03-farther-bin-107"),
        pytest.param("layout", 133, id="D-03-stop-133"),
        pytest.param("warm", 123, id="D-06-off-centre-123"),
    ],
)
def test_the_seed_that_failed_now_keeps_every_requirement(
    tmp_path, monkeypatch, modules, condition, seed
):
    _, table, _ = modules
    monkeypatch.chdir(tmp_path)
    row = table.evaluate(seed, condition)
    assert (row["outcome"], row["all"]) == ("success", 1), row


def test_full_bins_end_in_a_stop_and_not_in_an_error(tmp_path):
    """D-05: nothing moved, so there is no verdict either."""
    result = subprocess.run(
        [sys.executable, ROOT / "src/run.py", "--seed", "103", "--condition", "layout"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 1 and "error" not in result.stderr.lower()
    stop = json.loads(result.stdout)
    assert stop["outcome"] == "stop" and stop["reason"] == "No empty bin"
    assert stop["bin_id"] is None and stop["elapsed_s"] == 0
    (line,) = (tmp_path / "logs/events.jsonl").read_text().splitlines()
    event = json.loads(line)
    assert event["episode_id"] == stop["episode_id"]
    assert (event["stage"], event["event"]) == ("SELECT", "stopped")
    assert not (tmp_path / "logs/results.csv").exists()
    summary = tmp_path / "results/runs" / stop["episode_id"] / "summary.json"
    assert json.loads(summary.read_text()) == stop  # the seed is nowhere else


@pytest.mark.parametrize("condition", ["layout", "camera", "warm", "cold"])
def test_the_floor_pattern_gives_the_middle_of_a_turned_bin(modules, condition):
    """D-01: in 3001 and 3005 the rim marker alone is about 2 mm off."""
    layouts, _, _ = modules
    for seed in (113, 124, 3001, 3005):
        layout = layouts.draw(seed, condition)
        assert max(abs(np.rad2deg(place[2])) for place in layout.bins.values()) > 2
        image, _ = photograph(layouts, layout)
        seen = layouts.bins.sense(image, "apriltag", layouts.bins.BIN_IDS, True)
        assert set(seen.empty) == set(layout.bins) - set(layout.occupied)
        for i in seen.empty:
            assert np.linalg.norm(seen.bins[i] - layout.bins[i][:2]) < 0.0005


def test_the_box_lands_around_the_middle_of_every_bin(modules):
    """D-06: the box lags behind the jaws, so without a correction it lands short."""
    layouts, _, _ = modules
    bins = layouts.bins
    for number in bins.BIN_IDS:
        shifts = []
        for seed in range(3000, 3004):
            layout = replace(layouts.draw(seed), stored={})
            place = partial(layouts.arrange, layout=layout)
            _, data, _ = bins.run(tower=True, target=number, arrange=place)
            shifts.append(data.geom("box").xpos[:2] - layout.bins[number][:2])
        assert np.abs(np.mean(shifts, axis=0)).max() < 0.0015, (number, shifts)


def test_a_corner_out_of_line_is_not_an_empty_floor(modules):
    """D-01: something small lies on a corner. The sampled cells still look right."""
    layouts, _, blocks = modules
    bins = layouts.bins
    layout = layouts.draw(113)
    image, _ = photograph(layouts, layout)
    before = bins.sense(image, "apriltag", bins.BIN_IDS, True)
    chosen = before.empty[0]
    camera, _ = bins.pick.calibrate_frame(
        image, "apriltag", (*bins.BIN_IDS, bins.pick.BOX), 2 * bins.stack.HEIGHT
    )
    middle = [*before.bins[chosen], bins.pick.DESK + bins.FLOOR]
    x, y = np.rint(blocks.in_picture(camera, np.array(middle))).astype(int)
    image = image.copy()
    image[y - 3 : y + 4, x - 3 : x + 4] = 128
    after = bins.sense(image, "apriltag", bins.BIN_IDS, True)
    assert after.empty == tuple(i for i in before.empty if i != chosen)


def test_the_second_look_measures_as_well_as_the_first(modules):
    """D-02: half a pixel is 0.6 mm on the desk. A shift of all markers adds up."""
    layouts, _, blocks = modules
    image, data = photograph(layouts, layouts.draw(100))
    words, camera = blocks.TAGS["apriltag"], blocks.camera_pose(data, "top")
    first = blocks.find_markers(image, words, unique=True)
    second = blocks.find_small_markers(image, words, first)
    assert first.keys() == second.keys()
    for look in (first, second):
        errors = [
            corners.mean(axis=0)
            - blocks.in_picture(camera, data.geom(f"marker_{i}").xpos)
            for i, corners in look.items()
        ]
        assert np.linalg.norm(errors, axis=1).max() < 0.5
        assert np.linalg.norm(np.mean(errors, axis=0)) < 0.2
