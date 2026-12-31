"""The link to the simulator. Spec: docs/spec/sim.md.

So far it only puts the arm into the scene. The functions that run an episode (reset,
advance and capture in docs/software.md) come with task W01 of docs/wbs.md.
"""

import math
import warnings
from pathlib import Path

import mujoco

from robo_cleaner.config import ROOT, load_config

ARM = ROOT / "models" / "robotstudio_so101" / "so101.xml"
SCENE = ROOT / "scenes" / "desk_v0.xml"

BLACK = 0.3  # brightness, 0 to 1, below which a part of the arm is a motor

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


class ArmView:
    """Draw how the arm looks from a camera, in one posture.

    The model of the arm is known, and its joints tell their angles. Nothing of the
    scene is in it. Perception compares it with the arm in a photograph.
    """

    def __init__(self):
        spec = mujoco.MjSpec.from_file(str(ARM))
        spec.body("base").pos[2] += load_config()["desk_top_m"]
        spec.worldbody.add_camera(name="eye")
        spec.visual.map.znear = 0.01
        spec.visual.global_.offwidth = spec.visual.global_.offheight = 2048
        self._model = spec.compile()
        self._data = mujoco.MjData(self._model)
        # The black motors, whatever the colour of the printed parts is
        colors = self._model.mat_rgba[self._model.geom_matid]
        self._motors = colors[:, :3].max(axis=1) < BLACK
        self._far = self._model.vis.map.zfar * self._model.stat.extent
        self._size = self._renderer = None

    def bend(self, joints):
        """Take the posture of these joint angles, shoulder_pan to gripper."""
        self._data.qpos[:] = joints
        return self

    def __call__(self, camera, lens):
        """Two pictures: metres along the axis of the camera, 0 where no arm is, and
        whether a motor is there.

        camera and lens: see robo_cleaner.perception.lens.
        """
        view = self._model.camera("eye")
        view.pos[:] = camera[:3, 3]
        axes = camera[:3, :3] * (1, -1, -1)  # as MuJoCo counts them
        mujoco.mju_mat2Quat(view.quat, axes.ravel())
        view.fovy[0] = 2 * math.degrees(math.atan(lens.height / 2 / lens.focal))
        mujoco.mj_forward(self._model, self._data)
        if self._size != (lens.height, lens.width):
            self.close()
            self._size = lens.height, lens.width
            self._renderer = mujoco.Renderer(self._model, *self._size)
            self._renderer.enable_depth_rendering()
        self._renderer.update_scene(self._data, camera="eye")
        depth = self._renderer.render().copy()
        depth[depth > 0.99 * self._far] = 0
        self._renderer.disable_depth_rendering()
        self._renderer.enable_segmentation_rendering()
        shapes = self._renderer.render()[..., 0]
        self._renderer.disable_segmentation_rendering()
        self._renderer.enable_depth_rendering()
        return depth, self._motors[shapes] & (depth > 0)

    def close(self):
        """Give the memory of the drawing back."""
        if self._renderer is not None:
            self._renderer.close()
        self._size = self._renderer = None
