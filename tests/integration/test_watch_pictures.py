"""docs/ops_report.md: which part of the photographs lost its sharp edges."""

import csv
import json
import os
import sys

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT

PRINTS = {"A1": (40, 40), "D2": (300, 120), "E2": (360, 120), "F3": (440, 200)}
PRINTS |= {"D5": (280, 360), "H6": (600, 440), "G6": (520, 440)}
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_errors
        import bin_layout
        import watch_pictures
    return bin_errors, watch_pictures, bin_layout


def photograph(rng, *covered):
    """Prints that lie a few pixels elsewhere in every episode. Some may be covered."""
    image = np.full((480, 640, 3), 190, np.uint8)
    print_ = np.kron(np.indices((6, 6)).sum(axis=0) % 2, np.ones((5, 5))) * 255
    for tile, (x, y) in PRINTS.items():
        a, b = np.array([y, x]) + rng.integers(-6, 7, 2)
        if tile not in covered:
            image[a - 15 : a + 15, b - 15 : b + 15] = print_[..., None]
    return image


def store(root, number, image, status="PASS", reason=None, seed=None):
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
    if seed is not None:
        (folder / "summary.json").write_text(json.dumps({"seed": seed}))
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
    errors, module, _ = modules
    rng = np.random.default_rng(1)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, 0, photograph(rng, "D5"), seed=105)]
    ids += [store(tmp_path, n, photograph(rng)) for n in range(1, 6)]
    options = (tmp_path, "--usual", 1, 4, "--out", tmp_path / "out/watch.csv")
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    assert f"105  {ids[0]}" in printed.out

    why = "Missing marker IDs: [8]"
    ids += [store(tmp_path, n, spoil(photograph(rng)), "STOP", why) for n in (6, 7)]
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 1 and why in printed.out
    assert "D2-E2 (x 240 to 400, y 80 to 160)" in printed.err
    with (tmp_path / "out/watch.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["episode_id"] for row in rows] == ids
    assert [row["state"] for row in rows] == [""] * 6 + ["BLURRED"] * 2
    assert [row["seed"] for row in rows] == ["105"] + [""] * 7
    assert {row["pair"] for row in rows[6:]} == {"D2-E2"}
    assert all((float(row["pair_share"]) < 0.7) == bool(row["state"]) for row in rows)
    assert min(float(row["H6"]) for row in rows) > 0.9  # far from the smudge
    assert rows[1]["D5"] == ""  # it was covered once, so it cannot tell anything
    assert rows[0]["B2"] == ""  # no print there at all

    ids.append(store(tmp_path, 8, photograph(rng)))
    code, _ = watch(monkeypatch, capsys, module, *options)
    assert code == 0  # somebody wiped the lens


def test_a_covered_print_alone_is_named_and_raises_no_alarm(
    tmp_path, monkeypatch, capsys, modules
):
    _, module, _ = modules
    rng = np.random.default_rng(2)
    for number in range(5):
        store(tmp_path, number, photograph(rng, *["D5"] * (number == 4)))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    assert "One soft tile in the last picture: D5 (x 240 to 320" in printed.out


def test_less_light_is_not_dirt(tmp_path, monkeypatch, capsys, modules):
    """A quarter of the light makes every edge weaker, also among the usual ones."""
    _, module, _ = modules
    rng = np.random.default_rng(3)
    for number in range(8):
        image = photograph(rng)
        if number in (2, 7):
            image = image // 4
        store(tmp_path, number, image)
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 0 and "BLURRED" not in printed.out and "One soft" not in printed.out


def test_usual_pictures_without_prints_are_refused(
    tmp_path, monkeypatch, capsys, modules
):
    _, module, _ = modules
    rng = np.random.default_rng(4)
    ids = [store(tmp_path, n, photograph(rng)) for n in range(3)]
    ids.append(store(tmp_path, 3, np.zeros((480, 640, 3), np.uint8)))
    ids += [store(tmp_path, n, photograph(rng)) for n in range(4, 9)]
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 5)
    assert code == 2 and not printed.out  # not 1, which is a blurred picture
    assert "number 4" in printed.err and ids[3] in printed.err
    code, _ = watch(monkeypatch, capsys, module, tmp_path, "--usual", 5, 8)
    assert code == 0


def test_a_damaged_folder_does_not_hide_the_others(
    tmp_path, monkeypatch, capsys, modules
):
    _, module, _ = modules
    rng = np.random.default_rng(6)
    ids = [store(tmp_path, number, photograph(rng)) for number in range(10)]
    (tmp_path / ids[1] / "episode.json").write_text("{")
    (tmp_path / ids[2] / "top.png").unlink()
    (tmp_path / ids[3] / "episode.json").write_text("[]")
    cv2.imwrite(str(tmp_path / ids[4] / "top.png"), np.zeros((240, 320), np.uint8))
    record = json.loads((tmp_path / ids[5] / "episode.json").read_text())
    record["photos"]["top"] = None  # nothing is wrong with this one
    (tmp_path / ids[5] / "episode.json").write_text(json.dumps(record))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 3)
    assert code == 0 and printed.err.count("Left out") == 4
    assert all(str(tmp_path / ids[number]) in printed.err for number in (1, 2, 3, 4))
    assert len(printed.out.splitlines()) == 1 + 5


@pytest.mark.parametrize("usual", [(0, 2), (2, 1), (1, 3), (1, 12)])
def test_the_usual_sharpness_needs_other_pictures(
    tmp_path, monkeypatch, capsys, modules, usual
):
    _, module, _ = modules
    rng = np.random.default_rng(5)
    for number in range(3):
        store(tmp_path, number, photograph(rng))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", *usual)
    assert code == 2 and "at least one more. There are 3" in printed.err


@render
@pytest.mark.parametrize(
    ("seeds", "dark", "named"),
    [(range(118, 131), None, "E5"), (range(101, 115), 113, None)],
)
def test_a_clean_lens_raises_no_alarm_whatever_the_layout(
    tmp_path, monkeypatch, capsys, modules, seeds, dark, named
):
    """In 130 a box covers a print that all twelve pictures before had shown."""
    _, module, layouts = modules
    bins = layouts.bins
    for number, seed in enumerate(seeds):
        layout = layouts.draw(seed, "dim" if seed == dark else "layout")
        model = bins.build("apriltag", bins.BIN_IDS, True, False, layout.occupied)
        layouts.arrange(model, layout)
        with mj.Renderer(model, bins.pick.HEIGHT, bins.pick.WIDTH) as renderer:
            renderer.update_scene(bins.start(model), camera="top")
            image = cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR)
        store(tmp_path, number, image, seed=seed)
    code, printed = watch(monkeypatch, capsys, module, tmp_path)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    assert ("One soft tile" in printed.out) == (named is not None)
    assert named is None or f"last picture: {named} " in printed.out
