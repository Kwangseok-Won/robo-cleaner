"""docs/ops_report.md: which part of the photographs lost its sharp edges."""

import csv
import json
import os
import runpy
import shutil
import sys
from pathlib import Path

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


def change(folder, **fields):
    path = folder / "episode.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | fields))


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
    rng, runs = np.random.default_rng(1), tmp_path / "runs"
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(runs, 0, photograph(rng, "D5"), seed=105)]
    ids += [store(runs, n, photograph(rng)) for n in range(1, 6)]
    options = (runs, "--usual", 1, 4)
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    assert f"105  {ids[0]}" in printed.out

    why = "Missing marker IDs: [8]"
    ids += [store(runs, n, spoil(photograph(rng)), "STOP", why) for n in (6, 7)]
    out = tmp_path / "out/watch.csv"
    code, printed = watch(monkeypatch, capsys, module, *options, "--out", out)
    assert code == 1 and why in printed.out
    assert "D2-E2 (x 240 to 400, y 80 to 160)" in printed.err
    with out.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["episode_id"] for row in rows] == ids
    assert [row["state"] for row in rows] == [""] * 6 + ["BLURRED"] * 2
    assert [row["seed"] for row in rows] == ["105"] + [""] * 7
    assert {row["pair"] for row in rows[6:]} == {"D2-E2"}
    assert all((float(row["pair_share"]) < 0.7) == bool(row["state"]) for row in rows)
    assert min(float(row["H6"]) for row in rows) > 0.9  # far from the smudge
    assert rows[1]["D5"] == ""  # it was covered once, so it cannot tell anything
    assert rows[0]["B2"] == ""  # no print there at all

    ids.append(store(runs, 8, photograph(rng)))
    code, _ = watch(monkeypatch, capsys, module, *options)
    assert code == 0  # somebody wiped the lens


def test_the_numbers_of_the_table_prove_every_state(modules):
    """69.8 percent is an alarm and must not look like 70 percent."""
    _, module, _ = modules
    record = dict.fromkeys(("episode_id", "seed", "started_at", "status", "reason"), "")
    values = np.array([[[0.69, 0.698], [1, 1]], [[0.69, 0.6996], [1, 1]]])
    shares = module.compare(values, np.ones((1, 2, 2)))
    lines = module.describe([record] * 2, shares)
    assert [line["state"] for line in lines] == ["BLURRED", "one tile"]
    assert [line["pair_share"] for line in lines] == ["0.698", "0.700"]


@pytest.mark.parametrize(
    "out",
    [
        "logs/new.csv",
        "results/runs/new.csv",
        "MUJOCO_LOG.TXT",
        "a photograph",
        "a table",
    ],
)
def test_the_table_replaces_nothing(tmp_path, monkeypatch, capsys, modules, out):
    """Least of all what the episodes wrote."""
    _, module, _ = modules
    monkeypatch.chdir(tmp_path)
    rng, runs = np.random.default_rng(7), Path("results/runs")
    ids = [store(runs, number, photograph(rng)) for number in range(5)]
    older = Path("results/watch.csv")
    older.write_text("an older table", encoding="utf-8")
    out = {"a photograph": runs / ids[4] / "top.png", "a table": older}.get(out, out)
    before = {path: path.read_bytes() for path in Path().rglob("*") if path.is_file()}
    options = ("--usual", 1, 4, "--out", out)
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == 2 and "error: --out: " in printed.err and not printed.out
    after = {path: path.read_bytes() for path in Path().rglob("*") if path.is_file()}
    assert after == before


