"""Find the blocks and the bins with the top camera, with no pose from the simulator.

scripts/pick_poc.py moves a block whose pose is written in the scene file. A real robot
has no such file. This script has two halves that share only pictures, joint readings
and joint commands:

  World       plays reality. It moves the top camera away from the pose in the scene
              file, places the blocks at random, and keeps the truth for the check.
  Controller  the functions below it. They get the arm model on its own (so101.xml), the
              colour and depth pictures, the intrinsics that a camera reports, and the
              joint readings. They never get the scene.

The controller finds the camera with printed markers, in two steps:

  1. Once, when the camera is mounted. The gripper holds a marker card and shows it to
     the camera in 16 postures. The corners in the pictures and the joint readings give
     the pose of the camera and of the card (12 unknowns). The same pictures show four
     markers that somebody stuck on the desk, so the controller also learns where they
     are. Nobody measures anything by hand.
  2. In every later picture. The desk markers give the camera pose again. A camera that
     was bumped after step 1 does no harm.

Then one colour and depth picture gives colour, centre, height and direction of every
block, and the centre of both bins.

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/find_blocks.py
    uv run --locked python scripts/find_blocks.py --layouts 20 --tag 4x4
It draws pictures, so it needs a graphics context. On Linux without a screen, set
MUJOCO_GL=egl or start it with xvfb-run -a.
"""

import argparse
from dataclasses import dataclass
from functools import cache

import cv2
import mujoco as mj
import numpy as np
from check_scene import DEFAULT_SCENE, arm_file

WIDTH, HEIGHT = 640, 480
FOVY = 50.0  # degrees. A real camera reports this as its intrinsic matrix.
DESK_TOP = 0.40  # The arm stands on the desk, so this is the height of its own foot.
PAN = np.array([0.0388, 0.0])  # D03 workspace origin, metres
PERIOD = 0.02  # D06 provisional control cycle, seconds
TIP = "gripperframe"

TAGS = {
    "apriltag": cv2.aruco.DICT_APRILTAG_36h11,
    "4x4": cv2.aruco.DICT_4X4_50,
}
CARD_TAG, DESK_TAGS = 7, (1, 2, 3, 4)
CARD, MARK = 0.080, 0.060  # white card and the black square on it, metres
CARD_AHEAD = 0.050  # card centre in front of the fingertip, metres
CORNERS = np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]]) * MARK / 2
DESK_MARK = 0.040  # black square of a marker on the desk, metres
# Pan, lift, elbow, wrist flex, wrist roll in radians. The card stays inside the picture
# when the camera is up to 22 mm and 2.2 degrees away from its planned pose.
POSTURES = np.array(
    [
        [-0.19, -1.15, 1.55, -1.21, 0.06],
        [0.26, -1.44, 1.54, -0.97, 0.46],
        [0.38, -0.78, 1.55, -0.70, 0.68],
        [0.05, -0.77, 1.12, -0.04, -0.11],
        [0.41, -0.84, 1.36, -0.44, -0.36],
        [-0.42, -0.62, 1.49, -0.88, 0.47],
        [-0.35, -0.17, 1.51, -1.57, -0.62],
        [0.10, -1.71, 1.59, -0.09, -0.35],
        [-0.03, -1.62, 0.75, 1.03, 0.15],
        [-0.49, -1.56, 0.41, 1.29, 0.35],
        [-0.58, -1.65, 0.67, 1.47, -0.11],
        [-0.53, -1.74, -0.06, 1.57, 0.07],
        [-0.01, -1.64, -0.01, 1.52, 0.63],
        [0.70, -1.62, 0.49, 1.57, 0.21],
        [0.47, -1.73, 0.30, 1.33, -0.19],
        [-0.35, -1.47, -0.10, 1.49, -0.73],
    ]
)
HOLD = 0.2  # gripper angle that holds the card, radians

