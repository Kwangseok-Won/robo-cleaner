"""docs/setup.md: the prints for the bins have the size that the camera code expects."""

import errno
import re
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT

SCALE = 8  # pixels of the drawn page per millimetre
TAKEN = f"[Errno {errno.EEXIST}]"  # the words after it follow the system language


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import find_blocks
        import multi_bin
    return multi_bin, find_blocks


def draw(path):
    """Paint the black squares of a sheet. They are the only filled paths."""
    page = np.full((297 * SCALE, 210 * SCALE, 3), 255, np.uint8)
    groups = re.findall(
        r'<g transform="translate\(([\d.]+) ([\d.]+)\)">(.*?)</g>',
        path.read_text(encoding="utf-8").replace("\n", ""),
    )
    for x, y, body in groups:
        way = re.search(r"scale\(([\d.]+)\) translate\((-[\d.]+) (-[\d.]+)\)", body)
        zoom, dx, dy = map(float, way.groups()) if way else (1.0, 0.0, 0.0)
        for a, b, side in re.findall(r"M(-?[\d.]+) (-?[\d.]+)h([\d.]+)v[\d.]+h-", body):
            corner = np.array([float(a) + dx, float(b) + dy]) * zoom + (
                float(x),
                float(y),
            )
            first, last = (
                np.rint(SCALE * (corner + step)).astype(int)
                for step in (0, float(side) * zoom)
            )
            page[first[1] : last[1], first[0] : last[0]] = 0
    return page


@pytest.mark.parametrize("tag", ["apriltag", "4x4"])
def test_every_printed_marker_has_its_number_and_size(tmp_path, modules, tag):
    bins, blocks = modules
    bins.marker_sheet(tmp_path / "markers.svg", tag)
    page = draw(tmp_path / "markers.svg")
    small = cv2.resize(page, None, None, 0.5, 0.5, cv2.INTER_AREA)
    found = blocks.find_markers(small, blocks.TAGS[tag], unique=True)
    assert set(found) == {*bins.pick.DESK_TAGS, bins.pick.BOX, *bins.BIN_IDS}
    for number, corners in found.items():
        side = np.linalg.norm(corners - np.roll(corners, 1, axis=0), axis=1).mean()
        expected = bins.pick.TASK[
            "marker_m" if number in bins.pick.DESK_TAGS else "box_marker_m"
        ]
        assert abs(side / (SCALE / 2) - 1000 * expected) < 0.3, number


def test_the_printed_floors_repeat_the_pattern_of_the_scene(tmp_path, modules):
    bins, _ = modules
    bins.floor_sheet(tmp_path / "floors.svg")
    page = draw(tmp_path / "floors.svg")[..., 0]
    centers, bright = bins.grid()
    for x, y in ((57, 78), (153, 78), (57, 190)):
        spots = np.rint(SCALE * (1000 * centers * (1, -1) + (x, y))).astype(int)
        np.testing.assert_array_equal(page[spots[:, 1], spots[:, 0]] == 255, bright)
    cell = 1000 * bins.TASK["cell_m"]
    black = (page == 0).sum() / SCALE**2
    assert black == pytest.approx(3 * (~bright).sum() * cell**2, rel=1e-3)


def test_one_sheet_does_not_replace_the_other(tmp_path, monkeypatch, capsys, modules):
    """The first name is given back when the second one is not free."""
    bins, _ = modules
    monkeypatch.chdir(tmp_path)
    words = ["multi_bin.py", "--sheet", "a.svg", "--floor-sheet"]
    monkeypatch.setattr(sys, "argv", [*words, str(tmp_path / "a.svg")])
    with pytest.raises(SystemExit) as stop:
        bins.main()
    assert stop.value.code == 2 and TAKEN in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(sys, "argv", [*words, "b.svg"])
    bins.main()
    assert {path.name for path in tmp_path.iterdir()} == {"a.svg", "b.svg"}


@pytest.mark.parametrize("option", ["--sheet", "--floor-sheet"])
@pytest.mark.parametrize(
    ("name", "reason"),
    [("bin_markers.pdf", "does not end in .svg"), ("older.svg", TAKEN)],
)
def test_a_sheet_replaces_no_other_file(
    tmp_path, monkeypatch, capsys, modules, option, name, reason
):
    bins, _ = modules
    (tmp_path / name).write_text("the only copy", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["multi_bin.py", option, str(tmp_path / name)])
    with pytest.raises(SystemExit) as stop:
        bins.main()
    assert stop.value.code == 2 and reason in capsys.readouterr().err
    assert (tmp_path / name).read_text(encoding="utf-8") == "the only copy"


def test_two_runs_cannot_take_the_same_name(tmp_path, monkeypatch, capsys, modules):
    """The second one starts while the first one still draws its other sheet."""
    bins, _ = modules
    monkeypatch.chdir(tmp_path)
    draw, refused = bins.marker_sheet, []

    def interrupted(path, tag):
        monkeypatch.setattr(bins, "marker_sheet", draw)
        monkeypatch.setattr(sys, "argv", ["multi_bin.py", "--sheet", "shared.svg"])
        with pytest.raises(SystemExit) as stop:
            bins.main()
        refused.append((stop.value.code, TAKEN in capsys.readouterr().err))
        draw(path, tag)

    monkeypatch.setattr(bins, "marker_sheet", interrupted)
    words = ["multi_bin.py", "--sheet", "own.svg", "--floor-sheet", "shared.svg"]
    monkeypatch.setattr(sys, "argv", words)
    bins.main()
    assert refused == [(2, True)]
    assert "FLOORS" in Path("shared.svg").read_text(encoding="utf-8")


def test_a_full_disk_leaves_no_half_sheet(tmp_path, monkeypatch, capsys, modules):
    bins, _ = modules
    monkeypatch.chdir(tmp_path)

    def full(path, tag):
        path.write_text("<svg", encoding="utf-8")
        raise OSError("No space left on device")

    monkeypatch.setattr(bins, "marker_sheet", full)
    words = ["multi_bin.py", "--sheet", "a.svg", "--floor-sheet", "b.svg"]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        bins.main()
    assert stop.value.code == 2 and "No space left" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
