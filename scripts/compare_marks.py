"""Take marks away and move the camera, and see what the robot still finds.

docs/fewer_marks.md asks two questions: how many printed marks are needed, and does
another place or lens of the camera help. This study runs the released program with two
functions of scripts/multi_bin.py exchanged inside this process: the one that builds the
scene and the one that reads the picture. The planner, the guard and the judge stay as
they are, and the robot uses nothing of this file.

  --marks   which marks are there. "now" leaves the released program as it is. "joined"
            has the marks 1 to 4 on one sheet: the released sense() still reads the
            picture and is only told where they are now. All other sets take the marks
            off the box and off the rims of the bins, and this file reads the picture.
  --camera  where the camera hangs and what it sees, see [compare_marks.camera] in
            config/robo_cleaner.toml. Its angle of view, the size of its picture and the
            camera matrix change together. A wrong pair of them gives no error, only
            wrong places.
  --table   colour of the table top, see [compare_marks.table].

The pictures are a little soft and noisy, like those of a real camera. With --sharp they
stay as they are drawn, and then "now" and "now" are exactly the released program.

Like scripts/find_blocks.py it has two halves. The World places the marks and keeps the
truth. The Controller gets the picture, the measured place of the reference and the
place where somebody hung the camera.

Usage (from the repository root):
    uv run --locked python scripts/compare_marks.py hidden
    uv run --locked python scripts/compare_marks.py pictures --marks now joined \
        --table wood white
    uv run --locked python scripts/compare_marks.py episodes --marks sheet \
        --camera near --condition camera --seeds 1000 1029
    uv run --locked python scripts/compare_marks.py episodes --marks sheet \
        --fault turned 0.25
It draws pictures, so it needs a graphics context. On Linux without a screen, set
MUJOCO_GL=egl.
"""

import argparse
import csv
import subprocess
import zlib
from contextlib import ExitStack, chdir, contextmanager, suppress
from dataclasses import dataclass, replace
from functools import cache
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bin_capture
import bin_errors
import bin_layout
import cv2
import eval30
import find_blocks as blocks
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from bin_motion import body_name
from pick_poc import default_workspace

from robo_cleaner.config import CONFIG

SETUP = pick.CONFIG["compare_marks"]
CAMERAS = SETUP["camera"]
TABLES = {"wood": None, **SETUP["table"]}  # the first one as it is in scenes/table.xml
TAG = "apriltag"
WORDS = blocks.TAGS[TAG]
SINGLE = 9  # number of the one mark that lies there alone
CELLS = cv2.aruco.getPredefinedDictionary(WORDS).markerSize + 2  # along a side


@dataclass(frozen=True)
class Marks:
    """A set of marks that differs from the present one."""

    reference: str  # what lies on the table, see measured()
    others: bool = False  # the marks 5 to 8 stay, and the released sense() reads all
    floors: bool = True  # the checkerboards in the bins
    stays: bool = True  # False: it is taken away after the first picture
    fine: bool = True  # False: its corners are only as exact as the detector gives them


SETS = {
    "now": None,  # marks 1 to 8 and the checkerboards, read by the released program
    "joined": Marks("sheet", others=True),  # the same, but marks 1 to 4 on one sheet
    "sheet": Marks("sheet"),
    "sheet_rough": Marks("sheet", fine=False),
    "large": Marks("large"),
    "small": Marks("small"),
    "diagonal": Marks("diagonal"),
    "sheet_only": Marks("sheet", floors=False),
    "once": Marks("sheet", stays=False),
}
FAULTS = {  # what can be wrong with the reference, and what the size means
    "corner": "side of a dark thing that lies on one corner of it, in metres",
    "smudge": "blur of a fingerprint on the lens over its first mark, in pixels of 640",
    "shrunk": "share by which the printer made it too small",
    "turned": "how far it lies turned, in degrees",
    "moved": "how far it lies beside its measured place, in metres",
}


def squares(name):
    """Middle and black side of every mark of a reference, by number.

    The marks 1 to 4 on the table and those on the sheet have the same numbers, because
    only one of them is there. In metres, from the base.
    """
    if name in ("corners", "diagonal"):
        spots = dict(zip(pick.DESK_TAGS, pick.TASK["desk_xy_m"], strict=True))
        used = pick.DESK_TAGS[::2] if name == "diagonal" else pick.DESK_TAGS
        return {n: (np.array(spots[n]), pick.TASK["marker_m"]) for n in used}
    middle = np.array(SETUP["reference_m"])
    if name == "sheet":
        return {
            number: (middle + spot, pick.TASK["marker_m"])
            for number, spot in enumerate(SETUP["sheet_marks_m"], 1)
        }
    side = SETUP["large_m"] if name == "large" else pick.TASK["marker_m"]
    return {SINGLE: (middle, side)}


def measured(name):
    """Corners of the black squares in world coordinates, as somebody measured them."""
    height = pick.DESK + pick.PAPER
    return {
        number: np.column_stack((middle + pick.SQUARE * side, [height] * 4))
        for number, (middle, side) in squares(name).items()
    }


def hung(camera):
    """The camera pose that somebody set up with a ruler. x right, y down, z forward."""
    turn = np.deg2rad(camera["turn_deg"])
    c, s = np.cos(turn), np.sin(turn)
    axes = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ np.diag([1, -1, -1])
    return blocks.rigid(axes, [camera["ahead_m"], 0, pick.DESK + camera["above_m"]])


def apart(pose, other):
    """Distance in mm and angle in degrees between two camera poses."""
    turn = cv2.Rodrigues(pose[:3, :3].T @ other[:3, :3])[0]
    away = np.linalg.norm(pose[:3, 3] - other[:3, 3])
    return 1000 * away, np.rad2deg(np.linalg.norm(turn))


# --- World: from here to the Controller section the code may use the truth. ---


