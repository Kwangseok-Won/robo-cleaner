"""scripts/compare_lights.py must not pass without looking at a layout."""

import sys

import pytest

from robo_cleaner.config import ROOT


@pytest.mark.parametrize("layouts", ["0", "-2"])
def test_less_than_one_layout_is_a_wrong_argument(layouts, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.setattr(sys, "argv", ["compare_lights.py", "--layouts", layouts])
    import compare_lights

    with pytest.raises(SystemExit) as stop:
        compare_lights.main()
    shown = capsys.readouterr()
    assert stop.value.code == 2 and "--layouts" in shown.err
    assert not shown.out  # neither a table nor PASS
