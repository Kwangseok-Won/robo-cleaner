"""docs/pilot.md: an error of the real world changes what it says and nothing else."""

import os
import sys
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT

NAMES = ("noise", "lens", "zero", "base", "soft", "mass", "worn", "height", "smudge")
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_errors
        import eval30
    return bin_errors, eval30


@pytest.fixture(scope="module")
def plain(modules, tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(tmp_path_factory.mktemp("plain"))
        return modules[1].evaluate(1003, "layout")


@render
@pytest.mark.parametrize("name", NAMES)
def test_no_error_gives_the_same_episode(modules, plain, tmp_path, monkeypatch, name):
    errors, table = modules
    assert tuple(errors.ERRORS) == NAMES
    monkeypatch.chdir(tmp_path)
    row = table.evaluate(1003, "layout", (name, 0.0))
    changed = {key for key in row if row[key] != plain[key]}
    assert changed == {"episode_id", "error"} and row["error"] == f"{name} 0"


def disturbed(errors, name, size, seed=5):
    """The compiled scene before and after, as the fields that may differ."""
    bins = errors.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False)
    fields = (
        "actuator_gainprm",
        "actuator_biasprm",
        "geom_pos",
        "geom_friction",
        "body_mass",
        "body_inertia",
        "body_pos",
    )
    before = {field: getattr(model, field).copy() for field in fields}
    errors.prepare(seed, name, size)[0](model)
    changed = {f for f in fields if (getattr(model, f) != before[f]).any()}
    return model, before, changed


def test_a_wrong_joint_zero_moves_the_arm_joints_only(modules):
    errors, _ = modules
    model, before, changed = disturbed(errors, "zero", 0.5)
    assert changed == {"actuator_biasprm"}
    offsets = np.rad2deg(
        (model.actuator_biasprm - before["actuator_biasprm"])[:, 0]
        / model.actuator_gainprm[:, 0]
    )
    assert (offsets[:5] != 0).all() and np.abs(offsets).max() < 2 and offsets[5] == 0
    twice, start, _ = disturbed(errors, "zero", 1.0)
    np.testing.assert_allclose(
        twice.actuator_biasprm[:, 0] - start["actuator_biasprm"][:, 0],
        2 * (model.actuator_biasprm[:, 0] - before["actuator_biasprm"][:, 0]),
    )


def test_a_misplaced_arm_shifts_all_desk_markers_together(modules):
    errors, _ = modules
    model, before, changed = disturbed(errors, "base", 0.003)
    assert changed == {"geom_pos"}
    shift = model.geom_pos - before["geom_pos"]
    moved = np.flatnonzero(shift.any(axis=1))
    tags = errors.bins.pick.DESK_TAGS
    assert {model.geom(g).name for g in moved} == {f"marker_{n}" for n in tags}
    np.testing.assert_allclose(np.linalg.norm(shift[moved], axis=1), 0.003)
    assert np.ptp(shift[moved], axis=0).max() < 1e-12


@pytest.mark.parametrize("size", [-0.002, 0.002])
def test_an_arm_at_a_wrong_height_only_moves_its_base(modules, size):
    errors, _ = modules
    model, before, changed = disturbed(errors, "height", size)
    assert changed == {"body_pos"}
    shift = model.body_pos - before["body_pos"]
    (moved,) = np.flatnonzero(shift.any(axis=1))
    assert model.body(moved).name == "base"
    np.testing.assert_allclose(shift[moved], [0, 0, size])


def test_a_heavier_box_is_the_same_as_one_built_that_heavy(modules, monkeypatch):
    """MuJoCo derives how hard a contact pushes back from the mass it compiles."""
    errors, _ = modules
    bins = errors.bins
    model, _, changed = disturbed(errors, "mass", 1.0)
    assert changed == {"body_mass", "body_inertia"}
    build = mj.MjSpec.compile

    def heavier(spec):
        spec.geom("box").mass *= 2
        return build(spec)

    monkeypatch.setattr(mj.MjSpec, "compile", heavier)
    expected = bins.build("apriltag", bins.BIN_IDS, True, False)
    for name in dir(expected):
        value = getattr(expected, name)
        if isinstance(value, np.ndarray) and value.dtype.kind in "fiu":
            np.testing.assert_allclose(
                getattr(model, name), value, rtol=1e-12, err_msg=name
            )


