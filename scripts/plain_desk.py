"""The desk with one printed mark: bins without a number and boxes of one plain colour.

It takes the place of the eight marks and the floor patterns in scripts/multi_bin.py.
Like scripts/find_blocks.py it has two halves. The world builds the scene, hangs the
phone and lays the sheet down as a person does it by eye. The robot gets the photograph,
the angles of its joints and the edges of the desk, see robo_cleaner.perception.
"""

import zlib
from functools import cache
from itertools import pairwise
from pathlib import Path

import cv2
import find_blocks as blocks
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from bin_errors import encoder
from bin_motion import body_name
from pick_poc import default_workspace

from robo_cleaner.io.sim import ARM, ArmView
from robo_cleaner.perception import mark, perception
from robo_cleaner.perception.lens import Lens

SETUP = pick.CONFIG["plain_desk"]
PHONE, SHEET, LAMP = SETUP["phone"], SETUP["sheet"], SETUP["lamp"]
BODY = np.array(PHONE["body_m"])  # of the phone, its longer side first
NECK = "neck_low", "neck_high"
SEEN_ONLY = {"contype": 0, "conaffinity": 0, "mass": 0}
BLACK, GREY = (0.10, 0.11, 0.13, 1), (0.40, 0.42, 0.46, 1)
CORNERS = np.array([(1, 1), (1, -1), (-1, -1), (-1, 1)])
DRAWN = 7  # so many lights MuJoCo draws at once, beside the one at the camera
# Places that fill a square evenly, without two above or beside each other. The steps
# are powers of 1 / 1.32472, the number whose cube is one more than itself
SPREAD = np.arange(DRAWN * LAMP["rounds"])[:, None] * (0.75487766625, 0.56984029100)
SPREAD = (0.5 + SPREAD) % 1 - 0.5
LENS = Lens.of(perception.PHONE["fovy_deg"], *PHONE["size_px"])
SHAPE = LENS.width, LENS.height, LENS.matrix  # for bin_errors.prepare()


# --- World: from here to the robot the code may use the truth. ---


def lay_sheet(spec):
    """The only print, as one body that can be moved."""
    side, name = mark.MARK["side_m"], "sheet_mark"
    words = cv2.aruco.DICT_APRILTAG_36h11
    blocks.print_marker(spec, name, words, mark.MARK["id"], SHEET["margin"])
    body = spec.worldbody.add_body(
        name="sheet", pos=[*mark.MARK["place_m"], pick.DESK + pick.PAPER / 2]
    )
    half = side * SHEET["margin"] / 2
    box = {"type": mj.mjtGeom.mjGEOM_BOX} | SEEN_ONLY
    body.add_geom(name=name, size=[half, half, pick.PAPER / 2], material=name, **box)


