"""The desk with one printed mark: bins without a number and boxes of one plain colour.

It takes the place of the eight marks and the floor patterns in scripts/multi_bin.py.
Like scripts/find_blocks.py it has two halves. The world builds the scene, hangs the
phone and lays the sheet down as a person does it by eye. The robot gets the photograph,
the angles of its joints and the edges of the desk, see robo_cleaner.perception.
"""

import zlib

import cv2
import find_blocks as blocks
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from bin_errors import encoder
from bin_motion import body_name
from pick_poc import default_workspace

from robo_cleaner.io.sim import ArmView
from robo_cleaner.perception import mark, perception
from robo_cleaner.perception.lens import Lens

SETUP = pick.CONFIG["plain_desk"]
PHONE, SHEET = SETUP["phone"], SETUP["sheet"]
CORNERS = np.array([(1, 1), (1, -1), (-1, -1), (-1, 1)])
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
    body.add_geom(
        name=name,
        type=mj.mjtGeom.mjGEOM_BOX,
        size=[half, half, pick.PAPER / 2],
        material=name,
        contype=0,
        conaffinity=0,
        mass=0,
    )


def hang_phone(model):
    """The camera of the scene becomes the phone at its place, and looks down."""
    view, half = model.camera("top"), np.deg2rad(PHONE["turn_deg"]) / 2
    view.quat[:] = np.cos(half), 0, 0, np.sin(half)
    view.pos[:] = PHONE["ahead_m"], 0, pick.DESK + PHONE["above_m"]
    view.fovy[0] = perception.PHONE["fovy_deg"]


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


def by_eye(model, layout, seed):
    """A person hangs the phone and lays down the sheet without a ruler.

    Nothing of the sheet lies below a bin or a box, and the person looks at the screen
    until everything is in the picture.
    """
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
        view.pos[:], view.quat[:] = hung[0] + shift, pose
        x, y, heading = rng.uniform(-1, 1, 3) * (
            *[SHEET["shift_m"]] * 2,
            np.deg2rad(SHEET["turn_deg"]),
        )
        spot = np.add(told, (x, y))
        paper = bins.turned(wide, heading) + spot
        body.pos[:2] = spot
        body.quat[:] = np.cos(heading / 2), 0, 0, np.sin(heading / 2)
        if all(_apart(paper, other) for other in others) and _in_sight(
            model, layout, paper
        ):
            return
    raise RuntimeError("No place for the sheet or the phone with this layout")


def as_photo(image):
    """As a camera gives it: a little soft and noisy. The same picture always gets the
    same noise."""
    soft = cv2.GaussianBlur(image.astype(np.float32), (0, 0), PHONE["blur_px"])
    grains = np.random.default_rng(zlib.crc32(image.tobytes()))
    soft += grains.normal(0, PHONE["noise"], image.shape)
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
        lay_sheet(spec)
        spec.visual.global_.offheight, spec.visual.global_.offwidth = self.size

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
        return as_photo(renderer.render()), encoder(model, data)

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
