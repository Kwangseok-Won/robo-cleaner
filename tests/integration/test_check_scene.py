"""scripts/check_scene.py: only the geom called desk is the desk top."""

import sys

import mujoco as mj
import pytest

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_spec


@pytest.fixture
def check(monkeypatch, capsys):
    """Run the whole check on a changed scene. Returns the exit code and the lines."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.setattr(sys, "argv", ["check_scene.py"])
    import check_scene

    def run(spec):
        monkeypatch.setattr(check_scene, "load_model", lambda scene: spec.compile())
        code = check_scene.main()
        return code, capsys.readouterr().out.splitlines()

    return run


def touched_by(model, block):
    """Names of the geoms that a block touches after one second."""
    data, block = mj.MjData(model), model.geom(block).id
    mj.mj_step(model, data, round(1 / model.opt.timestep))
    mj.mj_forward(model, data)
    pairs = data.contact.geom[: data.ncon].tolist()
    return {model.geom(geom).name for pair in pairs if block in pair for geom in pair}


def test_the_scene_itself_passes(check):
    code, lines = check(load_spec())
    assert code == 0 and lines[0] == "5 0.5"
    assert all(line.startswith("PASS ") for line in lines[1:-1])


def test_a_body_called_desk_is_not_the_desk_top(check):
    """MuJoCo keeps the names of bodies and geoms apart, so both may be called desk."""
    spec, name = load_spec(), "block_square_0"
    x, y, _ = spec.body(name).pos
    mat = spec.worldbody.add_body(name="desk", pos=[x, y, 0.4])
    # Its top is 0.2 mm above the desk top, so the block no longer touches the desk.
    half = [0.03, 0.03, 0.0011]
    mat.add_geom(name="mat", type=mj.mjtGeom.mjGEOM_BOX, pos=[0, 0, -0.0009], size=half)
    assert touched_by(spec.compile(), name) == {name, "mat"}

    code, lines = check(spec)
    failed = [line for line in lines if line.startswith("FAIL ")]
    assert code == 1
    for state in ("as written", "standby", "ready"):
        assert f"FAIL {state}: 4 blocks rest on the desk" in failed
        # The report must not call the mat a desk either.
        other = f"FAIL {state}: contacts other than block on desk: "
        assert f"{other}[('{name}', 'body desk')]" in failed
    assert len(failed) == 6