@contextmanager
def lens(camera):
    """Angle of view, size of the picture and camera matrix. All of them or none.

    The fingerprint of --error smudge has its place and size in pixels of 640. It grows
    with the picture, or a larger picture would get a smaller fingerprint.
    """
    width, height = camera["size_px"]
    size, usual = {"WIDTH": width, "HEIGHT": height}, bin_errors.SETUP
    finger = {"smudge_px": [number * width / 640 for number in usual["smudge_px"]]}
    finger["smudge_blur_px"] = usual["smudge_blur_px"] * width / 640
    with ExitStack() as swaps:
        swaps.enter_context(patch.dict(usual, finger))
        for module in (blocks, pick, bin_capture, bin_errors):
            swaps.enter_context(patch.multiple(module, **size))
        swaps.enter_context(patch.object(blocks, "FOVY", camera["fovy_deg"]))
        matrix = blocks.intrinsics()
        for module in (blocks, bin_capture, bin_errors):
            swaps.enter_context(patch.object(module, "K", matrix))
        yield


def as_photo(image):
    """The picture as World.photo() of scripts/find_blocks.py shows it: soft and noisy.

    MuJoCo draws sharper than any camera. The same picture always gets the same noise.
    """
    soft = cv2.GaussianBlur(image.astype(np.float32), (0, 0), SETUP["photo_blur_px"])
    grains = np.random.default_rng(zlib.crc32(image.tobytes()))
    soft += grains.normal(0, SETUP["photo_noise"], image.shape)
    return np.clip(soft, 0, 255).astype(np.uint8)


def place_camera(model, camera):
    """Move the camera of a compiled model. bin_layout.arrange() knocks it later."""
    view, pose = model.camera("top"), hung(camera)
    axes = pose[:3, :3] @ np.diag([1, -1, -1])  # as MuJoCo counts them
    mj.mju_mat2Quat(view.quat, axes.ravel())
    view.pos[:], view.fovy[0] = pose[:3, 3], camera["fovy_deg"]


def leave_one_box(model):
    """The upper box of the tower on the table, and no lower one. For a picture only."""
    height = model.joint("box_free").qposadr[0] + 2
    for pose in (model.qpos0, *model.key_qpos):
        pose[height] -= bins.stack.HEIGHT
    model.geom("support").rgba[3] = 0


def lay_reference(spec, name):
    """Paper with the marks of a reference, as one body that can be moved."""
    middle = np.array(SETUP["reference_m"])
    body = spec.worldbody.add_body(name="reference", pos=[*middle, pick.DESK])

    def paper(name, spot, half, top, material=""):
        body.add_geom(
            name=name,
            type=mj.mjtGeom.mjGEOM_BOX,
            size=[*half, top / 2],
            pos=[*spot, top / 2],
            rgba=[blocks.WHITE, blocks.WHITE, blocks.WHITE, 1],
            material=material,
            contype=0,
            conaffinity=0,
            mass=0,
        )

    if name == "sheet":  # the page lies just below its own print
        paper("sheet", (0, 0), np.array(SETUP["sheet_m"]) / 2, pick.PAPER / 2)
    for number, (spot, side) in squares(name).items():
        kind = f"reference_{number}"
        blocks.print_marker(spec, kind, WORDS, number, SETUP["margin"])
        half = [side * SETUP["margin"] / 2] * 2
        paper(kind, spot - middle, half, pick.PAPER, kind)
    spot, side = next(iter(squares(name).values()))
    corner, thick = spot - middle + pick.SQUARE[0] * side, SETUP["litter_thick_m"]
    body.add_geom(  # for the fault "corner", which also gives it its width
        name="litter",
        type=mj.mjtGeom.mjGEOM_BOX,
        size=[thick, thick, thick / 2],
        pos=[*corner, thick],
        rgba=[0.05, 0.05, 0.05, 0],  # it is not there
        contype=0,
        conaffinity=0,
        mass=0,
    )


