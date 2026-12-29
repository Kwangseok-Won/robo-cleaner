"""docs/ops_report.md: which part of the photographs lost its sharp edges."""

import csv
import json
import os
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
        summary = {"seed": seed, "episode_id": folder.name}
        (folder / "summary.json").write_text(json.dumps(summary))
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
    assert code == 3 and why in printed.out
    assert "D2-E2 (x 240 to 400, y 80 to 160)" in printed.err
    assert "If this episode was safe, wipe the lens" in printed.err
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
    assert [line["state"] for line in lines] == ["BLURRED", "soft"]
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
    """The power went off while the last episode wrote it. One is that of another."""
    errors, module, _ = modules
    rng = np.random.default_rng(8)
    spoil = errors.prepare(0, "smudge", 1)[1]
    for number in range(4):
        store(tmp_path, number, photograph(rng), seed=number)
    last = store(tmp_path, 4, spoil(photograph(rng)), seed=4)
    (tmp_path / last / "summary.json").write_text('{"seed": 4, "bin')
    other = store(tmp_path, 9, photograph(rng), seed=9)
    summary = (tmp_path / other / "summary.json").read_text()
    shutil.rmtree(tmp_path / other)
    first = min(tmp_path.glob("*/summary.json"))
    first.write_text(summary)
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 3 and "BLURRED" in printed.err
    assert f"No seed in {tmp_path / last / 'summary.json'}" in printed.err
    seeds = [line[23:28].strip() for line in printed.out.splitlines()[1:6]]
    assert seeds == ["-", "1", "2", "3", "-"]


def test_a_covered_print_alone_is_named_and_raises_no_alarm(
    tmp_path, monkeypatch, capsys, modules
):
    _, module, _ = modules
    rng = np.random.default_rng(2)
    for number in range(5):
        store(tmp_path, number, photograph(rng, *["D5"] * (number == 4)))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    assert "Soft tiles in the last picture: D5 (x 240 to 320" in printed.out


def test_every_soft_tile_is_named(tmp_path, monkeypatch, capsys, modules):
    """Two tiles that do not touch are no smudge, but both need a look."""
    _, module, _ = modules
    rng = np.random.default_rng(14)
    for number in range(5):
        store(tmp_path, number, photograph(rng, *["A1", "F3"] * (number == 4)))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 0 and "BLURRED" not in printed.out + printed.err
    row, verdict = printed.out.splitlines()[-2:]
    assert all(f" {tile} " in row and f"{tile} (x " in verdict for tile in ("A1", "F3"))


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
    assert code == 0 and "BLURRED" not in printed.out and "Soft" not in printed.out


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
    ids = [store(tmp_path, number, photograph(rng)) for number in range(12)]
    (tmp_path / ids[3] / "top.png").unlink()
    change(tmp_path / ids[3], status="STOP", stop_reason="No empty bin")
    cv2.imwrite(str(tmp_path / ids[4] / "top.png"), np.zeros((240, 320), np.uint8))
    change(tmp_path / ids[5], photos={"top": None})  # it ended before a photograph
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 3)
    lines = printed.out.splitlines()
    assert code == 0 and not printed.err and len(lines) == 1 + 11
    assert lines[4].startswith("  4  ") and "  STOP    no top.png  " in lines[4]
    assert lines[4].endswith("  No empty bin")  # it still counts as a stop
    assert lines[5].startswith("  5  ") and lines[5].endswith("  other size")

    # Without a date nobody knows which one is the newest or among the usual ones.
    (tmp_path / ids[6] / "episode.json").write_text("{")
    (tmp_path / ids[7] / "episode.json").write_text("[]")
    change(tmp_path / ids[8], status=None)
    change(tmp_path / ids[9], started_at="2026-01-01T09:00:00")  # in which time zone?
    change(tmp_path / ids[10], photos={})
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 3)
    assert code == 2 and printed.err.count("Left out") == 5
    verdict = printed.err.splitlines()[-1]
    assert all(str(tmp_path / name) in verdict for name in ids[6:11])
    assert len(printed.out.splitlines()) == 1 + 6


@pytest.mark.parametrize("lost", ["top.png", "episode.json", None])
def test_an_older_picture_does_not_speak_for_the_newest_episode(
    tmp_path, monkeypatch, capsys, modules, lost
):
    """Here the one before is blurred. Nobody knows whether the lens was wiped since."""
    errors, module, _ = modules
    rng = np.random.default_rng(9)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(6)]
    cv2.imwrite(str(tmp_path / ids[4] / "top.png"), spoil(photograph(rng)))
    if lost is None:  # it ended before the first photograph, so nothing newer exists
        change(tmp_path / ids[5], photos={"top": None})
    else:
        (tmp_path / ids[5] / lost).write_text("{")
    out = tmp_path.parent / f"{tmp_path.name}.csv"
    options = (tmp_path, "--usual", 1, 4, "--out", out)
    code, printed = watch(monkeypatch, capsys, module, *options)
    assert code == (2 if lost else 3) and "BLURRED" in printed.out
    assert out.exists() == (lost is None)  # the usual pictures may be wrong as well
    assert ("could not be judged" in printed.err) == bool(lost)
    assert not lost or str(tmp_path / ids[5]) in printed.err.splitlines()[-1]


