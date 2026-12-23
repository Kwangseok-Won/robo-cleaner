"""The link to the simulator. Spec: docs/spec/sim.md.

So far it only puts the arm into the scene. The functions that run an episode (reset,
advance and capture in docs/software.md) come with task W01 of docs/wbs.md.
"""

import warnings
from pathlib import Path

import mujoco

from robo_cleaner.config import ROOT, load_config

ARM = ROOT / "models" / "robotstudio_so101" / "so101.xml"
SCENE = ROOT / "scenes" / "desk_v0.xml"

# The arm gets no prefix. That matters only to a model that is saved to a file.
warnings.filterwarnings("ignore", "Attaching a spec with an empty prefix")


def load_spec(scene: Path = SCENE) -> mujoco.MjSpec:
    """Put the arm on the body arm_mount of a scene that holds no robot.

    An include of the arm in the scene file would look for its meshes in the wrong
    folder. The names in the arm stay as its own file gives them.
    """
    spec = mujoco.MjSpec.from_file(str(scene))
    mount = spec.body("arm_mount")
    if mount is None:
        raise ValueError(f"{scene} has no body arm_mount to put the arm on")
    arm = mujoco.MjSpec.from_file(str(ARM))
    mount.add_frame().attach_body(arm.body("base"), "", "")
    for name, joints in load_config()["posture_rad"].items():
        # The joints of the arm come first. MuJoCo leaves the blocks after them where
        # the scene puts them.
        spec.add_key(name=name, qpos=joints, ctrl=joints)
    return spec


def load_model(scene: Path = SCENE) -> mujoco.MjModel:
    """Compile the scene with the arm and the start postures standby and ready."""
    return load_spec(scene).compile()
