"""Find the blocks and the bins with one plain camera that stands still.

scripts/pick_poc.py moves a block whose pose is written in the scene file. A real robot
has no such file. It has one colour camera, fixed above the desk (eye-to-hand). A depth
camera is not available. This script has two halves that share only colour pictures and
their exposure, joint readings and joint commands:

  World       plays reality. It moves the camera away from the pose in the scene file,
              places blocks and bins at random, and keeps the truth for the check.
  Controller  the functions below it. They get the arm model on its own (so101.xml), the
              pictures, the exact intrinsics (a real camera needs a lens calibration for
              them) and the joint readings. They never get the scene.

The colours below identify patches for pose measurements only. No transfer is planned.
The controller finds the camera with printed markers, in two steps:

  1. Once, when the camera is mounted and before the blocks lie there. The gripper holds
     a marker card by its handle and shows it to the camera in 16 postures. The corners
     in the pictures and the joint readings give the pose of the camera and of the card
     (12 unknowns). The same pictures show four markers that somebody stuck on the desk,
     so the controller also learns where they are. Only the printed square on the card
     has to be measured by hand.
  2. In every later picture. The desk markers give the camera pose again. A camera that
     was bumped after step 1 does no harm.

Every marker has to be where a real one could be. The script stops when the card floats
or hits something, and when a desk marker floats, hangs over the edge or lies under a
thing.

A single picture does not tell how far away a thing is, so something else must be known.
The blocks stand on the desk. The script takes the coloured patches of one picture and
looks for the box that fits the outline of each patch, in two ways:

  known sizes    somebody measured the blocks once with a ruler, one size per colour.
  unknown sizes  the picture has to tell the sides and the height as well.

A bin has a pale floor of known size. Its walls hide a strip of the floor, so the script
fits the part that the walls leave visible.

The light of a room changes. The white paper of the markers sets the exposure and shows
the colour of the light. A longer picture shows the dark sides and the shade, a shorter
one what lies in the sun. scripts/compare_lights.py tries this in many kinds of light.

Confidence measures how well the known size fits each block or bin outline.
scripts/compare_things.py tries other shapes with the same hue.

Usage (from the repository root):
    uv run --locked python scripts/find_blocks.py
    uv run --locked python scripts/find_blocks.py --layouts 20 --bump --tag 4x4
It draws pictures, so it needs a graphics context. On Linux without a screen, set
MUJOCO_GL=egl or start it with xvfb-run -a.
"""

import argparse
from dataclasses import dataclass
from functools import cache
from itertools import permutations

import cv2
import mujoco as mj
import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import ARM, load_spec

VIEW = "top"
WIDTH, HEIGHT = 640, 480
FOVY = 50.0  # degrees. The calibration of a real camera gives the intrinsic matrix.
DESK_TOP = 0.40  # The arm stands on the desk, so this is the height of its own foot.
PAN = np.array([0.0388, 0.0])  # D03 workspace origin, metres
PERIOD = 0.02  # D06 provisional control cycle, seconds
TIP = "gripperframe"
JAWS = "gripper", "moving_jaw_so101_v1"

TAGS = {
    "apriltag": cv2.aruco.DICT_APRILTAG_36h11,
    "4x4": cv2.aruco.DICT_4X4_50,
}
CARD_TAG, DESK_TAGS = 7, (1, 2, 3, 4)
CARD, MARK = 0.080, 0.060  # white card and the black square on it, metres
CARD_AHEAD = 0.050  # card centre in front of the fingertip, metres
HANDLE = np.array([0.045, 0.020, 0.015])  # it lies between the jaws, metres
BETWEEN_JAWS = -0.0121  # middle of the handle along the closing axis of the tip, metres
CORNERS = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]]) * MARK / 2
DESK_MARK = 0.050  # black square of a marker on the desk, metres
PAPER = 0.0001  # thickness of a printed marker, metres
WHITE = 0.9  # brightness of its paper, where 1 is a perfect white
# Pan, lift, elbow, wrist flex, wrist roll in radians. The card stays inside the picture
# when the camera is up to 22 mm and 2.2 degrees away from its planned pose. On the way
# from the folded arm through all of them and back, it touches nothing.
POSTURES = np.array(
    [
        [0.09, -1.74, 1.07, -0.34, 0.09],
        [-0.20, -1.52, 0.28, 0.72, -0.70],
        [-1.06, -1.59, -0.48, 1.58, -0.82],
        [-0.50, -1.42, -0.60, 1.49, -0.72],
        [-1.08, -1.70, -0.44, 1.48, 0.11],
        [-0.09, -1.15, -0.43, 1.25, 0.80],
        [-0.01, -1.48, -0.46, 1.36, 0.51],
        [-0.01, -1.38, -0.07, 1.02, 0.85],
        [0.93, -1.54, -0.46, 1.47, 0.98],
        [1.04, -1.48, -0.63, 1.61, 0.69],
        [1.01, -1.71, -0.32, 1.40, -0.11],
        [-0.52, -0.34, 1.21, -0.45, 0.36],
        [-0.40, 0.25, 1.05, -1.15, -0.41],
        [0.45, 0.53, 1.05, -1.52, -0.63],
        [0.12, -0.90, 1.35, -1.57, -0.04],
        [0.34, -0.02, 1.09, -0.83, 0.63],
    ]
)
HOLD = 0.0  # gripper angle at which both jaws touch the handle, radians

HUES = {  # OpenCV hue ranges, 0 to 179
    "red": ((0, 8), (172, 179)),
    "green": ((45, 80),),
    "blue": ((100, 125),),
}
STRONG, FADED = 140, 60  # saturation of a block, and of its edge, 0 to 255
BIN_SIDE = 0.110  # inner side of a bin, metres
BIN_WALL, BIN_FLOOR = 0.030, 0.005  # top of its walls and of its floor above the desk
SQUARE = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * BIN_SIDE / 2
MIN_PIXELS = 300  # smaller patches are not a block. The smallest top has about 1,280.
MIN_FLOOR = 3000  # a bin floor has about 7,600 pixels in the top picture
ARM_MARGIN = 10  # pixels. Wrong joint zeros move the arm in the picture.
DARK = 14  # brightness, 0 to 255, below which the noise hides the colour
BURNT = 240  # brightness above which a colour may be cut off
SHUTTER = 0.5  # longest exposure of the camera, enough for the lamp. Then it amplifies.
BOX = np.array([[a, b, c] for a in (-0.5, 0.5) for b in (-0.5, 0.5) for c in (0, 1)])
DIRECTIONS = np.array(
    [[np.cos(a), np.sin(a)] for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)]
)
CLOSE = 1.5  # pixels. An outline fits a box in a direction when it is this close.
SURE = 0.8  # confidence threshold for the measurement benchmark
MAX_ERROR = 0.005  # D03 provisional limit for the position of an object, metres