class Study:
    """One set of marks seen by one camera, while the released functions are exchanged.

    table: one of TABLES.
    trust: go on with a doubtful reference, to see what the checks of this file are good
        for. The released sense() has none of them.
    photo: the robot gets every picture as_photo().
    """

    def __init__(
        self,
        marks="now",
        camera="now",
        fault=None,
        *,
        table="wood",
        trust=False,
        photo=False,
    ):
        self.names = {"marks": marks, "camera": camera, "table": table}
        self.marks, self.camera, self.fault = SETS[marks], CAMERAS[camera], fault
        self.color, self.trust, self.photo = TABLES[table], trust, photo
        self.own = self.marks and self.marks.reference not in ("corners", "diagonal")
        self.as_released = not self.marks or self.marks.others
        if fault and not self.own:
            raise ValueError("A fault needs a reference that lies there alone")
        if fault and fault[0] not in FAULTS:
            raise ValueError(f"Unknown fault: {fault[0]}")
        if self.border() < SETUP["border_min_px"]:
            raise ValueError(f"The reference does not fit into the picture of {camera}")
        self.model = self.known = self.spoil = self.look = self.misplace = None
        self.released = {}

    def border(self):
        """Pixels between the reference and the edge of the picture, before a knock."""
        reference = self.marks.reference if self.marks else "corners"
        points = np.concatenate(list(measured(reference).values()))
        with lens(self.camera):
            pixels = blocks.in_picture(hung(self.camera), points)
        return np.minimum(pixels, np.array(self.camera["size_px"]) - 1 - pixels).min()

    def words(self):
        """For the name of a file: marks, camera and the table unless it is wooden."""
        marks, camera, table = self.names.values()
        return [marks, camera, *([table] if self.color else [])]

    def fault_words(self):
        return [self.fault[0], f"{self.fault[1]:g}"] if self.fault else []

    @contextmanager
    def running(self):
        """The released program with this study in it. Afterwards it is as before."""
        self.released = {"build": bins.build, "sense": bins.sense}
        self.released["prepare"], self.misplace = bin_errors.prepare, None
        with ExitStack() as swaps:
            swaps.enter_context(lens(self.camera))
            swaps.enter_context(patch.object(bin_errors, "prepare", self.prepare))
            swaps.enter_context(patch.object(bins, "build", self.build))
            if self.marks or self.photo:
                swaps.enter_context(patch.object(bins, "sense", self.sense))
            if self.own and self.as_released:
                # All that the released sense() is told: where the marks 1 to 4 are.
                places = [spot.tolist() for spot, _ in squares("sheet").values()]
                swaps.enter_context(patch.dict(pick.TASK, desk_xy_m=places))
            yield self

    def prepare(self, seed, name, size):
        """In the place of bin_errors.prepare(), for a picture and for an episode alike.

        The lens is exchanged by now, so the error fits this camera. "base" moves the
        marks 1 to 4 of the released scene. If another reference lies there, build()
        moves that one by the same draw, before anybody calibrates with it.
        """
        disturb, spoil = self.released["prepare"](seed, name, size)
        if name != "base" or not self.own:
            return disturb, spoil
        self.misplace = disturb
        return (lambda model: None), spoil

    def build(self, *args, **options):
        """The released scene with this camera and these marks."""
        load = pick.load_spec

        def with_reference(path):
            spec = load(path)
            if self.own:
                lay_reference(spec, self.marks.reference)
            return spec

        with patch.object(pick, "load_spec", with_reference):
            model = self.released["build"](*args, **options)
        place_camera(model, self.camera)
        if self.color:
            model.geom("desk").rgba[:3] = self.color
        self.model, self.known, self.spoil = model, None, None
        if self.marks:
            self.take_marks_away(model)
            if self.fault:
                self.damage(model, *self.fault)
            if self.misplace:
                mark = model.geom("marker_1").pos
                before = mark.copy()
                self.misplace(model)
                model.body("reference").pos[:] += mark - before
            if not self.marks.stays:
                self.known = self.calibrate(model)
        return model

    def take_marks_away(self, model):
        """Invisible, as in scripts/bin_recheck.py. They never touch anything."""
        used = [] if self.own else [*squares(self.marks.reference)]
        used += [pick.BOX, *bins.BIN_IDS] if self.marks.others else []
        hidden = [f"marker_{n}" for n in range(1, 9) if n not in used]
        if not self.marks.floors:
            cells = range(bins.TASK["grid_cells"] ** 2)
            hidden += [f"grid_{n}_{i}" for n in bins.BIN_IDS for i in cells]
        for name in hidden:
            model.geom(name).rgba[3] = 0

    def damage(self, model, name, size):
        """Give the reference one of the FAULTS."""
        body = model.body("reference")
        parts = np.flatnonzero(model.geom_bodyid == body.id)
        if name == "corner":
            model.geom("litter").size[:2] = size / 2
            model.geom("litter").rgba[3] = 1
        elif name == "smudge":
            square = next(iter(measured(self.marks.reference).values()))
            u, v = blocks.in_picture(hung(self.camera), square.mean(axis=0))
            thick = {"smudge_blur_px": size * blocks.WIDTH / 640}
            thick["smudge_px"] = [u, v, bin_errors.SETUP["smudge_px"][2]]
            with patch.dict(bin_errors.SETUP, thick):
                _, self.spoil = bin_errors.prepare(0, "smudge", 1)
        elif name == "shrunk":
            model.geom_pos[parts, :2] *= 1 - size
            model.geom_size[parts, :2] *= 1 - size
        elif name == "turned":
            half = np.deg2rad(size) / 2
            body.quat[:] = [np.cos(half), 0, 0, np.sin(half)]
        else:  # moved
            body.pos[1] += size

    def calibrate(self, model):
        """One picture before anybody touches the camera. Then the reference goes."""
        data = bins.start(model)
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            image = bin_capture.read(renderer, data, "calibration", 1)
        image = self.shown(image.copy())
        found = read_reference(image, measured(self.marks.reference))
        pose = camera_from(found, measured(self.marks.reference))
        model.geom_rgba[model.geom_bodyid == model.body("reference").id, 3] = 0
        return pose, image, found

    def shown(self, image):
        """The picture as the camera and its lens give it to the robot."""
        image = as_photo(image) if self.photo else image
        return self.spoil(image) if self.spoil else image

    def sense(self, image, tag, ids, tower):
        """In the place of multi_bin.sense(). Everything it returns is measured."""
        image = self.shown(image)
        if self.as_released:
            return self.released["sense"](image, tag, ids, tower)
        if tag != TAG or tuple(ids) != bins.BIN_IDS:
            raise ValueError("The study has AprilTags and three bins")
        self.look = look = Look(self.marks, self.camera, self.known, self.trust)
        look.read(image, tiers=2 if tower else 1)
        numbered = self.number(look.floors)
        return bins.Observation(look.spot, look.yaw, numbered, tuple(sorted(numbered)))

    def pose_from(self, photo):
        """The camera pose behind the last answer of sense(), for the tables only.

        The released sense() does not tell it, so it is worked out again. None if the
        photo gives none.
        """
        if self.look:
            return self.look.pose
        with suppress(ValueError):
            return pick.calibrate_frame(photo, TAG, (), bins.RIM)[0]
        return None

    def number(self, floors):
        """Only the judge needs the number of a bin, and no mark shows it any more.

        So it comes from the true places. The robot moves to the measured ones.
        """
        true = {n: self.model.body(body_name(n)).pos[:2] for n in bins.BIN_IDS}
        numbered = {}
        for floor in floors:
            number = min(true, key=lambda n: np.linalg.norm(true[n] - floor))
            away = np.linalg.norm(true[number] - floor)
            if number in numbered or away > bins.HALF / 2:
                raise ValueError("A floor was seen where no bin is")
            numbered[number] = floor
        return numbered


# --- Controller: the picture, measured sizes and the joint readings only. ---


@cache
def arm():
    return blocks.arm_model()