@cache
def coarse(file):
    """The corners and the triangles of a part of the arm without what is smaller than a
    pixel of the photograph.

    Most of the 340,000 triangles are threads and small roundings, and every light draws
    each of them twice.
    """
    raw = file.read_bytes()
    kind = [("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("rest", "<u2")]
    corners = np.frombuffer(raw, kind, int.from_bytes(raw[80:84], "little"), 84)
    corners = corners["corners"].reshape(-1, 3).astype(float)
    cells = np.rint(corners / SETUP["detail_m"])
    number = np.unique(cells, axis=0, return_inverse=True)[1].ravel()
    middles = [np.bincount(number, axis) / np.bincount(number) for axis in corners.T]
    faces = number.reshape(-1, 3)
    flat = (faces == np.roll(faces, 1, axis=1)).any(axis=1)
    return np.column_stack(middles).ravel(), faces[~flat].ravel()


def simplify(spec):
    """Give the arm coarser shapes to look at. It moves as before: shapes that touch
    something stay, and those that tell the inertia of their part."""
    stay = {
        geom.meshname
        for body in spec.bodies
        for geom in body.geoms
        if geom.contype or geom.conaffinity or not body.explicitinertial
    }
    for mesh in spec.meshes:
        if mesh.file and mesh.name not in stay:
            file = ARM.parent / "assets" / Path(mesh.file).name
            mesh.uservert, mesh.userface = coarse(file)
            mesh.file = ""


def hang_lamp(spec):
    """A lamp of the ceiling in the place of the only light of the scene.

    That one is a point, and its shadows end like a cut. This one is as wide as in a
    real room: many small lights beside each other, see shine(). They do not hang in
    rows, because the edge of a phone along a row would hide all of it at once. What the
    walls and the ceiling throw back comes from everywhere, so nearly as from the
    camera.
    """
    for light in list(spec.lights):
        spec.delete(light)
    middle, high = (LAMP["ahead_m"], LAMP["aside_m"]), pick.DESK + LAMP["above_m"]
    for x, y in LAMP["side_m"] * SPREAD[:DRAWN] + middle:
        light = spec.worldbody.add_light(pos=[x, y, high], dir=[0, 0, -1])
        light.castshadow = True
        light.diffuse = [LAMP["power"] / DRAWN] * 3
        light.ambient = light.specular = [0] * 3
        light.cutoff, light.exponent = 85, 1  # as a flat surface that shines
        light.attenuation = [0, 0, 1 / LAMP["above_m"] ** 2]
    around = spec.visual.headlight
    around.ambient = around.diffuse = [LAMP["room"] / 2] * 3
    around.specular = [0] * 3


def add_phone(spec):
    """The phone and the neck that holds it. They throw a shadow on the desk, and an arm
    that touches them has failed."""
    box, tube = mj.mjtGeom.mjGEOM_BOX, mj.mjtGeom.mjGEOM_CAPSULE
    body = spec.worldbody.add_body(name="phone")
    middle = [BODY[0] / 2 - PHONE["lens_m"], 0, BODY[2] / 2 + 0.001]
    body.add_geom(name="phone", type=box, size=BODY / 2, pos=middle, rgba=BLACK)
    clip = {"pos": [*PHONE["clip_m"], pick.DESK], "size": [0.02, 0.02, PHONE["post_m"]]}
    spec.worldbody.add_geom(name="clip", type=box, rgba=GREY, **clip)
    for name in NECK:
        part = spec.worldbody.add_body(name=name)
        size = [0.007, PHONE["part_m"] / 2, 0]
        part.add_geom(name=name, type=tube, size=size, rgba=GREY)


def neck(model):
    """The clip at the edge of the desk, the joint and the cradle of the phone where the
    camera is now, or None when the neck is too short for that."""
    view, turn = model.camera("top"), np.empty(9)
    mj.mju_quat2Mat(turn, view.quat)
    behind = BODY[0] / 2 - PHONE["lens_m"], 0, BODY[2] + PHONE["cradle_m"]
    end = view.pos + turn.reshape(3, 3) @ behind
    clip = np.array([*PHONE["clip_m"], pick.DESK + PHONE["post_m"]])
    long = np.linalg.norm(end - clip)
    if long > 2 * PHONE["part_m"]:
        return None
    # The joint bends up and to the back, away from the arm
    along, away = (end - clip) / long, np.array([-1.0, 0.0, 1.0])
    away -= along @ away * along
    away *= np.sqrt(PHONE["part_m"] ** 2 - long**2 / 4) / np.linalg.norm(away)
    return clip, (clip + end) / 2 + away, end


def hold_phone(model):
    """Bring the phone and the parts of its neck to where the camera is now."""
    view, body, points = model.camera("top"), model.body("phone"), neck(model)
    if points is None:
        raise ValueError("The neck is too short to hold the phone there")
    body.pos[:], body.quat[:] = view.pos, view.quat
    for name, (one, other) in zip(NECK, pairwise(points), strict=True):
        part = model.body(name)
        part.pos[:] = (one + other) / 2
        mj.mju_quatZ2Vec(part.quat, (other - one) / PHONE["part_m"])


def hang_phone(model):
    """The camera of the scene becomes the phone at its place, and looks down."""
    view, half = model.camera("top"), np.deg2rad(PHONE["turn_deg"]) / 2
    view.quat[:] = np.cos(half), 0, 0, np.sin(half)
    view.pos[:] = PHONE["ahead_m"], 0, pick.DESK + PHONE["above_m"]
    view.fovy[0] = perception.PHONE["fovy_deg"]
    hold_phone(model)


def move_lamp(model, seed):
    """The lamp of the room hangs somewhere above, and the desk stands where it does."""
    rng = np.random.default_rng((seed, SETUP["draw"], 1))
    far, way = LAMP["reach_m"] * np.sqrt(rng.random()), 2 * np.pi * rng.random()
    middle = model.light_pos[:, :2].mean(axis=0)
    desk = model.geom("desk").pos[:2]
    model.light_pos[:, :2] += desk + far * np.array((np.cos(way), np.sin(way))) - middle


def phone_pose(model):
    """Its true pose, as robo_cleaner.perception.lens counts it."""
    view, turn, pose = model.camera("top"), np.empty(9), np.eye(4)
    mj.mju_quat2Mat(turn, view.quat)
    pose[:3, :3] = turn.reshape(3, 3) * (1, -1, -1)
    pose[:3, 3] = view.pos
    return pose


def _apart(one, other):
    """Whether two rectangles, given by their corners, do not touch each other."""
    for corners in (one, other):
        for side in np.diff(corners[:3], axis=0):
            a, b = one @ side, other @ side
            if a.max() < b.min() or b.max() < a.min():
                return True
    return False


def _in_sight(model, layout, corners):
    """Whether the photograph shows the mark and every bin and box from the desk to its
    top. A person looks at that on the screen of the phone."""
    outer = CORNERS * bins.HALF
    points = [np.column_stack((corners, np.full(4, pick.DESK)))]
    things = [(place, bins.RIM) for place in layout.bins.values()]
    things.append((layout.tower, 2 * bins.stack.HEIGHT))
    for (x, y, heading), height in things:
        flat = np.add(bins.turned(outer, heading), (x, y))
        points += [
            np.column_stack((flat, np.full(4, pick.DESK + z))) for z in (0, height)
        ]
    pixels = LENS.pixels(phone_pose(model), np.concatenate(points))
    return LENS.inside(pixels, SETUP["border_px"]).all()


def by_eye(model, layout, seed, phone=True):
    """A person hangs the phone and lays down the sheet without a ruler.

    Nothing of the sheet lies below a bin or a box, and the person looks at the screen
    until everything is in the picture. The phone goes as far as its neck does. The lamp
    hangs where the room has it.

    phone: otherwise it stays where it hangs, and nobody looks at its screen.
    """
    move_lamp(model, seed)
    view, body = model.camera("top"), model.body("sheet")
    rng = np.random.default_rng((seed, SETUP["draw"]))
    told, hung = np.array(mark.MARK["place_m"]), (view.pos.copy(), view.quat.copy())
    wide = np.full((4, 1), SHEET["margin"]) * mark.SQUARE
    boxes = [(place, [bins.HALF] * 2) for place in layout.bins.values()]
    boxes.append((layout.tower, [bins.stack.SIZE[:2].max() / 2] * 2))
    others = [
        np.add(bins.turned(CORNERS * half, heading), (x, y))
        for (x, y, heading), half in boxes
    ]
    for _ in range(SETUP["tries"]):
        shift, tilt = rng.uniform(-1, 1, (2, 3)) * (
            [PHONE["shift_m"]],
            [PHONE["tilt_deg"]],
        )
        knock, turn, pose = (
            np.empty(4),
            rng.uniform(-1, 1) * PHONE["roll_deg"],
            np.empty(4),
        )
        mj.mju_euler2Quat(knock, np.deg2rad([*tilt[:2], tilt[2] + turn]), "xyz")
        mj.mju_mulQuat(pose, hung[1], knock)
        if phone:
            view.pos[:], view.quat[:] = hung[0] + shift, pose
        x, y, heading = rng.uniform(-1, 1, 3) * (
            *[SHEET["shift_m"]] * 2,
            np.deg2rad(SHEET["turn_deg"]),
        )
        spot = np.add(told, (x, y))
        paper = bins.turned(wide, heading) + spot
        body.pos[:2] = spot
        body.quat[:] = np.cos(heading / 2), 0, 0, np.sin(heading / 2)
        seen = neck(model) is not None and _in_sight(model, layout, paper)
        if phone and not seen:
            continue
        if all(_apart(paper, other) for other in others):
            if phone:
                hold_phone(model)
            return
    raise RuntimeError("No place for the sheet or the phone with this layout")


def shine(renderer):
    """The picture of this scene in the light of the whole lamp.

    It is the mean of several rounds. In every one the few lights that MuJoCo draws hang
    at other places of the lamp, so together they are as many as SPREAD has places. The
    camera looks a part of a pixel beside its place every time. That smooths the edges.
    """
    scene, views = renderer.scene, renderer.scene.camera
    lights = [one for one in scene.lights[: scene.nlight] if not one.headlight]
    middle = np.array(lights[0].pos[:2]) - LAMP["side_m"] * SPREAD[0]
    pixel = (views[0].frustum_top - views[0].frustum_bottom) / renderer.height
    rounds = SPREAD.reshape(-1, DRAWN, 2)
    shifts = pixel * (SPREAD[: len(rounds)] - SPREAD[: len(rounds)].mean(axis=0))
    total, seen = 0.0, np.zeros(2)
    for places, shift in zip(rounds, shifts, strict=True):
        for one, place in zip(lights, places, strict=True):
            one.pos[:2] = middle + LAMP["side_m"] * place
        for view in views:
            view.frustum_center += shift[0] - seen[0]
            view.frustum_bottom += shift[1] - seen[1]
            view.frustum_top += shift[1] - seen[1]
        seen, total = shift, total + renderer.render().astype(np.float32)
    return total / len(rounds)


def expose(renderer):
    """The same as bright as a phone makes it, and how much brighter that is than the
    light.

    In little light a phone waits longer. So the light of the scene grows, not the
    picture: that one has 256 steps only.
    """
    scene = renderer.scene
    count, one = scene.nlight, scene.lights[1]
    # A single light as strong as all of them is enough to see how bright it gets
    scene.nlight, one.diffuse[:] = 2, DRAWN * one.diffuse
    bright = max(np.percentile(renderer.render().max(axis=2), 75), 1)
    scene.nlight, one.diffuse[:] = count, one.diffuse / DRAWN
    gain = min(PHONE["usual"] / bright, PHONE["gain_max"])
    for light in scene.lights[:count]:
        for part in (light.ambient, light.diffuse, light.specular):
            part[:] = gain * part
    return shine(renderer), gain


def as_photo(image, gain=1.0):
    """As a phone gives it: a little soft, and noisy, more so in little light.

    The same picture always gets the same noise.
    """
    soft = cv2.GaussianBlur(image.astype(np.float32), (0, 0), PHONE["blur_px"])
    grains = np.random.default_rng(zlib.crc32(image.tobytes()))
    soft += grains.normal(0, PHONE["noise"] * np.sqrt(max(gain, 1)), image.shape)
    return np.clip(soft, 0, 255).astype(np.uint8)


class PlainDesk:
    """In the place of the marked desk of multi_bin.py, for one episode."""

    size = LENS.height, LENS.width

    def __init__(self):
        self._arm = None  # its drawing needs a graphics context

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self._arm is not None:
            self._arm.close()

    def furnish(self, spec):
        """What this desk changes in the scene of multi_bin.build()."""
        spec.geom("desk").rgba[:3] = SETUP["desk_rgb"]
        simplify(spec)
        hang_lamp(spec)
        lay_sheet(spec)
        add_phone(spec)
        spec.visual.global_.offheight, spec.visual.global_.offwidth = self.size
        # shine() smooths the edges, and many lights smooth the shadows
        spec.visual.quality.offsamples, spec.visual.quality.shadowsize = 0, 2048

    def body(self, model, place):
        """The bin next to a measured place. Only the judge asks for it: it comes from
        the true places."""
        bodies = {
            number: model.body(body_name(number)).pos[:2]
            for number in bins.BIN_IDS
            if mj.mj_name2id(model, mj.mjtObj.mjOBJ_BODY, body_name(number)) >= 0
        }
        return min(bodies, key=lambda number: np.linalg.norm(bodies[number] - place))

    # --- The robot: the photograph, the joints and what it knows of itself. ---

    def photograph(self, renderer, model, data):
        """The photograph, and what the joints told at the same moment."""
        renderer.update_scene(data, camera="top")
        return as_photo(*expose(renderer)), encoder(model, data)

    def sense(self, image, joints, tower):
        """The bins get their numbers from the left, as the robot sees them."""
        self._arm = self._arm or ArmView()
        area, arm = default_workspace(), self._arm.bend(joints)
        edges = area.lower[:2], area.upper[:2]
        desk = perception.detect(image, LENS, arm, edges, 2 if tower else 1)
        places = {n: one.place[:2] for n, one in enumerate(desk.bins, 1)}
        spot = desk.box[:2]
        if any(bins.too_near(spot, place) for place in places.values()):
            raise ValueError("Box too near a bin")
        return bins.Observation(spot, desk.box[2] % np.pi, places, desk.empty)

    @staticmethod
    def again(fresh, place):
        """The number in a new photograph of the bin that stood at this place."""
        away = {n: np.linalg.norm(spot - place) for n, spot in fresh.bins.items()}
        number = min(away, key=away.get, default=None)
        if number is None or away[number] > bins.HALF:
            raise ValueError("The chosen bin is gone")
        return number