BLOCKS = (
    "block_long_0",
    "block_tall_0",
    "block_long_1",
    "block_tall_1",
    "block_square_0",
)
# Visible hues let the camera test associate patches with calibration objects.
BINS = {"bin_right": "red", "bin_left": "green"}
SHAPE_HUES = {"long": "red", "tall": "green", "square": "blue"}
BLOCK_HUES = {name: SHAPE_HUES[name.split("_")[1]] for name in BLOCKS}
SIZES = {
    SHAPE_HUES[shape]: tuple(size)
    for shape, size in load_config()["block_size_m"].items()
}
WAYS = {  # where the camera pose comes from, and the sizes of the blocks if known
    "scene file, known sizes": ("scene file", SIZES),
    "card once, known sizes": ("card once", SIZES),
    "desk markers, known sizes": ("desk markers", SIZES),
    "desk markers, unknown sizes": ("desk markers", None),
}
MAIN = "desk markers, known sizes"


@dataclass(frozen=True)
class Light:
    """How the light of a room differs from the lamp in the scene file."""

    level: float = 1.0  # brightness of everything
    color: tuple = (1.0, 1.0, 1.0)
    sky: float = 1.0  # light from all sides, which also fills the shadows
    sky_color: tuple | None = None  # if it is not the colour of the lamp
    lamp: tuple | None = None  # another place for the lamp, metres
    power: float = 1.0  # brightness of the lamp alone
    shade: str = ""  # the BOARDS that keep the lamp off a part of the desk


BOARDS = {  # above the camera: middle and half size of every board, metres
    "half": [((0.34, 0.17), (0.5, 0.4))],  # the side of the left bin is in the shade
    "window": [  # only the middle of the desk is in the sun, the markers are not
        ((-0.189, -0.233), (0.5, 1.033)),
        ((0.880, -0.233), (0.5, 1.033)),
        ((0.346, -0.767), (0.035, 0.5)),
        ((0.346, 0.300), (0.035, 0.5)),
    ],
}
# How a webcam (sRGB) that is set for a lamp of 5,000 K shows 3,000 K and 10,000 K.
WARM, COLD = (1.0, 0.80, 0.54), (0.65, 0.77, 1.0)
LIGHTS = {
    "lamp": Light(),
    "night": Light(level=0.05),
    "dim": Light(level=0.25),
    "bright": Light(level=2.0),
    "glaring": Light(level=4.0),
    "warm": Light(color=WARM),
    "cold": Light(color=COLD),
    "warm and dim": Light(level=0.3, color=WARM),
    "window at the side": Light(sky=0.35, lamp=(0.2, -1.5, 1.25), power=2.2),
    "window behind": Light(sky=0.35, lamp=(-1.3, 0.2, 1.25), power=2.2),
    "half in shade": Light(sky=0.35, power=1.5, shade="half"),
    "sun on the blocks": Light(sky=0.35, power=1.5, shade="window"),
    "warm lamp, cold shade": Light(
        color=WARM, sky=0.35, sky_color=COLD, power=1.5, shade="half"
    ),
    "cold window, warm room": Light(
        color=COLD, sky=0.35, sky_color=WARM, lamp=(0.2, -1.5, 1.25), power=2.2
    ),
}


def intrinsics() -> np.ndarray:
    focal = HEIGHT / (2 * np.tan(np.deg2rad(FOVY) / 2))
    center = (WIDTH - 1) / 2, (HEIGHT - 1) / 2
    return np.array([[focal, 0, center[0]], [0, focal, center[1]], [0, 0, 1]])


K = intrinsics()


def rigid(rotation, position) -> np.ndarray:
    pose = np.eye(4)
    pose[:3, :3], pose[:3, 3] = rotation, position
    return pose


def from_vector(vector) -> np.ndarray:
    return rigid(cv2.Rodrigues(np.asarray(vector[:3], float))[0], vector[3:])


def to_vector(pose) -> np.ndarray:
    return np.r_[cv2.Rodrigues(pose[:3, :3])[0].ravel(), pose[:3, 3]]


@cache
def scene_file() -> mj.MjSpec:
    """The scene as it is written. Every World changes its own copy."""
    return load_spec()


def camera_pose(data, view=VIEW) -> np.ndarray:
    """The true pose, x right, y down, z forward."""
    camera = data.camera(view)
    return rigid(camera.xmat.reshape(3, 3) @ np.diag([1, -1, -1]), camera.xpos)


@cache
def planned_camera() -> np.ndarray:
    """The camera pose that the scene file gives. Only a comparison may use it."""
    model = scene_file().copy().compile()
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    return camera_pose(data)


# --- World: the code from here to the Controller section may use the truth. ---


def random_layout(rng, bins) -> dict:
    """Draw x, y and yaw of the five blocks under the conditions of docs/scene.md."""
    half = 0.06
    while True:
        radius = np.sqrt(rng.uniform(0.130**2, 0.225**2, 400))
        angle = np.deg2rad(rng.uniform(-50, 50, 400))
        free = PAN + radius[:, None] * np.column_stack([np.cos(angle), np.sin(angle)])
        outside = np.maximum(np.abs(free[:, None] - bins) - half, 0)
        free = free[np.linalg.norm(outside, axis=2).min(axis=1) >= 0.037]
        spots = []
        while len(free) and len(spots) < len(BLOCKS):
            spots.append(free[0])
            free = free[np.linalg.norm(free - free[0], axis=1) >= 0.100]
        if len(spots) == len(BLOCKS):
            yaws = np.deg2rad(rng.uniform(-90, 90, len(BLOCKS)))
            return {
                name: (*spot, yaw)
                for name, spot, yaw in zip(BLOCKS, spots, yaws, strict=True)
            }


def print_marker(spec, name, dictionary, tag, margin) -> None:
    """Add a material with one marker on paper. Margin is card side by marker side."""
    words = cv2.aruco.getPredefinedDictionary(dictionary)
    side = (words.markerSize + 2) * 60
    border = [round(side * (margin - 1) / 2)] * 4
    marker = cv2.aruco.generateImageMarker(words, tag, side)
    image = cv2.copyMakeBorder(marker, *border, cv2.BORDER_CONSTANT, value=255)
    kind, size = mj.mjtTexture.mjTEXTURE_2D, image.shape[0]
    texture = spec.add_texture(
        name=name, type=kind, width=size, height=size, nchannel=3
    )
    texture.data = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB).tobytes()
    paper = spec.add_material(name=name, rgba=[WHITE, WHITE, WHITE, 1])
    paper.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = name