def cross_sides(gray, square):
    """The corners of a black square again, where its four measured sides cross.

    The detector gives a corner to half a pixel only. That is enough for sixteen of
    them, but not for four. A side is measured all along its middle part, so a thing
    that lies on a corner hardly matters. Where the edge of the black paper is follows
    from how much of a line across it is bright.
    """
    middle, cells, lines = square.mean(axis=0), CELLS, []
    first, last = SETUP["side_part"]
    for a, b in zip(square, np.roll(square, -1, axis=0), strict=True):
        long = np.linalg.norm(b - a)
        along = (b - a) / long
        out = np.array([along[1], -along[0]])
        out = out if out @ (a - middle) > 0 else -out
        reach = min(SETUP["side_reach"] * long / cells, SETUP["side_reach_max_px"])
        steps = np.linspace(-reach, reach, 41)
        places = np.arange(first * long, last * long)
        points = a + places[:, None, None] * along + steps[:, None] * out
        points = points.astype(np.float32)
        value = cv2.remap(gray, points[..., 0], points[..., 1], cv2.INTER_LINEAR)
        value = value.astype(float)
        dark, light = value[:, :6].mean(), value[:, -6:].mean()
        share = (value - dark).mean(axis=1) / max(light - dark, 1)
        slope, start = np.polyfit(places, reach * (1 - 2 * share), 1)
        ends = [a + t * along + (start + slope * t) * out for t in (0, long)]
        lines.append(ends)
    corners = []
    for (a, b), (c, d) in zip([lines[-1], *lines], lines, strict=False):
        part = np.linalg.solve(np.column_stack((b - a, c - d)), c - a)[0]
        corners.append(a + part * (b - a))
    return np.array(corners)


def read_reference(image, corners, fine=True):
    """Corners in pixels of every mark of the reference. All of them must be read."""
    found = blocks.find_markers(image, WORDS, unique=True)
    if missing := corners.keys() - found.keys():
        found |= blocks.find_small_markers(image, WORDS, missing)
    if missing := sorted(corners.keys() - found.keys()):
        raise ValueError(f"Reference not read: {missing}")
    if not fine:
        return {number: found[number] for number in corners}
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    return {number: cross_sides(gray, found[number]) for number in corners}


def camera_from(found, corners):
    """Camera pose from the marks of the reference.

    One square alone has two solutions that look almost the same. Everybody who hangs a
    camera knows that it looks down, so that one is taken.
    """
    if len(corners) > 1:
        return blocks.look_again(found, corners)
    ((number, square),) = corners.items()
    middle, poses = square.mean(axis=0), []
    _, turns, moves, _ = cv2.solvePnPGeneric(
        square - middle, found[number], blocks.K, None, flags=cv2.SOLVEPNP_IPPE_SQUARE
    )
    for turn, move in zip(turns, moves, strict=True):
        turn, move = cv2.solvePnPRefineLM(
            square - middle, found[number], blocks.K, None, turn, move
        )
        pose = np.linalg.inv(blocks.rigid(cv2.Rodrigues(turn)[0], move.ravel()))
        pose[:3, 3] += middle
        poses.append(pose)
    return min(poses, key=lambda pose: pose[2, 2])  # the lens points along +z


def wood(white):
    """How much redder than blue a pixel is. The table is, but nothing grey or white."""
    return white[..., 0].astype(np.float32) - white[..., 2]


def table_off(white, pose):
    """Metres between the long edges of the table and where this pose puts them.

    The table is no print, and the planner knows its edges anyway. So they tell what the
    paper cannot: that it lies turned or came out too small. They also show that
    somebody touched the camera. None if the picture shows neither edge.
    """
    area, reach = default_workspace(), SETUP["table_reach_m"]
    brown = wood(white)
    limits = np.array(brown.shape[::-1]) - 2
    across = np.linspace(-reach, reach, 81)
    along = np.arange(area.lower[1], area.upper[1], SETUP["table_step_m"])
    worst = None
    for edge, inward in ((area.lower[0], 1), (area.upper[0], -1)):
        x, y = np.meshgrid(edge + inward * across, along)
        points = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, area.top)))
        pixels = blocks.in_picture(pose, points).reshape(*x.shape, 2)
        shown = ((pixels >= 1) & (pixels <= limits)).all(axis=(1, 2))
        pixels = pixels.astype(np.float32)
        value = cv2.remap(brown, pixels[..., 0], pixels[..., 1], cv2.INTER_LINEAR)
        floor, desk = value[:, :12].mean(axis=1), value[:, -12:].mean(axis=1)
        shown &= (
            desk - floor > SETUP["table_contrast_min"]
        )  # not under the arm or paper
        if shown.sum() < SETUP["table_places_min"]:
            continue
        share = (value - floor[:, None]).mean(axis=1)[shown] / (desk - floor)[shown]
        off, at = reach * (1 - 2 * share), along[shown]
        used = np.ones(len(at), bool)
        for _ in range(3):  # the arm may still touch some places
            line = np.polyfit(at[used], off[used], 1)
            rest = abs(np.polyval(line, at) - off)
            used = rest <= max(2.5 * np.median(rest), SETUP["table_line_off_m"])
        ends = abs(np.polyval(line, [at.min(), at.max()])).max()
        worst = max(worst or 0, float(ends))
    return worst


def doubt(pose, found, corners, camera, white):
    """Why this camera pose should not be used, or an empty text.

    One bad corner of a single square bends the pose and leaves hardly any error in the
    picture, so the pose is compared with what else is known: the place where the camera
    was hung and the edges of the table.
    """
    if corners:
        pixels = np.concatenate([found[number] for number in corners])
        error = blocks.in_picture(pose, np.concatenate(list(corners.values()))) - pixels
        worst = np.linalg.norm(error, axis=1).max()
        if not worst <= SETUP["reference_error_max_px"]:
            return f"Reference bent or covered: a corner {worst:.1f} px off"
        away, turn = apart(pose, hung(camera))
        limits = 1000 * SETUP["camera_off_max_m"], SETUP["camera_turn_max_deg"]
        if away > limits[0] or turn > limits[1]:
            where = f"{away:.0f} mm and {turn:.1f} deg off"
            return f"Reference or camera in a wrong place: {where}"
    off = table_off(white, pose)
    if off is not None and off > SETUP["table_off_max_m"]:
        cause = "Reference turned or of a wrong size" if corners else "Camera moved"
        return f"{cause}: table edge {1000 * off:.1f} mm off"
    return ""


