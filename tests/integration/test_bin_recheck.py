"""Three real pre-grasp exposures, one episode, no stale selection."""

import itertools
import json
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
def experiment(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import bin_recheck

    def forbidden(*args, **kwargs):
        pytest.fail("Rechecking must not move the arm or try to pick")

    monkeypatch.setattr(bin_recheck.bins, "trial", forbidden)
    monkeypatch.setattr(bin_recheck.mj, "mj_step", forbidden)
    return bin_recheck


@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
def test_select_reroute_stop(experiment, tag, tmp_path, monkeypatch):
    import cv2

    photos = []
    original = experiment.bins.sense

    def sense(image, *args, **kwargs):
        photos.append(image.copy())
        return original(image, *args, **kwargs)

    monkeypatch.setattr(experiment.bins, "sense", sense)
    episode = experiment.run(tag, tmp_path)
    folder = tmp_path / episode["episode_id"]
    assert len(list(tmp_path.iterdir())) == 2
    for path in (folder / "episode.json", tmp_path / "latest.json"):
        assert json.loads(path.read_text()) == episode
    assert episode["status"] == "STOP"
    assert episode["stop_reason"] == "Missing marker IDs: [8]"
    assert episode["result"] is None and episode["photos"]["settled"] is None
    scans = episode["observations"]
    assert [s["seq"] for s in scans] == [1, 2, 3]
    assert [s["target"] for s in scans] == [8, 7, None]
    assert [s["empty"] for s in scans] == [[7, 8], [7], None]
    assert [s["decision"] for s in scans] == ["SELECT", "REROUTE", "STOP"]
    assert scans[-1]["bins"] == {}
    assert len(photos) == 3
    for frame, scan in zip(photos, scans, strict=True):
        photo = episode["photos"][scan["photo"]]
        assert photo["sim_time_s"] == 0.0
        path = tmp_path / photo["path"]
        assert path.parent == folder
        np.testing.assert_array_equal(cv2.imread(str(path))[:, :, ::-1], frame)
        assert (8 in scan["ids"]) == (scan["seq"] < 3)
    assert all(not np.array_equal(a, b) for a, b in itertools.pairwise(photos))


def test_early_loss_does_not_reuse_previous_plan(experiment, tmp_path, monkeypatch):
    original = experiment.bins.sense
    calls = 0

    def sense(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("Missing marker IDs: [7]")
        return original(*args, **kwargs)

    monkeypatch.setattr(experiment.bins, "sense", sense)
    episode = experiment.run("apriltag", tmp_path)
    assert calls == 2
    assert [s["target"] for s in episode["observations"]] == [8, None]
    assert episode["stop_reason"] == "Missing marker IDs: [7]"
    assert episode["status"] == "STOP"