def check_stickers(model, data) -> None:
    """Stop when a marker floats, sticks out over the edge or lies under a thing."""
    desk, line = data.geom("desk"), np.zeros(6)
    top = desk.xpos[2] + model.geom("desk").size[2]
    for number in DESK_TAGS:
        sticker = data.geom(f"desk{number}")
        half = model.geom_size[sticker.id]
        corners = sticker.xpos + (BOX * [2, 2, 0] * half) @ sticker.xmat.reshape(3, 3).T
        inside = np.abs(corners - desk.xpos)[:, :2] <= model.geom("desk").size[:2]
        flat = np.abs(corners[:, 2] - top) <= PAPER
        gaps = [
            mj.mj_geomDistance(model, data, sticker.id, geom, 0.01, line)
            for geom in range(model.ngeom)
            if geom not in (sticker.id, desk.id, model.geom("floor").id)
        ]
        if not (inside.all() and flat.all()) or min(gaps) <= 0:
            raise RuntimeError(
                f"Desk marker {number} floats, hangs over an edge or is covered."
            )


class World:
    """Reality for one seed. The same seed gives the same camera, layout and joints."""

    def __init__(
        self,
        seed,
        tag="apriltag",
        *,
        card=False,
        bump=False,
        moved=True,
        zero_deg=0.0,
        light="lamp",
        extra=None,
    ):
        """Hold the card, bump the camera after the calibration, or edit the scene."""
        rng = np.random.default_rng(seed)
        shift = rng.uniform(-1, 1, 3) * [0.02, 0.02, 0.01] * moved
        tilt = np.deg2rad(rng.uniform(-2, 2, 3)) * moved
        self.zero = np.append(np.deg2rad(rng.normal(0, zero_deg, 5)), 0)
        bins = np.array([[0.07, -0.17], [0.07, 0.17]])
        bins += rng.uniform(-0.015, 0.015, (2, 2)) * moved
        layout = random_layout(rng, bins)
        spec = scene_file().copy()
        if card:  # Park all blocks just inside the far edge for calibration.
            desk = spec.geom("desk")
            x = desk.pos[0] + desk.size[0] - 0.05
            layout = {n: (x, 0.15 * i - 0.30, 0) for i, n in enumerate(BLOCKS)}
        spots = [[-0.05, -0.19], [-0.05, 0.19], [0.35, -0.19], [0.35, 0.19]]
        spots += rng.uniform(-0.01, 0.01, (4, 2))
        turns = np.deg2rad(rng.uniform(-10, 10, 4))
        shift = shift + rng.uniform(-0.01, 0.01, 3) * bump
        tilt = tilt + np.deg2rad(rng.uniform(-1, 1, 3)) * bump
        self.rng = np.random.default_rng([seed, card])
        plan, quat, camera = planned_camera(), np.zeros(4), spec.camera(VIEW)
        axes = cv2.Rodrigues(tilt)[0] @ plan[:3, :3] @ np.diag([1, -1, -1])
        mj.mju_mat2Quat(quat, axes.ravel())
        camera.pos, camera.quat = plan[:3, 3] + shift, quat
        for name, spot in zip(BINS, bins, strict=True):
            body = spec.body(name)
            body.pos = [*spot, body.pos[2]]
        for name, (x, y, yaw) in layout.items():
            turn = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            body = spec.body(name)
            body.pos, body.quat = [x, y, body.pos[2]], turn
        for number, spot, turn in zip(DESK_TAGS, spots, turns, strict=True):
            print_marker(spec, f"desk{number}", TAGS[tag], number, 1.25)
            half = DESK_MARK * 1.25 / 2
            spec.worldbody.add_geom(
                name=f"desk{number}",
                type=mj.mjtGeom.mjGEOM_BOX,
                size=[half, half, PAPER / 2],
                pos=[*spot, DESK_TOP + PAPER / 2],
                quat=[np.cos(turn / 2), 0, 0, np.sin(turn / 2)],
                material=f"desk{number}",
                contype=0,
                conaffinity=0,
            )
        if card:
            self._hold_card(spec, TAGS[tag])
        for kind, boards in BOARDS.items():
            for number, (middle, half) in enumerate(boards):
                spec.worldbody.add_geom(
                    name=f"{kind}{number}",
                    type=mj.mjtGeom.mjGEOM_BOX,
                    size=[*half, 0.005],
                    pos=[*middle, 1.8],
                    rgba=[1, 1, 1, 0],
                    contype=0,
                    conaffinity=0,
                )
        if extra is not None:
            extra(spec)
        self.model = spec.compile()
        self.data = mj.MjData(self.model)
        self.steps = round(PERIOD / self.model.opt.timestep)
        self.card = card
        self.start("standby")
        check_stickers(self.model, self.data)
        self.renderer = mj.Renderer(self.model, HEIGHT, WIDTH)
        lamp, head = self.model.light(0), self.model.vis.headlight
        self.lamp = lamp.pos.copy(), lamp.dir.copy(), lamp.diffuse.copy()
        self.sky = head.diffuse.copy(), head.ambient.copy()
        self.set_light(light)

    def set_light(self, name) -> None:
        """Change the light of the room. The controller sees it only in its pictures."""
        self.light, lamp = LIGHTS[name], self.model.light(0)
        lamp.pos, lamp.dir = self.lamp[:2]
        if self.light.lamp:
            ahead = np.array([0.15, 0, 0.42]) - self.light.lamp
            lamp.pos, lamp.dir = self.light.lamp, ahead / np.linalg.norm(ahead)
        for kind, boards in BOARDS.items():
            for number in range(len(boards)):
                self.model.geom(f"{kind}{number}").rgba[3] = self.light.shade == kind
        mj.mj_forward(self.model, self.data)

    @staticmethod
    def _hold_card(spec, dictionary) -> None:
        """Put a card with one marker into the gripper, its handle between the jaws."""
        print_marker(spec, "card", dictionary, CARD_TAG, CARD / MARK)
        spec.add_material(name="wood", rgba=[0.8, 0.7, 0.5, 1])
        site, plate = spec.site(TIP), np.array([CARD, CARD, 0.002])
        turn = site.quat / np.linalg.norm(site.quat)  # so101.xml writes 1 0 1 0
        front = BETWEEN_JAWS + (HANDLE[2] + plate[2]) / 2  # glued on top of the handle
        for name, size, center, material in (
            ("card", plate, [CARD_AHEAD, 0, front], "card"),
            ("handle", HANDLE, [0.0075, 0, BETWEEN_JAWS], "wood"),
        ):
            place = np.zeros(3)
            mj.mju_rotVecQuat(place, np.array(center), turn)
            site.parent.add_geom(
                name=name,
                type=mj.mjtGeom.mjGEOM_BOX,
                size=size / 2,
                pos=site.pos + place,
                quat=turn,
                material=material,
                mass=0.01,
            )

    def _check_card(self) -> None:
        """Stop when the card hits a thing, or when card, handle and jaws do not touch.

        It measures distances, because the foot of the arm has no contacts in the model.
        """
        model, data = self.model, self.data
        card, handle = model.geom("card").id, model.geom("handle").id

        def gap(part, geom):
            return mj.mj_geomDistance(model, data, part, geom, 0.1, np.zeros(6))

        # Card and handle lie within 80 mm of the middle of the card.
        away = np.linalg.norm(data.geom_xpos - data.geom_xpos[card], axis=1)
        for geom in np.flatnonzero(away < model.geom_rbound + 0.08):
            owner = model.body(model.geom_bodyid[geom]).name
            if owner in (*JAWS, "camera_mount"):
                continue
            if min(gap(card, geom), gap(handle, geom)) <= 0:
                thing = model.geom(geom).name or f"a part of {owner}"
                raise RuntimeError(f"The marker card hits {thing}.")
        loose = 1000 * gap(card, handle)
        if abs(loose) > 0.5:
            raise RuntimeError(f"The marker card floats {loose:.1f} mm off its handle.")
        for jaw in JAWS:
            mine = model.geom_bodyid == model.body(jaw).id
            hard = np.flatnonzero(mine & (model.geom_contype > 0))
            apart = 1000 * min(gap(handle, g) for g in hard if g not in (card, handle))
            if abs(apart) > 1:
                raise RuntimeError(
                    f"The jaws do not hold the marker card: {apart:.1f} mm between its"
                    f" handle and {jaw}"
                )

    def start(self, key) -> None:
        mj.mj_resetDataKeyframe(self.model, self.data, self.model.key(key).id)
        self.data.qpos[:6] += self.zero
        self.data.ctrl[:] += self.zero
        mj.mj_forward(self.model, self.data)

    def move(self, joints, seconds, wait=0.3) -> None:
        """Follow a smooth joint command with the actuators, then wait."""
        begin, goal = self.data.ctrl.copy(), np.asarray(joints) + self.zero
        cycles = round(seconds / PERIOD)
        for cycle in range(1, cycles + round(wait / PERIOD) + 1):
            u = min(cycle / cycles, 1.0)
            self.data.ctrl[:] = begin + u * u * (3 - 2 * u) * (goal - begin)
            mj.mj_step(self.model, self.data, self.steps)
            if self.card:
                self._check_card()
        mj.mj_forward(self.model, self.data)

    def joints(self) -> np.ndarray:
        """Joint readings. An unknown zero error of each joint stays in them."""
        return self.data.qpos[:6] - self.zero

    def photo(self, view=VIEW, noise=2.0, exposure=1.0, count=1) -> np.ndarray:
        """A slightly blurred colour picture with a noise of two levels.

        Twice the exposure gives twice the brightness, and 255 is the end. The camera
        cannot open longer than SHUTTER. It amplifies the rest, and the noise grows. The
        mean of several pictures (count) has less noise.
        """
        noise = noise * (max(exposure / SHUTTER, 1) / count) ** 0.5
        light, head = self.light, self.model.vis.headlight
        lamp = exposure * light.level * light.power * np.array(light.color)
        sky = exposure * light.level * light.sky
        sky = sky * np.array(light.sky_color or light.color)
        self.model.light(0).diffuse = self.lamp[2] * lamp
        head.diffuse[:], head.ambient[:] = self.sky[0] * sky, self.sky[1] * sky
        self.renderer.update_scene(self.data, view)
        color = cv2.GaussianBlur(self.renderer.render().astype(np.float32), (0, 0), 0.7)
        color = np.clip(color + self.rng.normal(0, noise, color.shape), 0, 255)
        return color.astype(np.uint8)

    def camera(self) -> np.ndarray:
        """The true camera pose. For the check only."""
        return camera_pose(self.data)

    def close(self) -> None:
        """No more pictures. The physics goes on."""
        self.renderer.close()