def on_table(white, outline, mask):
    """Wood lies around what stands on the table. Around a box in a bin is the bin."""
    area = np.zeros(mask.shape, np.uint8)
    cv2.fillConvexPoly(area, np.rint(outline.pixels).astype(np.int32), 1)
    inner, outer = (
        cv2.dilate(area, np.ones([2 * round(n * blocks.WIDTH / 640) + 1] * 2)) > 0
        for n in SETUP["ring_px"]
    )
    ring = wood(white)[outer & ~inner & ~mask]
    share = (ring > SETUP["table_contrast_min"]).sum() / max(ring.size, 1)
    return share >= SETUP["wood_share_min"]


def edge_offset(outline, box):
    """How many pixels an outline lies outside of the box that fits it best."""
    corners = blocks.in_picture(outline.camera, blocks.box_corners(box))
    fitted = (blocks.DIRECTIONS @ corners.T).max(axis=1)
    return np.median((outline.reach - fitted)[outline.clear])


def find_box(white, pose, mask, tiers):
    """Place and direction of the box from its coloured outline.

    It stands on the table, while the other boxes lie in bins. A top that is one tier
    higher looks larger, so an outline of another size is not the told box. That takes
    the place of the height check of mark 5.
    """
    limits = {"box": ((SETUP["box_hue"],), blocks.STRONG, blocks.FADED)}
    size, fits = bins.stack.SIZE, []
    for outline in blocks.find_outlines(white, pose, mask, limits)["box"]:
        if not on_table(white, outline, mask):
            continue
        box, _, sure = blocks.fit_box([outline], (*size[:2], tiers * size[2]))
        same = abs(edge_offset(outline, box)) <= SETUP["box_edge_max_px"]
        if same and sure >= blocks.SURE:
            fits.append(box)
    if len(fits) != 1:
        raise ValueError(f"{len(fits)} boxes look like the one to pick")
    return fits[0][:2], fits[0][2] % np.pi  # both ends of an outline are the same


def find_patterns(gray, pose):
    """The middle of every floor whose whole pattern is visible, so of empty bins.

    A match with the printed pattern proposes places in a view from straight above. The
    released checks decide about each of them.
    """
    scale, reach = SETUP["pattern_mm_per_px"] / 1000, pick.CONFIG["safety"]
    left, right = reach["axis_x_m"] - reach["radius_max_m"], reach["radius_max_m"]
    across = np.arange(left, reach["axis_x_m"] + right, scale)
    down = np.arange(-right, right, scale)
    x, y = np.meshgrid(across, down)
    height = pick.DESK + bins.FLOOR + pick.PAPER
    points = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, height)))
    source = blocks.in_picture(pose, points).reshape(*x.shape, 2).astype(np.float32)
    above = cv2.remap(gray, source[..., 0], source[..., 1], cv2.INTER_LINEAR)
    cells = bins.TASK["grid_cells"]
    half = cells * bins.TASK["cell_m"] / 2
    steps = np.arange(-half + scale / 2, half, scale)
    side, matches = len(steps), []
    for degrees in SETUP["pattern_turn_deg"]:
        turn = np.deg2rad(degrees)
        a, b = np.meshgrid(steps, steps)
        own = bins.turned(np.column_stack((a.ravel(), b.ravel())), -turn)
        cell = np.clip(np.floor((own + half) / bins.TASK["cell_m"]), 0, cells - 1)
        print_ = (cell.sum(axis=1) % 2 == 1).reshape(a.shape).astype(np.uint8) * 255
        score = cv2.matchTemplate(above, print_, cv2.TM_CCOEFF_NORMED)
        matches.append((score, turn))
    floors = []
    scores = np.stack([score for score, _ in matches])
    near = round(bins.HALF / scale)  # so close there is no other bin
    while scores.max() >= SETUP["pattern_match_min"]:
        way, row, column = np.unravel_index(scores.argmax(), scores.shape)
        place = np.array([across[column], down[row]]) + (side - 1) / 2 * scale
        turn = matches[way][1]
        if bins.floor_visible(gray, pose, place, turn):
            middle = bins.floor_center(gray, pose, place, turn)
            if middle is not None:
                floors.append(middle)
        rows = slice(max(row - near, 0), row + near)
        scores[:, rows, max(column - near, 0) : column + near] = -1
    return floors