def test_a_damaged_summary_costs_the_seed_only(tmp_path, monkeypatch, capsys, modules):
    """The power went off while the last episode wrote it."""
    errors, module, _ = modules
    rng = np.random.default_rng(8)
    spoil = errors.prepare(0, "smudge", 1)[1]
    for number in range(4):
        store(tmp_path, number, photograph(rng), seed=number)
    last = store(tmp_path, 4, spoil(photograph(rng)), seed=4)
    (tmp_path / last / "summary.json").write_text('{"seed": 4, "bin')
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 1 and "BLURRED" in printed.err
    assert f"No seed in {tmp_path / last / 'summary.json'}" in printed.err
    seeds = [line[23:28].strip() for line in printed.out.splitlines()[1:6]]
    assert seeds == ["0", "1", "2", "3", "-"]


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
    ids = [store(tmp_path, number, photograph(rng)) for number in range(14)]
    shutil.copy(tmp_path / ids[13] / "episode.json", tmp_path / "latest.json")
    (tmp_path / ids[1] / "episode.json").write_text("{")
    (tmp_path / ids[2] / "top.png").unlink()
    (tmp_path / ids[3] / "episode.json").write_text("[]")
    cv2.imwrite(str(tmp_path / ids[4] / "top.png"), np.zeros((240, 320), np.uint8))
    change(tmp_path / ids[5], status=None)
    change(tmp_path / ids[6], started_at="2026-01-01T06:00:00")  # in which time zone?
    change(tmp_path / ids[7], photos={})
    record = tmp_path / ids[8] / "episode.json"
    record.write_text(record.read_text().replace('"status"', '"state"'))
    change(tmp_path / ids[9], photos={"top": None})  # nothing is wrong with this one
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 3)
    assert code == 0 and printed.err.count("Left out") == 8
    assert all(str(tmp_path / ids[number]) in printed.err for number in range(1, 9))
    assert len(printed.out.splitlines()) == 1 + 5


@pytest.mark.parametrize("latest", [True, False])
@pytest.mark.parametrize("lost", ["top.png", "episode.json", None])
def test_an_older_picture_does_not_speak_for_the_newest_episode(
    tmp_path, monkeypatch, capsys, modules, lost, latest
):
    """Here the one before is blurred. Nobody knows whether the lens was wiped since."""
    errors, module, _ = modules
    rng = np.random.default_rng(9)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(4)]
    ids += [
        store(tmp_path, 4, spoil(photograph(rng))),
        store(tmp_path, 5, photograph(rng)),
    ]
    if lost is None:  # it ended before the first photograph, so nothing newer exists
        change(tmp_path / ids[5], photos={"top": None})
    if latest:
        shutil.copy(tmp_path / ids[5] / "episode.json", tmp_path / "latest.json")
    if lost:
        (tmp_path / ids[5] / lost).write_text("{")
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == (2 if lost else 1) and len(printed.out.splitlines()) > 1 + 5
    assert ("could not be judged" in printed.err) == bool(lost)
    assert not lost or str(tmp_path / ids[5]) in printed.err.splitlines()[-1]


def test_a_record_cannot_lend_the_picture_of_another(
    tmp_path, monkeypatch, capsys, modules
):
    """Somebody copied an older record into the folder of the last episode."""
    errors, module, _ = modules
    rng = np.random.default_rng(10)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(5)]
    ids.append(store(tmp_path, 5, spoil(photograph(rng))))
    change(tmp_path / ids[5], photos={"top": {"path": f"{ids[4]}/top.png"}})
    change(tmp_path / ids[5], episode_id=ids[4])
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 1 and str(tmp_path / ids[5]) in printed.err


def test_pictures_of_another_width_are_not_compared(
    tmp_path, monkeypatch, capsys, modules
):
    """A margin of 64 pixels moves the prints, though the tiles are as many."""
    _, module, _ = modules
    rng = np.random.default_rng(11)
    for number in range(9):
        image = photograph(rng)
        if number < 4:
            image = cv2.copyMakeBorder(image, 0, 0, 64, 0, cv2.BORDER_REPLICATE)
        store(tmp_path, number, image)
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 0 and printed.err.count("other size") == 4
    assert "BLURRED" not in printed.out


@pytest.mark.parametrize("side", [40, 80])
def test_a_picture_without_neighbours_cannot_be_judged(
    tmp_path, monkeypatch, capsys, modules, side
):
    _, module, _ = modules
    for number in range(5):
        store(tmp_path, number, photograph(np.random.default_rng(12))[:side, :side])
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 2 and "No two tiles side by side" in printed.err


def test_a_fault_of_the_tool_is_no_alarm(tmp_path, monkeypatch, capsys, modules):
    """Python ends with 1 after an error, and 1 means BLURRED."""
    _, module, _ = modules

    def broken(*args):
        raise RuntimeError("Out of memory")

    store(tmp_path, 0, photograph(np.random.default_rng(13)))
    monkeypatch.setattr(cv2, "cvtColor", broken)
    monkeypatch.setattr(sys, "argv", ["watch_pictures.py", str(tmp_path)])
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(module.__file__, run_name="__main__")
    assert stop.value.code == 2 and "Out of memory" in capsys.readouterr().err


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