# --- Controller: pictures, intrinsics, joint readings and the arm model only. ---


@dataclass(eq=False)
class Found:
    kind: str  # colour of a block, or colour of a bin floor
    center: np.ndarray  # metres, in the frame of the arm's desk
    height: float  # metres above the desk
    size: tuple  # long and short side, metres
    yaw: float  # direction of the long side, radians, modulo pi
    covered: bool = False  # the arm touches it in the picture and may hide a part of it
    confidence: float = 1.0  # 0 to 1, how well its outline fits what is known about it


@dataclass(eq=False)
class Outline:
    """The convex outline of a coloured patch in the picture of one camera."""

    camera: np.ndarray
    pixels: np.ndarray
    reach: np.ndarray  # how far it goes in each of the DIRECTIONS, pixels
    clear: np.ndarray  # False for the directions in which the arm may cut it off


def arm_model(ready=None) -> mj.MjModel:
    """The arm at the height of the desk and nothing else.

    Ready is the posture from which scripts/pick_poc.py starts to solve a waypoint.
    """
    spec = mj.MjSpec.from_file(str(ARM))
    if ready is not None:
        spec.add_key(name="ready", qpos=ready, ctrl=ready)
    base = spec.body("base")
    base.pos[2] += DESK_TOP
    return spec.compile()


def tip_pose(arm, joints) -> np.ndarray:
    data = mj.MjData(arm)
    data.qpos[:6] = joints
    mj.mj_kinematics(arm, data)
    return rigid(data.site(TIP).xmat.reshape(3, 3), data.site(TIP).xpos)


@dataclass(eq=False)
class View:
    picture: np.ndarray  # colours, well exposed in the light and in the shade
    markers: dict  # corners in pixels of every marker, by its number
    exposure: float