def find_trays(white, pose, mask):
    """The middle of every bin that shows nothing but its own pale colour inside.

    There is no pattern that proves the floor to be visible. A pale thing in a bin looks
    like an empty bin.
    """
    colors = cv2.cvtColor(white, cv2.COLOR_RGB2HSV)
    # Only what faces the lamp is bright: the rim, its tab and the floor, not the walls.
    pale = (colors[..., 1] < SETUP["pale_saturation_max"]) & ~mask
    pale = (pale & (colors[..., 2] > SETUP["pale_brightness_min"])).astype(np.uint8)
    pale = cv2.morphologyEx(pale, cv2.MORPH_OPEN, np.ones((3, 3)))
    half, tab = bins.HALF, bins.TASK["tab_m"]
    rim = [(x, y) for x in (-half, half) for y in (-half, half)]
    plate = [(x, y) for x in (-half - tab, -half) for y in (-tab / 2, tab / 2)]
    outline = np.array(rim + plate)
    whole = cv2.contourArea(cv2.convexHull(outline.astype(np.float32)))
    near = cv2.dilate(mask.astype(np.uint8), np.ones((5, 5))) > 0
    count, labels = cv2.connectedComponents(pale)
    floors = []
    for label in range(1, count):
        rows, columns = np.nonzero(labels == label)
        hull = cv2.convexHull(np.c_[columns, rows].astype(np.int32))[:, 0]
        flat = blocks.on_plane(pose, hull.astype(float), pick.DESK + bins.RIM)[:, :2]
        area = cv2.contourArea(flat.astype(np.float32))
        if abs(area / whole - 1) > SETUP["area_error_max"]:
            continue
        along = blocks.DIRECTIONS @ hull.T
        reach = along.max(axis=1) + 0.5
        u, v = hull[along.argmax(axis=1)].T
        clear = ~near[v, u]  # elsewhere something may cut the outline off

        def residual(x, reach=reach, clear=clear):
            corners = bins.turned(outline, x[2]) + x[:2]
            corners = np.c_[corners, np.full(len(corners), pick.DESK + bins.RIM)]
            seen = (blocks.DIRECTIONS @ blocks.in_picture(pose, corners).T).max(axis=1)
            return (seen + 1000 * x[3] - reach) * clear

        start = np.r_[flat.max(axis=0) - half, 0, 0]
        x, error = blocks.least_squares(residual, start, 1e-5, soft=1.0)
        # The white sheet may hide one side. The others still tell where the bin is.
        sure = blocks.fitting(error[clear], 1000 * x[3], clear[clear])
        if sure < blocks.SURE or clear.mean() < 0.5:
            continue
        inside = np.zeros(pale.shape, np.uint8)
        floor = np.rint(blocks.seen_floor(pose, *x[:3])).astype(np.int32)
        cv2.fillConvexPoly(inside, floor, 1)
        inside = cv2.erode(inside, np.ones((5, 5))) > 0
        plain = colors[inside, 1] < SETUP["pale_saturation_max"]
        if plain.mean() >= SETUP["pale_share_min"]:
            floors.append(x[:2])
    return floors


class Look:
    """What one picture tells without marks on the box and on the bins."""

    def __init__(self, marks, camera, known=None, trust=False):
        self.marks, self.camera, self.known = marks, camera, known
        self.trust, self.doubt = trust, ""
        self.pose = self.spot = self.yaw = None
        self.floors = []

    def read(self, image, tiers):
        corners = {}
        if self.known:  # calibrated once, and no mark to look at since then
            self.pose, lit, found = self.known
        else:
            corners = measured(self.marks.reference)
            lit, found = image, read_reference(image, corners, self.marks.fine)
            self.pose = camera_from(found, corners)
        white = blocks.whiten(image, lit, found)
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        self.doubt = doubt(self.pose, found, corners, self.camera, white)
        if self.doubt and not self.trust:
            raise ValueError(self.doubt)
        mask = blocks.arm_in_picture(
            arm(), pick.CONFIG["posture_rad"]["standby"], self.pose
        )
        if self.marks.floors:
            self.floors = find_patterns(gray, self.pose)
        else:
            self.floors = find_trays(white, self.pose, mask | self.paper())
        self.spot, self.yaw = find_box(white, self.pose, mask, tiers)

    def paper(self):
        """Where the white sheet lies in the picture. It may touch a bin there."""
        half = np.array(SETUP["sheet_m"]) / 2
        corners = np.array(SETUP["reference_m"]) + 2 * pick.SQUARE * half
        points = np.column_stack((corners, [pick.DESK + pick.PAPER] * 4))
        pixels = np.rint(blocks.in_picture(self.pose, points)).astype(np.int32)
        mask = np.zeros((blocks.HEIGHT, blocks.WIDTH), np.uint8)
        cv2.fillConvexPoly(mask, pixels, 1)
        return cv2.dilate(mask, np.ones((3, 3))) > 0


# --- Tables: they compare what was seen with the truth. ---


@cache
def versions():
    """The commit as in scripts/eval30.py, and what Git calls the files of this study.

    The commit says nothing about files that are not committed yet. The other names, 7
    digits for this file and 7 for the settings, fit the commit that adds them.
    """
    command = ["git", "hash-object", Path(__file__), CONFIG]
    try:
        done = subprocess.run(command, check=True, capture_output=True, text=True)
        files = " ".join(name[:7] for name in done.stdout.split())
    except OSError, subprocess.CalledProcessError:
        files = "unknown"
    return {"code": eval30.code_version(), "files": files}


def describe(study, condition, error):
    """The columns that every table of the study begins with."""
    return {
        **study.names,
        "fault": " ".join(study.fault_words()),
        "photo": int(study.photo),
        "condition": condition,
        "error": "{} {:g}".format(*error) if error else "",
    }


def unread(image, numbers):
    """Marks that the detector does not find, not even in its second look."""
    found = blocks.find_markers(image, WORDS)
    if missing := set(numbers) - found.keys():
        found |= blocks.find_small_markers(image, WORDS, missing)
    return sorted(set(numbers) - found.keys())


