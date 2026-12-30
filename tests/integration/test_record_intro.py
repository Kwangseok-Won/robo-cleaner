"""The introduction page shows the fixture and the moves that the code has now."""

import json
from importlib import import_module
from types import SimpleNamespace

import numpy as np
import pytest

from robo_cleaner.config import ROOT

STORED = ROOT / "web/pages/src/intro/scene.json"


@pytest.fixture(scope="module")
def scenes():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        now = import_module("record_intro").record()
    return json.loads(STORED.read_text(encoding="utf-8")), json.loads(json.dumps(now))


def test_the_page_has_the_present_fixture(scenes):
    stored, now = ({**scene, "moves": sorted(scene["moves"])} for scene in scenes)
    assert stored == now


def test_the_page_has_the_present_moves(scenes):
    stored, now = (scene["moves"] for scene in scenes)
    for number, move in now.items():
        assert stored[number]["stages"] == move["stages"]
        assert stored[number]["step_s"] == move["step_s"]
        # Another computer may give other last digits. Nobody sees half a degree.
        for part, limit in (("joints", 0.01), ("hand", 0.002)):
            np.testing.assert_allclose(stored[number][part], move[part], atol=limit)


@pytest.mark.parametrize(
    "result", [{"unconfirmed": "judge_unavailable"}, {"target": 7}]
)
def test_a_run_that_did_not_end_in_its_bin_is_not_stored(monkeypatch, tmp_path, result):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    script = import_module("record_intro")
    stored = tmp_path / "scene.json"
    stored.write_text("the last good one", encoding="utf-8")
    model = SimpleNamespace(opt=SimpleNamespace(timestep=0.005))
    monkeypatch.setattr(script, "OUTPUT", stored)
    monkeypatch.setattr(script.bins, "run", lambda **_: (model, None, result))
    with pytest.raises(RuntimeError, match="Not a success in bin 6"):
        script.main()
    assert stored.read_text(encoding="utf-8") == "the last good one"