def paper_color(picture, corners) -> np.ndarray:
    """Colour of the white paper of one marker."""
    middle, mask = corners.mean(axis=0), np.zeros(picture.shape[:2], np.uint8)
    card = np.round(middle + 1.2 * (corners - middle)).astype(np.int32)
    cv2.fillConvexPoly(mask, card, 1)
    return np.percentile(picture[mask > 0], 80, axis=0)


def steady(photo, exposure) -> np.ndarray:
    """The mean of up to 16 pictures. The more a camera amplifies, the more it needs."""
    return photo(exposure=exposure, count=int(np.clip(exposure / SHUTTER, 1, 16)))


def choose_exposure(photo, tag):
    """Exposure at which white paper just fits into the picture, and that picture.

    Nothing without a gloss is brighter than white paper. A webcam often changes its
    exposure in steps of two only, so this does the same.
    """
    step, picture = 0, None
    for _ in range(12):
        picture = steady(photo, 2.0**step)
        markers = find_markers(picture, TAGS[tag])
        paper = [paper_color(picture, corners).max() for corners in markers.values()]
        if not paper:
            step += 1 if picture.mean() < 60 else -1
        elif max(paper) > 255 * WHITE:
            step -= 1
        elif max(paper) < 255 * WHITE * 0.49:
            step += 1
        else:
            return 2.0**step, picture, markers
    raise RuntimeError("No exposure shows the paper of a marker.")


def take_view(photo, tag) -> View:
    """Three pictures as one, with the colours that they would have under white light.

    The first one is right for the paper of the markers. The second one, four times
    longer, shows the dark sides and the shade. The third one, four times shorter, shows
    blocks in the sun while the markers lie in the shade. A longer picture is not used
    where it is burnt out, nor close to that. The paper is white, so its colour is the
    colour of the light.
    """
    exposure, middle, markers = choose_exposure(photo, tag)
    short, long = steady(photo, exposure / 4), steady(photo, exposure * 4)
    picture = short
    for longer in (middle, long):
        burnt = (longer.max(axis=2) >= BURNT).astype(np.uint8)
        burnt = cv2.dilate(burnt, np.ones((5, 5)))[..., None] > 0
        picture = np.where(burnt, picture, longer)
    picture = whiten(picture, middle, markers)
    # Where several pictures show a marker, the first one has the sharpest corners.
    others = {**find_markers(short, TAGS[tag]), **find_markers(long, TAGS[tag])}
    return View(picture, {**others, **markers}, exposure)


def whiten(picture, lit_paper, markers) -> np.ndarray:
    """The picture as white light would show it. Lit_paper shows the paper best."""
    paper = np.array([paper_color(lit_paper, corners) for corners in markers.values()])
    lit = paper[paper.max(axis=1) >= paper.max() / 2].mean(axis=0)
    picture = picture * (lit.max() / lit)
    # A colour that is too bright now gets darker. Cutting it off would change its hue.
    picture = picture / np.maximum(picture.max(axis=2, keepdims=True) / 255, 1)
    return picture.astype(np.uint8)


def find_markers(color, dictionary, *, unique=False) -> dict:
    """Four corners in pixels of every marker, by its number."""
    options = cv2.aruco.DetectorParameters()
    options.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_APRILTAG
    options.perspectiveRemovePixelPerCell = 10  # far markers are only 30 pixels wide
    options.perspectiveRemoveIgnoredMarginPerCell = 0.3
    words = cv2.aruco.getPredefinedDictionary(dictionary)
    corners, ids, _ = cv2.aruco.ArucoDetector(words, options).detectMarkers(
        cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    )
    if not len(corners):
        return {}
    if unique and len(np.unique(ids)) != len(ids):
        raise ValueError("Duplicate marker ID")
    # This method counts from the corner of the first pixel, K from its centre.
    corners = np.reshape(corners, (-1, 4, 2)) - 0.5
    return dict(zip(np.ravel(ids).tolist(), corners.astype(float), strict=True))


def find_small_markers(color, dictionary, wanted) -> dict:
    """Look for markers that find_markers missed, in a picture of twice the size.

    A cell of a small marker is only three pixels wide. Whether the detector reads it
    then depends on where the edges of the cells fall between the pixels.
    """
    large = cv2.resize(color, None, None, 2, 2, cv2.INTER_CUBIC)
    found = find_markers(large, dictionary, unique=True)
    # Pixel centres, not pixel corners, have whole numbers in both pictures.
    return {i: (found[i] + 0.5) / 2 - 0.5 for i in wanted if i in found}


def least_squares(residual, x, step, soft=np.inf):
    """Damped least squares with a numeric Jacobian: the solution and its errors.

    Errors far above soft lose their pull, so a hidden part of an outline does no harm.
    """

    def cost(error):
        if np.isinf(soft):
            return error @ error
        return soft**2 * np.log1p((error / soft) ** 2).sum()

    error, damping = residual(x), 1e-3
    for _ in range(60):
        jacobian = np.column_stack(
            [(residual(x + move) - error) / step for move in np.eye(len(x)) * step]
        )
        weight = 1 / (1 + (error / soft) ** 2)
        normal = jacobian.T @ (weight[:, None] * jacobian)
        damped = normal + damping * np.diag(np.diag(normal)) + 1e-9 * np.eye(len(x))
        change = -np.linalg.solve(damped, jacobian.T @ (weight * error))
        trial = residual(x + change)
        if cost(trial) < cost(error):
            x, error, damping = x + change, trial, damping / 5
        else:
            damping *= 5
        if np.linalg.norm(change) < 1e-8 or damping > 1e9:
            break
    return x, error


def in_picture(camera, points) -> np.ndarray:
    """Pixels where a camera sees points of the world."""
    view = (points - camera[:3, 3]) @ camera[:3, :3]
    return view[..., :2] / view[..., 2:] * K[0, 0] + K[:2, 2]


def solve_camera(tips, corners):
    """Camera pose that explains every corner, and the residual in pixels.

    The closed form of AX = XB starts the search. Least squares over the camera pose and
    the card pose in the gripper then lowers the error in the pictures.
    """
    tips, corners = np.array(tips), np.array(corners)
    cards = []
    for corner in corners:
        _, turn, position = cv2.solvePnP(
            CORNERS, corner, K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE
        )
        cards.append(rigid(cv2.Rodrigues(turn)[0], position.ravel()))
    # The camera stands still and the hand moves, so the inverse tip poses go in.
    back = np.linalg.inv(tips)
    camera = rigid(
        *(
            np.squeeze(part)
            for part in cv2.calibrateHandEye(
                list(back[:, :3, :3]),
                list(back[:, :3, 3]),
                [card[:3, :3] for card in cards],
                [card[:3, 3] for card in cards],
                method=cv2.CALIB_HAND_EYE_PARK,
            )
        )
    )

    def residual(x):
        poses = tips @ from_vector(x[6:])
        points = np.einsum("nij,kj->nki", poses[:, :3], np.c_[CORNERS, np.ones(4)])
        return (in_picture(from_vector(x[:6]), points) - corners).ravel()

    start = np.r_[to_vector(camera), to_vector(back[0] @ camera @ cards[0])]
    x, error = least_squares(residual, start, 1e-6)
    return from_vector(x[:6]), float(np.sqrt(2 * np.mean(error**2)))