def compare(study, seed, condition, error=None, save=None, tiers=(2, 2)):
    """One picture and no motion: how far off everything is that it tells.

    With study.trust the errors are there even when the reason says why to stop.
    tiers: how many boxes stand on each other, and how many the robot is told.
    """
    layout, (stand, told) = bin_layout.draw(seed, condition), tiers
    row = describe(study, condition, error)
    row |= {"tiers": stand, "told": told, "seed": seed}
    with study.running():
        disturb, spoil = bin_errors.prepare(seed, *error) if error else (None, None)
        model = bins.build(TAG, bins.BIN_IDS, True, False, layout.occupied)
        if disturb:
            disturb(model)
        bin_layout.arrange(model, layout)
        if stand == 1:
            leave_one_box(model)
        data = bins.start(model)
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            image = bin_capture.read(renderer, data, "compare", 1).copy()
        image = spoil(image) if spoil else image
        photo, seen, reason = study.shown(image), None, ""
        try:
            seen = bins.sense(image, TAG, bins.BIN_IDS, told == 2)
        except ValueError as fault:
            reason = str(fault)
        pose, needed = study.pose_from(photo), range(1, 9)
        if not study.as_released:
            needed = () if study.known else measured(study.marks.reference)
            reason = reason or study.look.doubt
        lost = unread(photo, needed)
        if save:
            draw_findings(save, photo, pose, seen, told)
        off = apart(pose, blocks.camera_pose(data)) if pose is not None else ("", "")
        box = data.geom("box")
        yaw = np.arctan2(*box.xmat.reshape(3, 3)[[1, 0], 0])
        true = {n: data.body(body_name(n)).xpos[:2] for n in bins.BIN_IDS}
    empty = set(bins.BIN_IDS) - set(layout.occupied)
    found = set(seen.empty) if seen else set()
    errors = [np.linalg.norm(seen.bins[n] - true[n]) for n in sorted(found)]
    row |= {
        "unread": " ".join(map(str, lost)),
        "reason": reason,
        "camera_mm": off[0],
        "camera_deg": off[1],
        "box_mm": 1000 * np.linalg.norm(seen.spot - box.xpos[:2]) if seen else "",
        "box_deg": blocks.turn_between(seen.yaw, yaw) if seen else "",
        "bins_mm": " ".join(f"{1000 * error:.3f}" for error in errors),
        "empty_bins": len(empty),
        "found": len(found & empty),
        "full_as_empty": len(found - empty),
    }
    for name, value in row.items():
        row[name] = round(float(value), 3) if isinstance(value, float) else value
    return row | versions()


def draw_findings(path, image, pose, seen, tiers):
    """The picture with a line around the box and a cross in every empty bin found."""
    image = image.copy()
    if seen is not None:
        size = bins.stack.SIZE
        corners = [*seen.spot, seen.yaw, *size[:2], tiers * size[2]]
        corners = blocks.box_corners(corners)
        top = blocks.in_picture(pose, corners[blocks.BOX[:, 2] == 1])
        lines = [cv2.convexHull(np.rint(top).astype(np.int32))]
        for number in seen.empty:
            for way in SETUP["cross_m"] * np.eye(2):
                ends = seen.bins[number] + np.array([-way, way])
                ends = np.column_stack((ends, [pick.DESK + bins.FLOOR] * 2))
                pixels = np.rint(blocks.in_picture(pose, ends)).astype(np.int32)
                lines.append(pixels[:, None])
        cv2.polylines(image, lines, True, (255, 0, 160), 2, cv2.LINE_AA)
    bins.save(path, image)


def report(rows):
    """Median and largest error of every set of marks, camera, table and fault."""
    keys = "marks", "camera", "table", "fault"
    print(
        f"\n{'marks':11}{'camera':8}{'table':6}{'box mm':>13}{'bins mm':>13}"
        f"{'empty bins':>12}{'full as empty':>15}{'unread':>8}{'stops':>7}"
    )
    for names in dict.fromkeys(tuple(row[key] for key in keys) for row in rows):
        own = [row for row in rows if tuple(row[key] for key in keys) == names]
        box = [row["box_mm"] for row in own if row["box_mm"] != ""]
        floors = [float(error) for row in own for error in row["bins_mm"].split()]
        count = {
            name: sum(row[name] for row in own)
            for name in ("empty_bins", "found", "full_as_empty")
        }
        print(
            f"{names[0]:11}{names[1]:8}{names[2]:6}{middle_and_worst(box):>13}"
            f"{middle_and_worst(floors):>13}"
            f"{count['found']:>8}/{count['empty_bins']:<3}{count['full_as_empty']:>15}"
            f"{sum(bool(row['unread']) for row in own):>8}"
            f"{sum(bool(row['reason']) for row in own):>7}  {names[3]}"
        )


def middle_and_worst(values):
    return f"{np.median(values):.2f} / {max(values):.2f}" if values else "-"


def episode(study, seed, condition, error=None):
    """A whole episode through scripts/eval30.py, so the released judge decides."""
    with TemporaryDirectory() as folder, chdir(folder), study.running():
        row = eval30.evaluate(seed, condition, error)
    own = describe(study, condition, error) | {"trusted": int(study.trust)}
    return {**own, **row, "files": versions()["files"]}


