"""Record one immutable multi-bin outcome per episode, even on a stop."""

import json
import os
import sys
from datetime import datetime, timedelta

import cv2
import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture
def bins(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import multi_bin

    return multi_bin


def latest(root, status):
    record = json.loads((root / "latest.json").read_text(encoding="utf-8"))
    directory = root / record["episode_id"]
    manifest = directory / "episode.json"
    assert json.loads(manifest.read_text(encoding="utf-8")) == record
    assert record["status"] == status
    for name in ("top", "settled"):
        photo = record["photos"][name]
        if name == "settled" and status != "PASS":
            assert photo is None
            continue
        path = directory / f"{name}.png"
        assert photo["path"] == path.relative_to(root).as_posix()
        assert cv2.imread(str(path)) is not None
        assert datetime.fromisoformat(photo["captured_at"]).utcoffset() == timedelta(0)
        assert photo["sim_time_s"] >= 0
    return record


def test_stop_after_success_keeps_previous_record_separate(bins, tmp_path):
    bins.run(tower=True, occupied=(6,), out=tmp_path)
    first = latest(tmp_path, "PASS")
    assert first["stop_reason"] is None
    assert first["result"]["target"] == 8
    photos = first["photos"]
    assert photos["top"]["sim_time_s"] < photos["settled"]["sim_time_s"]
    previous = tmp_path / first["episode_id"]
    original = {p: p.read_bytes() for p in previous.iterdir()}

    with pytest.raises(ValueError, match="No empty bin"):
        bins.run(tower=True, occupied=(6, 7, 8), out=tmp_path)
    second = latest(tmp_path, "STOP")
    assert second["episode_id"] != first["episode_id"]
    assert second["result"] is None
    assert second["stop_reason"] == "No empty bin"
    assert not (tmp_path / second["episode_id"] / "settled.png").exists()
    assert not (tmp_path / "settled.png").exists()
    assert original == {p: p.read_bytes() for p in previous.iterdir()}


def test_legacy_photos_are_preserved_outside_current_episode(bins, tmp_path):
    old = {"top.png": b"old input", "settled.png": b"old outcome"}
    for name, content in old.items():
        (tmp_path / name).write_bytes(content)
    note = tmp_path / "note.txt"
    note.write_bytes(b"unrelated")

    with pytest.raises(ValueError, match="No empty bin"):
        bins.run(occupied=(6, 7, 8), out=tmp_path)
    latest(tmp_path, "STOP")
    for name, content in old.items():
        assert not (tmp_path / name).exists()
        (archived,) = tmp_path.glob(f"legacy-*/{name}")
        assert archived.read_bytes() == content
    assert note.read_bytes() == b"unrelated"


def test_failed_second_photo_cannot_publish_success(bins, tmp_path, monkeypatch):
    write = cv2.imwrite
    calls = 0

    def fail_second(*args, **kwargs):
        nonlocal calls
        calls += 1
        return False if calls == 2 else write(*args, **kwargs)

    monkeypatch.setattr(cv2, "imwrite", fail_second)
    with pytest.raises(OSError):
        bins.run(out=tmp_path)
    assert calls == 2
    record = latest(tmp_path, "ERROR")
    assert record["stop_reason"]
    assert record["result"] is None