def arm_in_picture(arm, joints, camera) -> np.ndarray:
    """Mask of the pixels that the arm may cover, from the joint readings."""
    data, mask = mj.MjData(arm), np.zeros((HEIGHT, WIDTH), np.uint8)
    data.qpos[:6] = joints
    mj.mj_kinematics(arm, data)
    for geom in np.flatnonzero(arm.geom_type == mj.mjtGeom.mjGEOM_MESH):
        mesh = arm.geom_dataid[geom]
        first = arm.mesh_vertadr[mesh]
        points = arm.mesh_vert[first : first + arm.mesh_vertnum[mesh]]
        points = points @ data.geom_xmat[geom].reshape(3, 3).T + data.geom_xpos[geom]
        pixels = np.round(in_picture(camera, points)).astype(np.int32)
        cv2.fillConvexPoly(mask, cv2.convexHull(pixels), 1)
    return cv2.dilate(mask, np.ones((2 * ARM_MARGIN + 1,) * 2)) > 0


def tinted(hue, ranges) -> np.ndarray:
    return np.logical_or.reduce([(hue >= a) & (hue <= b) for a, b in ranges])


def find_outlines(photo, camera, arm_mask, limits=None) -> dict:
    """Outlines of the strongly coloured patches in one picture, by colour.

    At the edge of a block the colour fades into the colour of the desk. So a patch
    starts from the strong pixels and grows by up to two pixels while the hue stays.
    Limits holds the hues, the strong and the faded saturation of every colour.
    """
    hue, saturation, value = cv2.split(cv2.cvtColor(photo, cv2.COLOR_RGB2HSV))
    limits = limits or {name: (ranges, STRONG, FADED) for name, ranges in HUES.items()}
    outlines = {}
    for name, (ranges, full, least) in limits.items():
        tint = tinted(hue, ranges)
        strong = (tint & (saturation >= full) & (value >= DARK)).astype(np.uint8)
        strong = cv2.morphologyEx(strong, cv2.MORPH_OPEN, np.ones((3, 3)))
        near = cv2.dilate(strong, np.ones((5, 5))) > 0
        faded = near & tint & (saturation >= least) & (value >= DARK)
        patches = ((strong > 0) | faded).astype(np.uint8)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(patches)
        outlines[name] = []
        for label in np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= MIN_PIXELS) + 1:
            rows, columns = np.nonzero(labels == label)
            hull = cv2.convexHull(np.c_[columns, rows].astype(np.int32))[:, 0]
            along = DIRECTIONS @ hull.T
            u, v = hull[along.argmax(axis=1)].T
            reach = along.max(axis=1) + 0.5  # from the pixel's centre to its edge
            outlines[name].append(
                Outline(camera, hull.astype(float), reach, ~arm_mask[v, u])
            )
    return outlines


def box_corners(box) -> np.ndarray:
    """Corners of a box on the desk: x, y, direction, two sides, height."""
    x, y, yaw, *size = box
    turn = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
    corners = BOX * size
    return np.c_[corners[:, :2] @ turn.T + [x, y], DESK_TOP + corners[:, 2]]


def fit_box(outlines, size=None):
    """The box on the desk that fits the outlines, its mean cost, and the confidence.

    A box of known size has a place, a direction, and one offset in pixels for an edge
    that looks sharp or soft. Without a size, two sides and the height are unknown too.
    The confidence is the share of the directions in which the outline fits. It is lower
    when the arm may hide more than a quarter of the outline.
    """
    first = outlines[0]
    clear = np.concatenate([outline.clear for outline in outlines])
    reach = np.concatenate([outline.reach for outline in outlines])

    def residual(x):
        box, offset = (x, 0) if size is None else ([*x[:3], *size], 1000 * x[3])
        corners = box_corners(box)
        fitted = [
            (DIRECTIONS @ in_picture(outline.camera, corners).T).max(axis=1)
            for outline in outlines
        ]
        return (np.concatenate(fitted) + offset - reach) * clear

    middle = DESK_TOP + (0.02 if size is None else size[2] / 2)
    flat = on_plane(first.camera, first.pixels, middle)[:, :2]
    center, sides, angle = cv2.minAreaRect((flat * 1000).astype(np.float32))
    more = [*sides, 40] if size is None else [0]
    best = None
    for turn in (0,) if size is None else (0, np.pi / 2):
        start = np.array([*center, 0, *more]) / 1000
        start[2] = np.deg2rad(angle) + turn
        x, error = least_squares(residual, start, 1e-5, soft=1.0)
        cost = float(np.log1p(error**2).sum() / max(clear.sum(), 1))
        if best is None or cost < best[1]:
            best = x, cost, fitting(error, 0 if size is None else 1000 * x[3], clear)
    x, cost, share = best
    return (x if size is None else np.r_[x[:3], size]), cost, share


def fitting(error, offset, clear) -> float:
    """Share of the directions in which an outline is close to what it should be.

    A soft edge moves an outline by a pixel. A larger offset would hide a wrong size.
    """
    error = error + clear * (np.clip(offset, -1, 1) - offset)
    close = clear & (np.abs(error) < CLOSE)
    return float(close.sum() / max(clear.sum(), 0.75 * len(clear)))


def find_blocks(photo, camera, arm, joints, sizes=None) -> list:
    """Every block in one picture. Sizes gives the size for each colour, if known."""
    outlines = find_outlines(photo, camera, arm_in_picture(arm, joints, camera))
    blocks = []
    for name, outline in ((n, o) for n in HUES for o in outlines[n]):
        box, _, confidence = fit_box([outline], sizes and sizes[name])
        x, y, yaw, a, b, height = box
        yaw, sides = (yaw, (a, b)) if a >= b else (yaw + np.pi / 2, (b, a))
        center = np.array([x, y, DESK_TOP + height / 2])
        covered = not outline.clear.all()
        blocks.append(Found(name, center, height, sides, yaw, covered, confidence))
    return blocks