def hidden_cells(seeds):
    """In how many layouts something hides a cell of a floor pattern. No picture.

    For every place of a camera that looks straight down. The arm is folded, as before
    every picture, and the bins are empty. C-02 moves the camera a little.
    """
    beside = SETUP["cell_beside_m"] * np.array(
        [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
    )
    cells = (bins.grid()[0][:, None] + beside).reshape(-1, 2)
    height = pick.DESK + bins.FLOOR + 2 * pick.PAPER  # just above the print
    counts, near = {}, 2 * pick.PAPER
    places = list(product(SETUP["hidden_ahead_m"], SETUP["hidden_above_m"]))
    for seed in seeds:
        layout = bin_layout.draw(seed, "camera")
        model = bins.build(TAG, bins.BIN_IDS, True, False, ())
        empty = replace(layout, condition="layout", stored={}, camera=(0.0,) * 6)
        bin_layout.arrange(model, empty)
        root = model.body_rootid[model.body("base").id]
        points = [
            np.array(place[:2]) + bins.turned(cells, place[2])
            for place in layout.bins.values()
        ]
        points = np.concatenate(points)
        points = np.column_stack((points, np.full(len(points), height)))
        for wrist in (1, -1):  # as folded now, and with the wrist the other way round
            data = bins.start(model)
            data.joint("wrist_roll").qpos[0] *= wrist
            mj.mj_forward(model, data)
            for ahead, above in places:
                eye = np.array([ahead, 0, pick.DESK + above]) + layout.camera[:3]
                ways = points - eye
                long = np.linalg.norm(ways, axis=1)
                geoms, hits = np.empty(len(ways), np.int32), np.empty(len(ways))
                mj.mj_multiRay(
                    *(model, data, eye, (ways / long[:, None]).ravel()),
                    *(mj.MjvOption().geomgroup, True, -1, geoms, hits, None),
                    *(len(ways), 2 * long.max()),
                )
                hidden = (hits >= 0) & (hits < long - near)
                own = model.body_rootid[model.geom_bodyid[np.maximum(geoms, 0)]] == root
                count = counts.setdefault((ahead, above, wrist), [0, 0, 0])
                for number, cause in enumerate((hidden, hidden & own, hidden & ~own)):
                    count[number] += bool(cause.any())
    names = "hidden", "by_arm", "by_wall"
    return [
        {"ahead_m": ahead, "above_m": above, "wrist_deg": 90 * wrist}
        | {"layouts": len(seeds), **dict(zip(names, count, strict=True)), **versions()}
        for (ahead, above, wrist), count in sorted(counts.items())
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "what",
        choices=("hidden", "pictures", "episodes"),
        help="hidden: floor cells that something hides, for many places of the camera. "
        "pictures: errors in one picture. episodes: whole episodes and their judge",
    )
    parser.add_argument("--marks", nargs="+", choices=SETS, default=["now"])
    parser.add_argument("--camera", nargs="+", choices=CAMERAS, default=["now"])
    parser.add_argument(
        "--table",
        nargs="+",
        choices=TABLES,
        default=["wood"],
        help="colour of the table top. wood: as in the scene",
    )
    parser.add_argument(
        "--seeds", type=int, nargs=2, default=(1000, 1029), metavar=("FIRST", "LAST")
    )
    parser.add_argument("--condition", choices=bin_layout.CONDITIONS, default="camera")
    for name, sizes, action in (
        ("error", bin_errors.ERRORS, "store"),
        ("fault", FAULTS, "append"),  # several of them, one after the other
    ):
        words = "; ".join(f"{name}: {size}" for name, size in sizes.items())
        parser.add_argument(
            f"--{name}", nargs=2, metavar=("NAME", "SIZE"), action=action, help=words
        )
    parser.add_argument(
        "--tiers",
        type=int,
        nargs=2,
        choices=(1, 2),
        default=(2, 2),
        metavar=("STAND", "TOLD"),
        help="pictures: boxes that stand on each other, and what the robot is told",
    )
    parser.add_argument(
        "--sharp",
        action="store_true",
        help="the drawn pictures, without the blur and the noise of a camera",
    )
    parser.add_argument(
        "--trust",
        action="store_true",
        help="episodes: go on when a check of the reference says why to stop",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("results/marks"), help="folder for the tables"
    )
    parser.add_argument("--save", type=Path, help="folder for the pictures")
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    if args.what != "pictures" and tuple(args.tiers) != (2, 2):
        parser.error("--tiers is for pictures")
    if args.trust and any(not SETS[name] or SETS[name].others for name in args.marks):
        parser.error("--trust is for the marks that this file reads, not now or joined")
    try:
        error = (args.error[0], float(args.error[1])) if args.error else None
        faults = [(name, float(size)) for name, size in args.fault or []] or [None]
        if error:
            bin_errors.check(*error)
        how = {"trust": args.trust or args.what == "pictures", "photo": not args.sharp}
        studies = choose((args.marks, args.camera, args.table), faults, how)
        for folder in filter(None, (args.save, args.out)):
            folder.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as wrong:
        parser.error(str(wrong))
    seeds = range(first, last + 1)
    setting = [args.condition, *(args.error or [])]
    ways = ["sharp"] * args.sharp + ["trusted"] * args.trust + [str(first), str(last)]
    if args.what == "hidden":
        words = [args.what, str(first), str(last)]
        table(args.out, words, hidden_cells(seeds), tell_hidden)
    elif args.what == "pictures":
        if tuple(args.tiers) != (2, 2):
            setting += ["tiers", *map(str, args.tiers)]
        setting += ["faults"] * bool(args.fault)
        rows = (
            compare(
                *(study, seed, args.condition, error),
                *(picture(args.save, study, seed), args.tiers),
            )
            for study in studies
            for seed in seeds
        )
        report(table(args.out, [args.what, *setting, *ways], rows, tell))
    else:
        for study in studies:
            words = [*study.words(), *setting, *study.fault_words(), *ways]
            print(f"\n{' '.join(words)}")
            rows = (episode(study, seed, args.condition, error) for seed in seeds)
            with eval30.create(path(args.out, words), numbered=True) as stream:
                eval30.report(eval30.fill(stream, rows))
                print(f"Wrote {stream.name}")


def choose(names, faults, how):
    """All sets in which the reference fits into the picture, with every fault."""
    studies = []
    for marks, camera, top in product(*names):
        try:
            studies += [Study(marks, camera, f, table=top, **how) for f in faults]
        except ValueError as wrong:
            print(f"Left out {marks} {camera}: {wrong}")
    if not studies:
        raise ValueError("Nothing is left to do")
    return studies


def path(folder, words):
    return folder / f"{'_'.join(words)}.csv"


def picture(folder, study, seed):
    words = [*study.words(), *study.fault_words(), str(seed)]
    return folder and folder / f"{'_'.join(words)}.png"


def table(folder, words, rows, tell):
    """Write a line after every row, because a long study may be interrupted."""
    done = []
    with eval30.create(path(folder, words), numbered=True) as stream:
        for row in rows:
            if not done:
                writer = csv.DictWriter(stream, row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            stream.flush()
            done.append(row)
            tell(row)
        print(f"Wrote {stream.name}")
    return done


def tell_hidden(row):
    print(
        f"{1000 * row['ahead_m']:4.0f} mm ahead, {1000 * row['above_m']:5.0f} mm above,"
        f" wrist {row['wrist_deg']:3}: {row['hidden']:3} of {row['layouts']}"
        f" (arm {row['by_arm']}, wall {row['by_wall']})"
    )


def tell(row):
    print(
        f"{row['marks']:11}{row['camera']:8}{row['table']:6}seed {row['seed']}"
        f"  box {row['box_mm']} mm"
        f"  bins {row['bins_mm']} mm  {row['reason']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
