"""docs/pilot.md: an error of the real world changes what it says and nothing else."""

import os
import sys

import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT

NAMES = ("noise", "lens", "zero", "base", "soft", "mass", "worn")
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


@pytest.mark.parametrize("size", [0.2, 0.5, 1.0])
def test_mass_refreshes_contact_weights_before_the_first_step(modules, size):
    errors, _ = modules
    model = errors.bins.build("apriltag", errors.bins.BIN_IDS, True, False)
    box = model.body("box")
    mass = box.mass.copy()
    inertia = box.inertia.copy()
    weights = model.body_invweight0.copy()
    dof_weights = model.dof_invweight0.copy()
    factor = 1 + size
    weights[box.id] /= factor
    first = box.dofadr[0]
    dof_weights[first : first + 6] /= factor

    errors.prepare(200, "mass", size)[0](model)

    np.testing.assert_allclose(box.mass, mass * factor)
    np.testing.assert_allclose(box.inertia, inertia * factor)
    np.testing.assert_allclose(box.subtreemass, box.mass)
    np.testing.assert_allclose(model.body_invweight0, weights)
    np.testing.assert_allclose(model.dof_invweight0, dof_weights)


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


@pytest.mark.parametrize("error", [("magic", 1.0), ("zero", -1.0), ("zero", np.inf)])
def test_an_unknown_error_is_refused_before_writing(tmp_path, monkeypatch, error):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="Unknown error"):
        run.main(0, error=error)
    assert not list(tmp_path.iterdir())