def seen_floor(camera, x, y, yaw) -> np.ndarray:
    """Corners in the picture of the part of a bin floor that the walls do not hide."""
    turn = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
    flat = SQUARE @ turn.T + [x, y]
    floor, opening = (
        in_picture(camera, np.c_[flat, np.full(4, DESK_TOP + height)])
        for height in (BIN_FLOOR, BIN_WALL)
    )
    area, seen = cv2.intersectConvexConvex(
        floor.astype(np.float32), opening.astype(np.float32)
    )
    return seen[:, 0] if area > 0 else floor


def find_bins(photo, camera) -> list:
    """Every bin in one picture, by its pale floor of known size."""
    photo = cv2.GaussianBlur(photo, (0, 0), 1)  # noise changes a pale hue most
    hue, saturation, value = cv2.split(cv2.cvtColor(photo, cv2.COLOR_RGB2HSV))
    bins, clear = [], np.ones(len(DIRECTIONS), bool)
    for name in BINS.values():
        pale = tinted(hue, HUES[name]) & (saturation >= 40) & (saturation < 130)
        pale = (pale & (value >= DARK)).astype(np.uint8)
        pale = cv2.morphologyEx(pale, cv2.MORPH_OPEN, np.ones((5, 5)))
        pale = cv2.morphologyEx(pale, cv2.MORPH_CLOSE, np.ones((7, 7)))
        _, labels, stats, _ = cv2.connectedComponentsWithStats(pale)
        for label in np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= MIN_FLOOR) + 1:
            rows, columns = np.nonzero(labels == label)
            hull = cv2.convexHull(np.c_[columns, rows].astype(np.int32))[:, 0]
            reach = (DIRECTIONS @ hull.T).max(axis=1) + 0.5
            flat = on_plane(camera, hull, DESK_TOP + BIN_FLOOR)[:, :2]
            center, _, angle = cv2.minAreaRect((flat * 1000).astype(np.float32))

            def residual(x, reach=reach):
                seen = (DIRECTIONS @ seen_floor(camera, *x[:3]).T).max(axis=1)
                return seen + 1000 * x[3] - reach

            start = np.array([*center, 1000 * np.deg2rad(angle), 0]) / 1000
            x, error = least_squares(residual, start, 1e-5, soft=1.0)
            place = np.array([*x[:2], DESK_TOP + BIN_FLOOR])
            share, sides = fitting(error, 1000 * x[3], clear), (BIN_SIDE, BIN_SIDE)
            bins.append(Found(name, place, BIN_FLOOR, sides, x[2], confidence=share))
    return bins


def on_plane(camera, pixels, height) -> np.ndarray:
    """Where the lines of sight of pixels meet a level plane."""
    rays = (
        np.linalg.solve(K, np.c_[pixels, np.ones(len(pixels))].T).T @ camera[:3, :3].T
    )
    return camera[:3, 3] + rays * ((height - camera[2, 3]) / rays[:, 2])[:, None]


def calibrate(move, photo, joints, arm, tag):
    """Step 1: camera pose, desk marker corners, residual, postures that show the card.

    It gets three functions of the robot: follow joint angles, take a picture, and read
    the joints. The World that holds the truth stays outside.
    """
    tips, corners, sights, exposure = [], [], [], None
    for posture in POSTURES:
        move(np.append(posture, HOLD), 1.2)
        if exposure is None:
            exposure, *_ = choose_exposure(photo, tag)
        found = find_markers(steady(photo, exposure), TAGS[tag])
        sights += [(i, found[i]) for i in DESK_TAGS if i in found]
        if CARD_TAG in found:
            tips.append(tip_pose(arm, joints()))
            corners.append(found[CARD_TAG])
    if len(tips) < 8:
        raise RuntimeError(f"The card was seen in {len(tips)} postures only.")
    camera, pixels = solve_camera(tips, corners)
    desk = {
        i: np.median(
            [on_plane(camera, p, DESK_TOP) for j, p in sights if i == j], axis=0
        )
        for i in {i for i, _ in sights}
    }
    return camera, desk, pixels, len(tips)


def look_again(found, desk):
    """Step 2: camera pose from the desk markers in one view."""
    seen = [i for i in desk if i in found]
    if len(seen) < 2:
        raise RuntimeError("Fewer than two desk markers are in the picture.")
    _, turn, position = cv2.solvePnP(
        np.concatenate([desk[i] for i in seen]),
        np.concatenate([found[i] for i in seen]),
        K,
        None,
        flags=cv2.SOLVEPNP_ITERATIVE,
    )
    return np.linalg.inv(rigid(cv2.Rodrigues(turn)[0], position.ravel()))


# --- Check: compares both halves. ---


def check_corners(tag) -> None:
    """Read a drawn marker with known corners, in case OpenCV drops its half pixel."""
    words = cv2.aruco.getPredefinedDictionary(TAGS[tag])
    picture = np.full((240, 240, 3), 255, np.uint8)
    marker = cv2.aruco.generateImageMarker(words, CARD_TAG, 120)
    picture[60:180, 60:180] = marker[..., None]
    corners = find_markers(picture, TAGS[tag])[CARD_TAG]
    drawn = [[59.5, 59.5], [179.5, 59.5], [179.5, 179.5], [59.5, 179.5]]
    if np.abs(corners - drawn).max() > 0.1:
        raise RuntimeError(f"OpenCV puts the corners at {corners.tolist()}.")


def turn_between(a, b) -> float:
    """Angle between two undirected lines, degrees."""
    return float(abs((np.rad2deg(a - b) + 90) % 180 - 90))


def pair_up(world, blocks, near) -> dict:
    """The found block for every real one, so that the distances add up to the least.

    None is a missed block. A found one farther than near (metres) does not count.
    """

    def gap(name, item):
        if item is None:
            return 0
        return np.linalg.norm(item.center[:2] - world.data.geom(name).xpos[:2])

    match = {}
    for color in HUES:
        names = [name for name in BLOCKS if BLOCK_HUES[name] == color]
        found = [item for item in blocks if item.kind == color]
        found += [None] * (len(names) - len(found))
        ways = permutations(found, len(names))
        best = min(ways, key=lambda items: sum(map(gap, names, items, strict=True)))
        for name, item in zip(names, best, strict=True):
            match[name] = item if gap(name, item) <= near else None
    return match


