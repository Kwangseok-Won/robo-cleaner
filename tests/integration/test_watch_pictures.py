"""docs/ops_report.md: which part of the photographs lost its sharp edges."""

import csv
import json
import sys

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_errors
        import watch_pictures
    return bin_errors, watch_pictures


def photograph(rng, covered=False):
    """Prints that lie a few pixels elsewhere in every episode. One may be covered."""
    image = np.full((480, 640, 3), 190, np.uint8)
    print_ = np.kron(np.indices((6, 6)).sum(axis=0) % 2, np.ones((5, 5))) * 255
    for x, y in ((40, 40), (300, 120), (440, 200), (280, 360), (600, 440)):
        if covered and (x, y) == (280, 360):
            continue
        a, b = np.array([y, x]) + rng.integers(-6, 7, 2)
        image[a - 15 : a + 15, b - 15 : b + 15] = print_[..., None]
    return image


def store(root, number, image, status="PASS", reason=None):
    """The names of the folders are random, so only the time gives the order."""
    folder = root / f"{(7919 * number) % 1000:03}"
    folder.mkdir(parents=True)
    cv2.imwrite(str(folder / "top.png"), image)
    record = {
        "episode_id": folder.name,
        "started_at": f"2026-01-01T{number:02}:00:00+00:00",
        "status": status,
        "stop_reason": reason,
        "photos": {"top": {"path": f"{folder.name}/top.png"}, "settled": None},
    }
    (folder / "episode.json").write_text(json.dumps(record))
    return folder.name


def watch(monkeypatch, capsys, module, *options):
    monkeypatch.setattr(sys, "argv", ["watch_pictures.py", *map(str, options)])
    try:
        module.main()
        code = 0
    except SystemExit as stop:
        code = stop.code
    return code, capsys.readouterr()


def test_a_smudge_is_found_in_its_place_and_from_its_day(
    tmp_path, monkeypatch, capsys, modules
):
    errors, module = modules
    rng = np.random.default_rng(1)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, n, photograph(rng, covered=n == 3)) for n in range(6)]
    options = (tmp_path, "--first", 4, "--out", tmp_path / "out/watch.csv")
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 0 and "BLURRED" not in printed.out + printed.err

    why = "Missing marker IDs: [8]"
    ids += [store(tmp_path, n, spoil(photograph(rng)), "STOP", why) for n in (6, 7)]
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 1 and "Wipe the lens" in printed.err and why in printed.out
    with (tmp_path / "out/watch.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["episode_id"] for row in rows] == ids
    assert [float(row["share"]) < 0.7 for row in rows] == [False] * 6 + [True] * 2
    assert {row["weakest"] for row in rows[6:]} == {"D2"}
    assert min(float(row["H6"]) for row in rows) > 0.9  # far from the smudge
    assert rows[0]["D5"] == ""  # it was covered once, so it cannot tell anything
    assert rows[0]["B2"] == ""  # no print there at all

    ids.append(store(tmp_path, 8, photograph(rng)))
    code, _ = watch(monkeypatch, capsys, module, *options)
    assert code == 0  # somebody wiped the lens


def test_the_usual_sharpness_needs_later_pictures(
    tmp_path, monkeypatch, capsys, modules
):
    _, module = modules
    rng = np.random.default_rng(2)
    for number in range(3):
        store(tmp_path, number, photograph(rng))
    for first in (0, 3):
        code, printed = watch(monkeypatch, capsys, module, tmp_path, "--first", first)
        assert code == 2 and "--first" in printed.err
