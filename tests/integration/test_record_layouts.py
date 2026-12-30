"""The evaluation page draws the layouts that the seeds give now."""

from importlib import import_module

import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def script(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    module = import_module("record_layouts")
    stored = module.OUTPUT.read_text(encoding="utf-8")
    monkeypatch.setattr(module, "OUTPUT", tmp_path / "layouts.json")
    return module, stored


def test_the_page_has_the_present_layouts(script):
    module, stored = script
    module.main()
    assert module.OUTPUT.read_text(encoding="utf-8") == stored


def test_a_stored_layout_is_not_replaced(script, monkeypatch):
    module, stored = script
    module.OUTPUT.write_text(stored, encoding="utf-8")
    # The same bins stay full, so the tables do not notice it.
    monkeypatch.setitem(module.bin_layout.SETUP, "stored_shift_m", 0.010)
    with pytest.raises(RuntimeError, match="ran with other places"):
        module.main()
    assert module.OUTPUT.read_text(encoding="utf-8") == stored


def test_a_seed_that_gives_another_layout_is_refused(script, monkeypatch):
    module, _ = script
    draw = module.bin_layout.draw
    monkeypatch.setattr(module.bin_layout, "draw", lambda seed: draw(seed + 1))
    with pytest.raises(RuntimeError, match=r"Seed 100 of .* is another layout"):
        module.main()
    assert not module.OUTPUT.exists()
