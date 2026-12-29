"""C-01 and C-02 of docs/tests.md: the fixture of a seed and the 30-episode table."""

import csv
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

SETUP = load_config()["evaluation"]
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_layout
        import eval30
    return bin_layout, eval30


def build(layouts, layout):
    bins = layouts.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False, layout.occupied)
    before = model.key_qpos.copy(), model.body_pos.copy()
    layouts.arrange(model, layout)
    return model, before


def test_a_seed_gives_one_layout_under_every_condition(modules):
    layouts, _ = modules
    plain = layouts.draw(104)
    assert plain == layouts.draw(104) and plain != layouts.draw(105)
    for condition in layouts.CONDITIONS[1:]:
        other = layouts.draw(104, condition)
        assert replace(other, condition="layout", camera=plain.camera) == plain
        assert any(other.camera) == (condition == "camera")
    with pytest.raises(ValueError, match="condition"):
        layouts.draw(104, "fixed")


def test_every_layout_keeps_to_the_ranges(modules):
    layouts, _ = modules
    sites = dict(zip(layouts.bins.BIN_IDS, layouts.bins.TASK["sites_m"], strict=True))
    full = set()
    for seed in range(300):
        layout = layouts.draw(seed, "camera")
        for (x, y, turn), site, shift, limit in [
            (
                layout.tower,
                SETUP["tower_m"],
                *[SETUP[f"tower_{k}"] for k in ("shift_m", "turn_deg")],
            ),
            *[
                (place, sites[i], *[SETUP[f"bin_{k}"] for k in ("shift_m", "turn_deg")])
                for i, place in layout.bins.items()
            ],
        ]:
            assert np.abs(np.subtract((x, y), site)).max() <= shift
            assert abs(np.rad2deg(turn)) <= limit
        assert np.abs(layout.camera[:3]).max() <= SETUP["camera_shift_m"]
        assert np.abs(np.rad2deg(layout.camera[3:])).max() <= SETUP["camera_turn_deg"]
        assert layout.nearest_empty() not in layout.occupied
        full.add(layout.occupied)
    assert {(), (6, 7, 8)} <= full  # empty and full desks both occur


@pytest.mark.parametrize("seed", [100, 103, 113])
def test_arrange_moves_the_fixture_and_nothing_else(modules, seed):
    layouts, _ = modules
    layout = layouts.draw(seed, "camera")
    model, (keys, bodies) = build(layouts, layout)
    np.testing.assert_array_equal(model.key_qpos[:, :6], keys[:, :6])  # the arm
    moved = {
        model.body(i).name
        for i in range(model.nbody)
        if (model.body_pos[i] != bodies[i]).any()
    }
    assert moved == {"bin", "bin7", "bin8"}
    data = layouts.bins.start(model)
    np.testing.assert_allclose(data.body("box").xpos[:2], layout.tower[:2])
    for i in layout.occupied:
        np.testing.assert_allclose(
            data.body(f"stored_{i}").xpos[:2], layout.stored[i][:2]
        )
    # Every box only touches what carries it.
    allowed = [{"box", "support"}, {"support", "desk"}]
    allowed += [
        {f"stored_{i}", layouts.body_name(i) + "_floor"} for i in layout.occupied
    ]
    for contact in data.contact:
        pair = {model.geom(g).name for g in contact.geom}
        assert pair in allowed or not any("box" in n or "stored" in n for n in pair)


def test_the_tower_starts_from_its_place_in_the_scene(modules):
    layouts, _ = modules
    spec = layouts.bins.pick.load_spec(ROOT / "scenes/top_box.xml")
    for name in ("box", "support"):
        np.testing.assert_allclose(spec.body(name).pos[:2], SETUP["tower_m"])


def test_the_launcher_refuses_an_unknown_condition(tmp_path, monkeypatch, modules):
    layouts, _ = modules
    monkeypatch.chdir(tmp_path)
    assert ("fixed", *layouts.CONDITIONS) == run.CONDITIONS
    with pytest.raises(ValueError, match="condition"):
        run.main(0, condition="dark")
    assert not list(tmp_path.iterdir())


def test_the_same_fault_has_one_name(modules):
    _, table = modules
    assert table.kind("Off centre 5.77 mm") == table.kind("Off centre 6.1 mm")
    assert table.kind("Missing marker IDs: [8]") == "Missing marker IDs"
    assert table.kind("Lost grip at carry") == "Lost grip at carry"


@render
def test_the_table_repeats_the_verdict_of_the_judge(tmp_path, monkeypatch, modules):
    """Seed 100 settles a box. All bins of seed 103 are full, so it must stop."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    settled, full = (table.evaluate(seed, "layout") for seed in (100, 103))
    with Path("logs/results.csv").open(newline="") as stream:
        (verdict,) = csv.DictReader(stream)
    assert settled["episode_id"] == verdict["episode_id"]
    assert settled["outcome"] == verdict["outcome"] == "success"
    assert float(verdict["elapsed_s"]) == settled["elapsed_s"]
    assert settled["all"] == settled["settled"] == 1 and settled["attempts"] == 1
    assert full["outcome"] == "stop" and full["reason"] == table.FULL
    assert full["all"] == full["chosen"] == 1 and full["settled"] == ""
    assert full["attempts"] == 0 and full["elapsed_s"] == 0
    assert json.loads(Path("results/runs/latest.json").read_text())["status"] == "STOP"
