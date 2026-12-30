"""scripts/compare_lights.py must not pass without looking at a layout."""

import sys

import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def compare(monkeypatch):
    """Run the script with this number of layouts. Returns the layouts it looked at."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import compare_lights

    seen = []
    monkeypatch.setattr(compare_lights, "arm_model", lambda: None)
    monkeypatch.setattr(
        compare_lights, "one_layout", lambda seed, *_: seen.append(seed)
    )
    monkeypatch.setattr(compare_lights, "report", lambda table: print("PASS"))

    def run(layouts):
        argv = ["compare_lights.py", "--layouts", layouts]
        monkeypatch.setattr(sys, "argv", argv)
        compare_lights.main()
        return seen

    return run


@pytest.mark.parametrize("layouts", ["0", "-2"])
def test_less_than_one_layout_is_a_wrong_argument(compare, capsys, layouts):
    with pytest.raises(SystemExit) as stop:
        compare(layouts)
    shown = capsys.readouterr()
    assert stop.value.code == 2 and "--layouts" in shown.err
    assert not shown.out  # neither a table nor PASS


def test_one_layout_is_enough(compare, capsys):
    assert compare("1") == [0]
    assert capsys.readouterr().out == "PASS\n"
