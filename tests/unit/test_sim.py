"""U-11: load_model puts the arm of models/ into the scene of scenes/ (docs/tests.md).

Written before the code, but by the coding agent and not by QA. One comparison was wrong
and was corrected after the first run. QA has to review this file.
"""

import mujoco
import numpy as np
import pytest

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import ARM, SCENE, load_model

# D06, interface 5: six joint targets, always in this order.
JOINTS = [
    "shoulder_pan",
    "shoulder_lift",
    "elbow_flex",
    "wrist_flex",
    "wrist_roll",
    "gripper",
]


@pytest.fixture(scope="module")
def model():
    return load_model()


def test_scene_file_holds_no_robot():
    # Day 10 deck, page 10: the scene file is the workplace only.
    alone = mujoco.MjModel.from_xml_path(str(SCENE))
    assert alone.nu == 0
    assert (alone.jnt_type == mujoco.mjtJoint.mjJNT_FREE).all()  # the blocks


def test_arm_joints_come_first(model):
    assert [model.joint(i).name for i in range(6)] == JOINTS
    assert list(model.jnt_qposadr[:6]) == list(range(6))
    assert [model.actuator(i).name for i in range(model.nu)] == JOINTS


def test_arm_keeps_the_numbers_of_its_own_file(model):
    alone = mujoco.MjModel.from_xml_path(str(ARM))
    for name in JOINTS:
        np.testing.assert_array_equal(model.joint(name).range, alone.joint(name).range)
        for field in ("gainprm", "biasprm", "forcerange", "ctrlrange"):
            joined, own = model.actuator(name), alone.actuator(name)
            np.testing.assert_array_equal(getattr(joined, field), getattr(own, field))
    for field in ("timestep", "integrator", "cone", "impratio", "iterations"):
        assert getattr(model.opt, field) == getattr(alone.opt, field)


def test_config_holds_the_sizes_of_the_scene(model):
    # D06: the controller takes these sizes from the settings file, because a ruler can
    # measure them. In the simulation they must be the sizes of the scene.
    config = load_config()
    desk = model.geom("desk")
    assert desk.pos[2] + desk.size[2] == pytest.approx(config["desk_top_m"])
    assert set(config["block_size_m"]) == {"long", "tall", "square"}
    for shape, size in config["block_size_m"].items():
        blocks = [
            geom
            for geom in map(model.geom, range(model.ngeom))
            if geom.name.startswith(f"block_{shape}_")
        ]
        assert blocks
        for block in blocks:
            assert list(2 * block.size) == pytest.approx(size)
    for name in ("bin_right", "bin_left"):
        body, floor = model.body(name), model.geom(f"{name}_floor")
        walls = [
            geom
            for geom in map(model.geom, range(model.ngeom))
            if geom.bodyid[0] == body.id and geom.id != floor.id
        ]
        assert body.pos[2] == pytest.approx(config["desk_top_m"])
        assert list(2 * floor.size[:2]) == pytest.approx([config["bin_inside_m"]] * 2)
        assert 2 * floor.size[2] == pytest.approx(config["bin_floor_height_m"])
        tops = [wall.pos[2] + wall.size[2] for wall in walls]
        assert tops == pytest.approx([config["bin_wall_height_m"]] * 4)


@pytest.mark.parametrize("name", ["standby", "ready"])
def test_start_posture_moves_only_the_arm(model, name):
    # docs/behavior.md: an episode starts in standby or in ready.
    joints = load_config()["posture_rad"][name]
    key = model.key(name)
    assert list(key.qpos[:6]) == joints
    assert list(key.ctrl) == joints
    np.testing.assert_array_equal(key.qpos[6:], model.qpos0[6:])


def test_scene_without_a_place_for_the_arm_is_refused(tmp_path):
    scene = tmp_path / "bare.xml"
    scene.write_text("<mujoco><worldbody/></mujoco>")
    with pytest.raises(ValueError, match="arm_mount"):
        load_model(scene)