@pytest.mark.parametrize(
    ("name", "size", "field", "factor"),
    [
        ("soft", 0.9, "actuator_gainprm", 0.1),
        ("mass", 0.5, "body_mass", 1.5),
        ("worn", 0.5, "geom_friction", 0.5),
    ],
)
def test_the_size_is_a_share_of_the_true_value(modules, name, size, field, factor):
    errors, _ = modules
    model, before, _ = disturbed(errors, name, size)
    now, then = getattr(model, field), before[field]
    differs = (now != then).any(axis=tuple(range(1, now.ndim)))
    assert differs.any() and not differs.all()
    np.testing.assert_allclose(
        now[differs][then[differs] != 0], factor * then[differs][then[differs] != 0]
    )


def test_noise_and_lens_spoil_only_the_photograph(modules):
    errors, _ = modules
    grey = np.full((480, 640, 3), 128, np.uint8)
    noisy = errors.prepare(5, "noise", 10)[1]
    first, second = noisy(grey), noisy(grey)
    assert abs(first.std() - 10) < 0.5 and (first != second).any()

    dots = grey.copy()
    dots[238:242, 318:322] = dots[20:24, 20:24] = 255
    bent = errors.prepare(5, "lens", 1)[1](dots)
    assert (bent[239:241, 319:321] > 200).all()  # the middle stays
    assert (bent[20:24, 20:24] != dots[20:24, 20:24]).any()  # the corner moves
    assert errors.prepare(5, "zero", 1)[1] is None


def test_a_smudge_softens_one_place_of_every_photograph(modules):
    errors, _ = modules
    rows, columns = np.indices((480, 640)) // 5 % 2
    board = np.repeat((255 * (rows ^ columns))[..., None], 3, axis=2).astype(np.uint8)
    x, y, radius = errors.SETUP["smudge_px"]
    spoil = errors.prepare(5, "smudge", 1)[1]
    seen = spoil(board)
    np.testing.assert_array_equal(seen, spoil(board))
    near = np.s_[y - 10 : y + 10, x - 10 : x + 10]
    assert np.ptp(seen[near].astype(int)) < 0.7 * np.ptp(board[near].astype(int))
    far = np.hypot(*(np.indices((480, 640)) - np.array([y, x])[:, None, None]))
    outside = far > 1.5 * radius
    np.testing.assert_array_equal(seen[outside], board[outside])
    np.testing.assert_array_equal(errors.prepare(5, "smudge", 0)[1](board), board)


WRONG = [
    (("magic", "1"), "Unknown error: magic"),
    (("zero", "-1"), "Size of zero is not from 0 to inf: -1"),
    (("zero", "inf"), "Size of zero is not from 0 to inf: inf"),
    (("zero", "nan"), "Size of zero is not from 0 to inf: nan"),
    (("height", "-inf"), "Size of height is not from -inf to inf: -inf"),
    (("lens", "1.2"), "Size of lens is not from 0 to 1: 1.2"),
    (("soft", "1.2"), "Size of soft is not from 0 to 1: 1.2"),
    (("worn", "1.2"), "Size of worn is not from 0 to 1: 1.2"),
    (("smudge", "2"), "Size of smudge is not from 0 to 1: 2"),
]


@pytest.mark.parametrize(("error", "reason"), WRONG)
def test_a_wrong_error_is_refused_before_writing(tmp_path, monkeypatch, error, reason):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=reason):
        run.main(0, error=(error[0], float(error[1])))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("error", "reason"), [*WRONG, (("zero", "much"), "could not convert")]
)
def test_a_wrong_error_leaves_an_older_table_alone(
    modules, tmp_path, monkeypatch, capsys, error, reason
):
    _, table = modules
    monkeypatch.chdir(tmp_path)
    Path("older.csv").write_text("the only copy", encoding="utf-8")
    words = ["eval30.py", "--out", "older.csv", "--error", *error]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        table.main()
    assert stop.value.code == 2 and reason in capsys.readouterr().err
    assert Path("older.csv").read_text(encoding="utf-8") == "the only copy"
    assert len(list(tmp_path.iterdir())) == 1