def compare(world, blocks, bins, near=np.inf):
    """Position (mm), height (mm), direction (deg) error, and 1 for a covered block.

    A missed object is NaN. The second result counts things found where there are none.
    """
    rows, match = [], pair_up(world, blocks, near)
    for name in BLOCKS:
        geom, half, best = (
            world.data.geom(name),
            world.model.geom(name).size,
            match[name],
        )
        if best is None:
            rows.append((np.nan, np.nan, np.nan, 0))
            continue
        gap = np.linalg.norm(best.center[:2] - geom.xpos[:2])
        long_side = geom.xmat.reshape(3, 3)[:2, 0]
        direction = turn_between(best.yaw, np.arctan2(long_side[1], long_side[0]))
        square = half[0] == half[1]  # a square top has no long side
        height = abs(best.height - 2 * half[2])
        direction = np.nan if square else direction
        rows.append((1000 * gap, 1000 * height, direction, best.covered))
    for body, name in BINS.items():
        gaps = [
            np.linalg.norm(item.center[:2] - world.data.body(body).xpos[:2])
            for item in bins
            if item.kind == name
        ]
        rows.append((1000 * min(gaps, default=np.nan), np.nan, np.nan, 0))
    real = sum(item is not None for item in match.values())
    real += len({item.kind for item in bins})
    return np.array(rows), len(blocks) + len(bins) - real


def draw(photo, camera, beliefs) -> np.ndarray:
    """Outline every object where each belief about the camera puts it."""
    canvas = photo.copy()
    for objects, color in beliefs:
        for item in objects:
            box = [*item.center[:2], item.yaw, *item.size, item.height]
            points = box_corners(box)
            if item.height == BIN_FLOOR:
                points = points[BOX[:, 2] == 1]
            pixels = np.round(in_picture(camera, points)).astype(np.int32)
            hull = cv2.convexHull(pixels)
            cv2.polylines(canvas, [hull], True, color, 2, cv2.LINE_AA)
    return canvas


def save(path, pictures) -> None:
    """Write pictures side by side to one PNG."""
    picture = cv2.cvtColor(np.hstack(pictures), cv2.COLOR_RGB2BGR)
    if not cv2.imwrite(str(path), picture):
        raise RuntimeError(f"Could not save {path}.")


def one_layout(seed, arm, args) -> dict:
    """Calibrate, look once, and compare. Returns the errors for every way to look."""
    world = World(seed, args.tag, card=True, zero_deg=args.zero, light=args.light)
    mounted, desk, pixels, seen = calibrate(
        world.move, world.photo, world.joints, arm, args.tag
    )
    pictures = []
    if args.picture:
        pictures = [world.photo("overview", noise=0, exposure=0.75 / world.light.level)]
    world.close()
    world = World(seed, args.tag, bump=args.bump, zero_deg=args.zero, light=args.light)
    view, joints = take_view(world.photo, args.tag), world.joints()
    truth = world.camera()
    poses = {
        "scene file": planned_camera(),
        "card once": mounted,
        "desk markers": look_again(view.markers, desk),
    }
    checks, found = {}, {}
    for way, (source, sizes) in WAYS.items():
        blocks = find_blocks(view.picture, poses[source], arm, joints, sizes)
        bins = find_bins(view.picture, poses[source])
        checks[way], extra = compare(world, blocks, bins)
        found[way] = blocks + bins
        if extra or np.isnan(checks[way][:, 0]).any():
            raise RuntimeError(f"layout {seed}: missed or invented an object.")
    off = {k: 1000 * np.linalg.norm(p[:3, 3] - truth[:3, 3]) for k, p in poses.items()}
    worst = {way: rows[:, 0].max() for way, rows in checks.items()}
    print(
        f"layout {seed}: card read in {seen} of {len(POSTURES)} postures,"
        f" {len(desk)} desk markers, corner residual {pixels:.2f} px"
    )
    for label, gaps in (("camera off", off), ("worst object", worst)):
        print(f"  {label} (mm): " + "; ".join(f"{k} {v:.1f}" for k, v in gaps.items()))
    if args.picture:
        beliefs = (
            (found["scene file, known sizes"], (255, 0, 160)),
            (found[MAIN], (0, 40, 40)),
        )
        # No noise, for a smaller file.
        clean = world.photo(noise=0, exposure=0.75 / world.light.level)
        save(args.picture, [*pictures, draw(clean, truth, beliefs)])
    world.close()
    return checks


def middle_and_worst(values) -> str:
    """Median and maximum, in two columns."""
    return f"{np.median(values):7.2f} {np.max(values):7.2f}" if len(values) else ""


def report(layouts, strict=True) -> None:
    """Report pose errors for all layouts and check the main calibration method."""
    print(f"{'':43}position (mm)     height (mm)  direction (deg)")
    print(f"{'camera pose and blocks':39} median     max  median     max     max")
    for way in WAYS:
        rows = np.array([layout[way] for layout in layouts])
        gap, height, turn, covered = np.concatenate(rows[:, : len(BLOCKS)]).T
        bins = rows[:, len(BLOCKS) :, 0].ravel()
        tail = f"{middle_and_worst(height)} {np.nanmax(turn):7.2f}"
        print(f"{way:27} {len(gap):4} blocks {middle_and_worst(gap)} {tail}")
        if way == MAIN:
            touched = gap[covered > 0]
            print(f"{'  near the arm':27} {len(touched):4} {middle_and_worst(touched)}")
        if WAYS[way][1]:
            print(f"{'':27} {len(bins):4} bins   {middle_and_worst(bins)}")
    if not strict:
        print("Measured only, because the joints were given a zero error on purpose")
        return
    worst = max(layout[MAIN][:, 0].max() for layout in layouts)
    if worst > 1000 * MAX_ERROR:
        raise RuntimeError(f"An object is {worst:.1f} mm away from its true place.")
    print("PASS one plain camera, known sizes: every object within 5 mm")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=5, help="random layouts to try")
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    parser.add_argument("--tag", choices=TAGS, default="apriltag")
    parser.add_argument(
        "--zero", type=float, default=0.0, help="joint zero errors, std dev in deg"
    )
    parser.add_argument(
        "--bump", action="store_true", help="knock the camera after the calibration"
    )
    parser.add_argument("--light", choices=LIGHTS, default="lamp")
    parser.add_argument(
        "--picture",
        help="save the arm with the card and the last result to this PNG",
    )
    args, arm = parser.parse_args(), arm_model()
    check_corners(args.tag)
    seeds = range(args.first, args.first + args.layouts)
    layouts = [one_layout(seed, arm, args) for seed in seeds]
    report(layouts, strict=args.zero == 0)


if __name__ == "__main__":
    main()
