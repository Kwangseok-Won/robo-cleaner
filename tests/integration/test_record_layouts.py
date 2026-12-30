"""The evaluation page draws the layouts that the seeds give now."""

import json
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


@pytest.mark.parametrize("again", [False, True])
def test_the_page_has_the_present_layouts(script, again):
    module, stored = script
    if again:
        module.OUTPUT.write_text(stored, encoding="utf-8")
    module.main()
    assert module.OUTPUT.read_text(encoding="utf-8") == stored


def test_a_stored_layout_is_not_replaced(script, monkeypatch):
    module, stored = script
    module.OUTPUT.write_text(stored, encoding="utf-8")
    # The same bins stay full, so the tables do not notice it.
    monkeypatch.setitem(module.bin_layout.SETUP, "stored_shift_m", 0.010)
    with pytest.raises(RuntimeError) as error:
        module.main()
    full = [seed for seed, layout in json.loads(stored).items() if layout["stored"]]
    message = f"The evaluations of seeds {', '.join(full)} ran with other places"
    assert str(error.value) == message
    assert module.OUTPUT.read_text(encoding="utf-8") == stored


def test_nothing_is_lost_without_the_tables(script, monkeypatch):
    module, stored = script
    module.OUTPUT.write_text(stored, encoding="utf-8")
    monkeypatch.setattr(module, "TABLES", "docs/demo/day12/layout.csv")
    with pytest.raises(
        RuntimeError, match=r"No table has the seeds 200, 201, .* 229 any"
    ):
        module.main()
    monkeypatch.setattr(module, "TABLES", "docs/demo/nothing/*.csv")
    with pytest.raises(
        RuntimeError, match=r"No table has the seeds 100, 101, .* 229 any"
    ):
        module.main()
    assert module.OUTPUT.read_text(encoding="utf-8") == stored


def test_a_seed_that_gives_another_layout_is_refused(script, monkeypatch):
    module, _ = script
    draw = module.bin_layout.draw
    monkeypatch.setattr(module.bin_layout, "draw", lambda seed: draw(seed + 1))
    with pytest.raises(RuntimeError, match=r"Seed 100 of .* is another layout"):
        module.main()
    assert not module.OUTPUT.exists()