HUES = {  # OpenCV hue ranges, 0 to 179
    "red": ((0, 8), (172, 179)),
    "green": ((45, 80),),
    "blue": ((100, 125),),
}
BIN_FLOOR = 0.005  # metres above the desk
MIN_PIXELS = 300  # smaller patches are not a block. The smallest top has about 1,280.
MAX_ERROR = 0.005  # D03 provisional limit for the position of an object, metres

BLOCKS = (
    "block_red_0",
    "block_green_0",
    "block_red_1",
    "block_green_1",
    "block_blue_0",
)
BINS = {"red": "bin_red", "green": "bin_green"}
SOURCES = "scene file", "card once", "desk markers"  # of the camera pose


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
    return mj.MjSpec.from_file(str(DEFAULT_SCENE))


def planned_camera() -> np.ndarray:
    """The camera pose that the scene file gives. Only a comparison may use it."""
    return rigid(np.diag([1.0, -1.0, -1.0]), scene_file().camera("top").pos)


# --- World: everything below this line until the controller knows the truth. ---


def random_layout(rng) -> dict:
    """Draw x, y and yaw of the five blocks under the conditions of docs/scene.md."""
    bins, half = np.array([[0.07, -0.17], [0.07, 0.17]]), 0.06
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
    """Add a material with one marker on white. Margin is card side by marker side."""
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
    spec.add_material(name=name).textures[mj.mjtTextureRole.mjTEXROLE_RGB] = name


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
        extra=None,
    ):
        """Hold the card, bump the camera after it was mounted, or edit the scene."""
        rng = np.random.default_rng(seed)
        shift = rng.uniform([-0.02, -0.02, -0.01], [0.02, 0.02, 0.01]) * moved
        tilt = np.deg2rad(rng.uniform(-2, 2, 3)) * moved
        self.zero = np.append(np.deg2rad(rng.normal(0, zero_deg, 5)), 0)
        layout = random_layout(rng)
        spots = [[-0.06, -0.19], [-0.06, 0.19], [0.41, -0.19], [0.41, 0.19]]
        spots += rng.uniform(-0.01, 0.01, (4, 2))
        turns = np.deg2rad(rng.uniform(-10, 10, 4))
        knock = rng.uniform(-0.01, 0.01, 3) * bump
        tilt = tilt + np.deg2rad(rng.uniform(-1, 1, 3)) * bump
        self.rng = np.random.default_rng([seed, card])
        self.stretch = 1 + rng.uniform(-0.02, 0.02)  # the whole depth picture is off
        spec = scene_file().copy()
        top = spec.camera("top")
        top.pos, quat = top.pos + shift + knock, np.zeros(4)
        mj.mju_mat2Quat(quat, cv2.Rodrigues(tilt)[0].ravel())
        top.quat = quat
        for name, (x, y, yaw) in layout.items():
            turn = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
            body, start = spec.body(name), 6 + 7 * BLOCKS.index(name)
            body.pos, body.quat = [x, y, body.pos[2]], turn
            for key in spec.keys:
                qpos = np.array(key.qpos)
                qpos[start : start + 2], qpos[start + 3 : start + 7] = (x, y), turn
                key.qpos = qpos
        for number, spot, turn in zip(DESK_TAGS, spots, turns, strict=True):
            print_marker(spec, f"desk{number}", TAGS[tag], number, 1.25)
            half = DESK_MARK * 1.25 / 2
            spec.worldbody.add_geom(
                type=mj.mjtGeom.mjGEOM_BOX,
                size=[half, half, 0.0001],
                pos=[*spot, DESK_TOP],
                quat=[np.cos(turn / 2), 0, 0, np.sin(turn / 2)],
                material=f"desk{number}",
                contype=0,
                conaffinity=0,
            )
        if card:
            self._hold_card(spec, TAGS[tag])
        if extra is not None:
            extra(spec)
        self.model = spec.compile()
        self.data = mj.MjData(self.model)
        self.steps = round(PERIOD / self.model.opt.timestep)
        self.start("standby")
        self.renderer = mj.Renderer(self.model, HEIGHT, WIDTH)

    @staticmethod
    def _hold_card(spec, dictionary) -> None:
        """Fix a card with one marker to the gripper."""
        print_marker(spec, "card", dictionary, CARD_TAG, CARD / MARK)
        site, ahead = spec.site(TIP), np.zeros(3)
        mj.mju_rotVecQuat(ahead, np.array([CARD_AHEAD, 0, 0]), site.quat)
        site.parent.add_geom(
            name="card",
            type=mj.mjtGeom.mjGEOM_BOX,
            size=[CARD / 2, CARD / 2, 0.0005],
            pos=site.pos + ahead,
            quat=site.quat,
            material="card",
            mass=0.005,
            contype=0,
            conaffinity=0,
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
        mj.mj_forward(self.model, self.data)

    def joints(self) -> np.ndarray:
        """Joint readings. An unknown zero error of each joint stays in them."""
        return self.data.qpos[:6] - self.zero

    def photo(self, camera="top", noise=2.0) -> np.ndarray:
        """Colour with a noise of two levels."""
        self.renderer.update_scene(self.data, camera)
        color = self.renderer.render()
        color = np.clip(color + self.rng.normal(0, noise, color.shape), 0, 255)
        return color.astype(np.uint8)

    def distance(self) -> np.ndarray:
        """Depth in metres. The whole picture is off by one factor of up to 2 percent.

        The noise of single pixels follows section 9.4 of the course textbook.
        """
        self.renderer.enable_depth_rendering()
        self.renderer.update_scene(self.data, "top")
        depth = self.renderer.render().astype(float) * self.stretch
        self.renderer.disable_depth_rendering()
        depth += self.rng.normal(0, 0.01, depth.shape) * depth**2
        depth[self.rng.random(depth.shape) < 0.05] = 0  # no reading
        return depth

    def camera(self, name="top") -> np.ndarray:
        """The true pose, x right, y down, z forward. For the check only."""
        camera = self.data.camera(name)
        axes = camera.xmat.reshape(3, 3) @ np.diag([1, -1, -1])
        return rigid(axes, camera.xpos)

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
    covered: bool = False  # the arm lies next to it in the picture and may hide a part


def arm_model(ready=None) -> mj.MjModel:
    """The arm on a desk plane and nothing else. The start of a search may be named."""
    spec = mj.MjSpec.from_file(str(arm_file(DEFAULT_SCENE)))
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


def find_markers(color, dictionary) -> dict:
    """Four corners in pixels of every marker, by its number."""
    options = cv2.aruco.DetectorParameters()
    options.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_APRILTAG
    words = cv2.aruco.getPredefinedDictionary(dictionary)
    corners, ids, _ = cv2.aruco.ArucoDetector(words, options).detectMarkers(
        cv2.cvtColor(color, cv2.COLOR_RGB2GRAY)
    )
    if not len(corners):
        return {}
    # This method counts from the corner of the first pixel, K from its centre.
    corners = np.reshape(corners, (-1, 4, 2)) - 0.5
    return dict(zip(np.ravel(ids).tolist(), corners.astype(float), strict=True))


def solve_camera(tips, corners):
    """Camera pose that explains every corner, and the residual in pixels.

    The closed form of AX = XB starts the search. A damped least squares search over the
    camera pose and the card pose in the gripper then lowers the error in the pictures.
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
    corner_points = np.c_[CORNERS, np.ones(4)]

    def residual(x):
        points = np.einsum("nij,kj->nki", tips @ from_vector(x[6:]), corner_points)
        view = np.einsum("ij,nkj->nki", np.linalg.inv(from_vector(x[:6])), points)
        pixels = view[..., :2] / view[..., 2:3] * K[0, 0] + K[:2, 2]
        return (pixels - corners).ravel()

    x = np.r_[to_vector(camera), to_vector(back[0] @ camera @ cards[0])]
    error, damping = residual(x), 1e-3
    for _ in range(60):
        jacobian = np.column_stack(
            [(residual(x + step) - error) / 1e-6 for step in np.eye(12) * 1e-6]
        )
        normal = jacobian.T @ jacobian
        change = -np.linalg.solve(
            normal + damping * np.diag(np.diag(normal)), jacobian.T @ error
        )
        trial = residual(x + change)
        if trial @ trial < error @ error:
            x, error, damping = x + change, trial, damping / 5
        else:
            damping *= 5
        if np.linalg.norm(change) < 1e-9:
            break
    return from_vector(x[:6]), float(np.sqrt(2 * np.mean(error**2)))


def rectangle(points) -> tuple:
    """Centre, long and short side, and direction of the long side of flat points."""
    center, (a, b), angle = cv2.minAreaRect((points * 1000).astype(np.float32))
    yaw = np.deg2rad(angle if a >= b else angle + 90)
    return np.array(center) / 1000, (max(a, b) / 1000, min(a, b) / 1000), yaw


def find_objects(color, depth, camera):
    """Blocks and bins in one colour and depth picture, given the pose of the camera."""
    hue, saturation, value = cv2.split(cv2.cvtColor(color, cv2.COLOR_RGB2HSV))
    depth = cv2.medianBlur(depth.astype(np.float32), 5).astype(float)
    v, u = np.indices(depth.shape)
    rays = np.stack(
        [(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], np.ones_like(depth)]
    )
    rays = np.moveaxis(rays, 0, -1) @ camera[:3, :3].T
    seen, desk = depth > 0, camera[2, 3] - DESK_TOP
    drop = -depth * rays[..., 2]  # how far below the camera
    # Most of the picture is desk, and its distance is known. That corrects the depth.
    near = drop[seen & (np.abs(drop - desk) < 0.05 * desk)]
    up = desk - drop * desk / np.median(near)  # height above the desk

    def flat(mask, height):
        """Put the pixels of a level face on one plane, without their depth noise."""
        ray = rays[mask]
        scale = (DESK_TOP + height - camera[2, 3]) / ray[:, 2]
        return camera[:2, 3] + ray[:, :2] * scale[:, None]

    blocks, bins = [], []
    for name, ranges in HUES.items():
        tint = np.logical_or.reduce([(hue >= a) & (hue <= b) for a, b in ranges])
        strong = tint & (saturation >= 140) & (value >= 60) & seen & (up > 0.012)
        opened = cv2.morphologyEx(
            strong.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3))
        )
        count, labels = cv2.connectedComponents(opened)
        for label in range(1, count):
            patch = labels == label
            if patch.sum() < MIN_PIXELS:
                continue
            # The camera also sees the sides that face it. Depth keeps the top face.
            height = np.percentile(up[patch], 75)
            height = float(np.median(up[patch & (up > height - 0.005)]))
            face = patch & (up > height - 0.005)
            center, sides, yaw = rectangle(flat(face, height))
            pixel = (camera[2, 3] - DESK_TOP - height) / K[0, 0]
            sides = tuple(side + pixel for side in sides)
            center = np.append(center, DESK_TOP + height / 2)
            rim = cv2.dilate(patch.astype(np.uint8), np.ones((7, 7))) > patch
            covered = (rim & seen & (up > height + 0.020)).sum() > 10
            blocks.append(Found(name, center, height, sides, yaw, bool(covered)))
        # A bin shows its pale floor, 5 mm above the desk. Its own wall hides a strip of
        # the floor on the side of the camera, so the centre is 2 to 4 mm off.
        pale = tint & (saturation >= 25) & (saturation < 130) & (value >= 120) & seen
        pale &= (
            np.abs(up - BIN_FLOOR) < 0.020
        )  # loose, so that a wrong camera pose passes
        pale = cv2.morphologyEx(pale.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5)))
        _, labels, stats, _ = cv2.connectedComponentsWithStats(pale)
        for label in np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= MIN_PIXELS) + 1:
            center, sides, yaw = rectangle(flat(labels == label, BIN_FLOOR))
            place = np.append(center, DESK_TOP + BIN_FLOOR)
            bins.append(Found(name, place, BIN_FLOOR, sides, yaw))
    return blocks, bins


def on_plane(camera, pixels, height) -> np.ndarray:
    """Where the lines of sight of pixels meet a level plane."""
    rays = (
        np.linalg.solve(K, np.c_[pixels, np.ones(len(pixels))].T).T @ camera[:3, :3].T
    )
    return camera[:3, 3] + rays * ((height - camera[2, 3]) / rays[:, 2])[:, None]


def calibrate(world, arm, tag):
    """Step 1: camera pose, corners of the desk markers, residual, number of cards."""
    tips, corners, sights = [], [], []
    for posture in POSTURES:
        world.move(np.append(posture, HOLD), 1.2)
        found = find_markers(world.photo(), TAGS[tag])
        sights += [(i, found[i]) for i in DESK_TAGS if i in found]
        if CARD_TAG in found:
            tips.append(tip_pose(arm, world.joints()))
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


def look_again(photo, desk, tag):
    """Step 2: camera pose from the desk markers in one picture, or None."""
    found = find_markers(photo, TAGS[tag])
    seen = [i for i in desk if i in found]
    if len(seen) < 2:
        return None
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


def compare(world, blocks, bins):
    """Position (mm), height (mm), direction (deg) error, and 1 for a covered block.

    A missed object is NaN. The second result counts blocks found where there are none.
    """
    rows, left = [], list(blocks)
    for name in BLOCKS:
        geom, half = world.data.geom(name), world.model.geom(name).size
        same = [item for item in left if item.kind == name.split("_")[1]]
        if not same:
            rows.append((np.nan, np.nan, np.nan, 0))
            continue
        gaps = [np.linalg.norm(item.center[:2] - geom.xpos[:2]) for item in same]
        best = same[int(np.argmin(gaps))]
        left.remove(best)
        long_side = geom.xmat.reshape(3, 3)[:2, 0]
        direction = turn_between(best.yaw, np.arctan2(long_side[1], long_side[0]))
        square = half[0] == half[1]  # the blue block has no long side
        height = abs(best.height - 2 * half[2])
        direction = np.nan if square else direction
        rows.append((1000 * min(gaps), 1000 * height, direction, best.covered))
    for name, body in BINS.items():
        gaps = [
            np.linalg.norm(item.center[:2] - world.data.body(body).xpos[:2])
            for item in bins
            if item.kind == name
        ]
        rows.append((1000 * min(gaps, default=np.nan), np.nan, np.nan, 0))
    return np.array(rows), len(left)


def draw(photo, camera, beliefs) -> np.ndarray:
    """Outline every object where each belief about the camera puts it."""
    canvas = photo.copy()
    for (blocks, bins), color in beliefs:
        for item in blocks + bins:
            turn = np.array(
                [
                    [np.cos(item.yaw), -np.sin(item.yaw)],
                    [np.sin(item.yaw), np.cos(item.yaw)],
                ]
            )
            half = np.array(item.size) / 2
            flat = item.center[:2] + (CORNERS[:, :2] / (MARK / 2) * half) @ turn.T
            points = np.c_[flat, np.full(4, DESK_TOP + item.height)] - camera[:3, 3]
            view = points @ camera[:3, :3]
            pixels = view[:, :2] / view[:, 2:] * K[0, 0] + K[:2, 2]
            cv2.polylines(
                canvas, [np.round(pixels).astype(np.int32)], True, color, 2, cv2.LINE_AA
            )
    return canvas


def summary(name, rows) -> None:
    gap, height, turn, _ = rows.T
    text = (
        f"{name:20} {np.isfinite(gap).sum()}/{len(gap)} found, position median"
        f" {np.nanmedian(gap):.2f} max {np.nanmax(gap):.2f} mm"
    )
    if np.isfinite(height).any():
        text += (
            f", height max {np.nanmax(height):.2f} mm,"
            f" direction max {np.nanmax(turn):.2f} deg"
        )
    print(text)


def one_layout(seed, arm, args) -> dict:
    """Calibrate, look once, and compare. Returns the errors for every camera pose."""
    world = World(seed, args.tag, card=True, zero_deg=args.zero)
    camera, desk, pixels, seen = calibrate(world, arm, args.tag)
    card = world.photo(noise=0) if args.picture else None
    world.close()
    world = World(seed, args.tag, bump=args.bump, zero_deg=args.zero)
    photo, depth, truth = world.photo(), world.distance(), world.camera()
    clean = world.photo(noise=0) if args.picture else None  # a small file
    again = look_again(photo, desk, args.tag)
    if again is None:
        raise RuntimeError("Fewer than two desk markers are in the picture.")
    poses = dict(zip(SOURCES, (planned_camera(), camera, again), strict=True))
    found = {name: find_objects(photo, depth, pose) for name, pose in poses.items()}
    checks = {name: compare(world, *objects) for name, objects in found.items()}
    world.close()
    far = [1000 * np.linalg.norm(p[:3, 3] - truth[:3, 3]) for p in poses.values()]
    worst = [np.nanmax(rows[:, 0]) for rows, _ in checks.values()]
    print(
        f"layout {seed}: {seen} cards, {len(desk)} desk markers, {pixels:.2f} px."
        f" Camera off by {far[0]:.1f}, {far[1]:.1f}, {far[2]:.1f} mm,"
        f" worst object by {worst[0]:.1f}, {worst[1]:.1f}, {worst[2]:.1f} mm"
        f" ({', '.join(SOURCES)})"
    )
    rows, extra = checks["desk markers"]
    if extra or np.isnan(rows[:, 0]).any():
        raise RuntimeError("An object was missed, or found where there is none.")
    if args.picture:
        beliefs = (
            (found["scene file"], (255, 0, 160)),
            (found["desk markers"], (0, 40, 40)),
        )
        both = np.hstack([card, draw(clean, truth, beliefs)])
        cv2.imwrite(args.picture, cv2.cvtColor(both, cv2.COLOR_RGB2BGR))
    return {name: rows for name, (rows, _) in checks.items()}


def report(layouts) -> None:
    """Print the errors over all layouts and check the last source."""
    for name in SOURCES:
        rows = np.array([layout[name] for layout in layouts])
        summary(f"{name}, blocks", np.concatenate(rows[:, : len(BLOCKS)]))
        summary(f"{name}, bins", np.concatenate(rows[:, len(BLOCKS) :]))
    rows = np.concatenate([layout["desk markers"] for layout in layouts])
    covered = rows[:, 3] > 0
    clear = rows[~covered, 0].max()
    if covered.any():
        print(
            f"{covered.sum()} blocks lie next to the arm in the picture and are marked:"
            f" max {rows[covered, 0].max():.2f} mm. All others: max {clear:.2f} mm"
        )
    if clear > 1000 * MAX_ERROR:
        raise RuntimeError("An object is more than 5 mm away from its true place.")
    print(
        "PASS every object in full view found within 5 mm by the camera and the joints"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=5, help="random layouts to try")
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    parser.add_argument("--tag", choices=TAGS, default="apriltag")
    parser.add_argument("--zero", type=float, default=0.0, help="joint zero error, deg")
    parser.add_argument(
        "--bump", action="store_true", help="knock the camera after the calibration"
    )
    parser.add_argument(
        "--picture",
        help="save the last calibration photo and the last result to this PNG",
    )
    args, arm = parser.parse_args(), arm_model()
    check_corners(args.tag)
    seeds = range(args.first, args.first + args.layouts)
    report([one_layout(seed, arm, args) for seed in seeds])


if __name__ == "__main__":
    main()