@pytest.mark.parametrize(("start", "expected"), [("06", 2), ("04", 0)])
def test_an_episode_that_is_not_in_the_list_is_missed(
    tmp_path, monkeypatch, capsys, modules, start, expected
):
    """It was moved away, or it began a moment ago. An older note says nothing."""
    _, module, _ = modules
    rng = np.random.default_rng(17)
    ids = [store(tmp_path, number, photograph(rng)) for number in range(6)]
    note = json.loads((tmp_path / ids[5] / "episode.json").read_text())
    note |= {"episode_id": "moved", "started_at": f"2026-01-01T{start}:30:00+00:00"}
    (tmp_path / "latest.json").write_text(json.dumps(note))
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == expected
    missed = f"{tmp_path / 'moved'} is not in this list"
    assert (missed in printed.err) == (expected == 2)


def test_a_changed_start_does_not_hide_the_newest_episode(
    tmp_path, monkeypatch, capsys, modules
):
    """It is blurred, but its record says that it began before the one before."""
    errors, module, _ = modules
    rng = np.random.default_rng(19)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(5)]
    ids.append(store(tmp_path, 5, spoil(photograph(rng))))
    shutil.copy(tmp_path / ids[5] / "episode.json", tmp_path / "latest.json")
    code, _ = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 3
    change(tmp_path / ids[5], started_at="2026-01-01T03:30:00+00:00")
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 3)
    assert code == 2 and f"another start of {tmp_path / ids[5]}" in printed.err


def test_without_any_picture_nothing_is_compared(
    tmp_path, monkeypatch, capsys, modules
):
    _, module, _ = modules
    rng = np.random.default_rng(18)
    for number in range(5):
        (tmp_path / store(tmp_path, number, photograph(rng)) / "top.png").unlink()
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 2 and "There are 0 in" in printed.err


def test_no_other_picture_takes_the_place_of_a_lost_usual_one(
    tmp_path, monkeypatch, capsys, modules
):
    """The first smudged one would hide its own tiles from the comparison."""
    errors, module, _ = modules
    rng = np.random.default_rng(15)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(4)]
    ids += [store(tmp_path, number, spoil(photograph(rng))) for number in (4, 5)]
    (tmp_path / ids[1] / "top.png").unlink()
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 2 and "Number 2 of the usual pictures is missing" in printed.err
    assert str(tmp_path / ids[1]) in printed.err
    code, _ = watch(monkeypatch, capsys, module, tmp_path, "--usual", 3, 4)
    assert code == 3


def test_a_record_cannot_lend_the_picture_of_another(
    tmp_path, monkeypatch, capsys, modules
):
    """The path in it does not count. A copy of a whole record has the wrong date."""
    errors, module, _ = modules
    rng = np.random.default_rng(10)
    spoil = errors.prepare(0, "smudge", 1)[1]
    ids = [store(tmp_path, number, photograph(rng)) for number in range(5)]
    ids.append(store(tmp_path, 5, spoil(photograph(rng))))
    change(tmp_path / ids[5], photos={"top": {"path": f"{ids[4]}/top.png"}})
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 3 and str(tmp_path / ids[5]) in printed.err
    older = (tmp_path / ids[1] / "episode.json").read_text()
    (tmp_path / ids[5] / "episode.json").write_text(older)
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == 2 and str(tmp_path / ids[5]) in printed.err.splitlines()[-1]


@pytest.mark.parametrize("doubt", ["no record", "same start", None])
def test_the_order_has_to_be_certain(tmp_path, monkeypatch, capsys, modules, doubt):
    """Ctrl+C leaves a photograph without a record. Older outputs do not count."""
    _, module, _ = modules
    rng = np.random.default_rng(16)
    ids = [store(tmp_path, number, photograph(rng)) for number in range(6)]
    older = tmp_path / f"legacy-{ids[0]}/top.png"
    older.parent.mkdir()
    older.write_bytes((tmp_path / ids[0] / "top.png").read_bytes())
    if doubt == "no record":
        (tmp_path / ids[5] / "episode.json").unlink()
    elif doubt:
        change(tmp_path / ids[5], started_at="2026-01-01T04:00:00+00:00")
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 1, 4)
    assert code == (2 if doubt else 0) and "legacy" not in printed.err
    assert ("nobody knows the date of" in printed.err) == bool(doubt)
    assert not doubt or str(tmp_path / ids[5]) in printed.err.splitlines()[-1]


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
    assert code == 2 and "Number 1 of the usual pictures is missing" in printed.err
    code, printed = watch(monkeypatch, capsys, module, tmp_path, "--usual", 5, 8)
    assert code == 0 and printed.out.count("other size") == 4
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


@pytest.mark.parametrize("usual", [(0, 2), (2, 1), (1, 3), (1, 12), (3, 3), (2, 3)])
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
    assert ("Soft tiles" in printed.out) == (named is not None)
    assert named is None or f"last picture: {named} " in printed.out
