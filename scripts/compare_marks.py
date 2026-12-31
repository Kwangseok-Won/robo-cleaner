"""Take marks away, add phones and move the camera, and see what the robot still finds.

docs/fewer_marks.md asks how many printed marks are needed, from the easiest episode to
the one that the robot is evaluated with, and what a second and a third camera change.
This study runs the released program with some functions exchanged inside this process:
those that build the scene, take a picture, read it and choose a place in it. The path,
the guard and the judge stay as they are, and the robot uses nothing of this file.

  --marks   which marks are there. "now" leaves the released program as it is. "joined"
            has the marks 1 to 4 on one sheet: the released sense() still reads the
            picture and is only told where they are now. All other sets take the marks
            off the box and off the rims of the bins, and this file reads the picture.
            "sheet_only" takes the checkerboards out of the bins as well, so one printed
            sheet is left. scripts/bin_shapes.py finds the bins by their walls then.
  --phones  how many cameras take a picture at the same moment: 1, the one above the
            table, 2 with the one in front of the robot, 3 with the one on its right
            side. Only "sheet_only" and "bare" look at more than the first picture.
  --camera  where the first camera hangs and what it sees, see [compare_marks.camera] in
            config/robo_cleaner.toml. Its angle of view, the size of its picture and the
            camera matrix change together. A wrong pair of them gives no error, only
            wrong places.
  --table   colour of the table top, see [compare_marks.table].
  --level   how much lies on the table, from 1, one box and one bin, to 5, a tower of
            two boxes and three bins that may be full. 5 is what the released robot is
            evaluated with. A lower level leaves things out. A box that stands alone
            goes the other way of the released program: its carry has no correction, so
            it lands some 3 mm beside the middle. So compare sets at the same level.
  --condition  "camera" knocks every camera a little. The colours and the brightness of
            scripts/bin_layout.py leave them where they are. "side_window",
            "back_window" and "even" change where the light comes from, with the knock.

The pictures are a little soft and noisy, like those of a real camera. With --sharp they
stay as they are drawn, and then "now" and "now" are exactly the released program.

Like scripts/find_blocks.py it has two halves. The World places the marks and keeps the
truth. The Controller gets the pictures, the measured place of the reference and the
places where somebody hung the cameras.

Usage (from the repository root):
    uv run --locked python scripts/compare_marks.py episodes --level 1 2 3 4 5 \
        --marks sheet_only --camera s8_here --phones 3 --table wood white
    uv run --locked python scripts/compare_marks.py pictures --marks now joined \
        --table wood white
    uv run --locked python scripts/compare_marks.py things --phones 1 2 3
    uv run --locked python scripts/compare_marks.py hidden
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
from functools import cache, partial
from itertools import product, zip_longest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bin_capture
import bin_errors
import bin_layout
import bin_shapes as shapes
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
PHONES = {  # the second and the third camera, in this order
    name: pick.CONFIG["bin_views"][own["view"]] | own
    for name, own in SETUP["phone"].items()
}
TABLES = {"wood": None, **SETUP["table"]}  # the first one as it is in scenes/table.xml
ROOMS = {  # where the light comes from. All others have the lamp of the scene
    "side_window": blocks.LIGHTS["window at the side"],
    "back_window": blocks.LIGHTS["window behind"],
    "even": blocks.Light(**SETUP["even_light"]),
}
CONDITIONS = *bin_layout.CONDITIONS, *ROOMS
SHOWN = ("noise", "lens", "smudge", "base")  # the errors that a picture alone shows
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
    plates: bool = True  # beside the bins, on which the rim marks 6 to 8 are


SETS = {
    "now": None,  # marks 1 to 8 and the checkerboards, read by the released program
    "joined": Marks("sheet", others=True),  # the same, but marks 1 to 4 on one sheet
    "sheet": Marks("sheet"),
    "sheet_rough": Marks("sheet", fine=False),
    "large": Marks("large"),
    "small": Marks("small"),
    "diagonal": Marks("diagonal"),
    "sheet_only": Marks("sheet", floors=False),  # nothing else is printed at all
    "bare": Marks("sheet", floors=False, plates=False),  # and nothing is made for it
    "once": Marks("sheet", stays=False),
}


@dataclass(frozen=True)
class Level:
    """What lies on the table."""

    bins: tuple[int, ...]
    boxes: int  # that stand on each other. The robot moves the upper one.
    full: bool  # whether a bin may hold a box already


LEVELS = {  # each has one thing more on the table than the one before
    1: Level((6,), 1, full=False),
    2: Level((6,), 1, full=True),
    3: Level((6, 7), 1, full=True),
    4: Level((6, 7, 8), 1, full=True),
    5: Level((6, 7, 8), 2, full=True),
}
FAULTS = {  # what can be wrong with the reference, and what the size means
    "corner": "side of a dark square whose middle lies on one corner of it, in metres",
    "smudge": "blur of a fingerprint on the lens over its first mark, in pixels of 640",
    "shrunk": "share by which the printer made it too small, from 0 to below 1",
    "turned": "how far it lies turned, in degrees",
    "moved": "how far it lies beside its measured place, in metres",
    "nearer": "how far it lies nearer to the arm than that, in metres",
}


def check_fault(name, size):
    """Refuse an unknown fault and a size that it cannot have, before anything moves."""
    if name not in FAULTS:
        raise ValueError(f"Unknown fault: {name}")
    fits = {"corner": size > 0, "smudge": size > 0, "shrunk": 0 <= size < 1}
    if not (np.isfinite(size) and fits.get(name, True)):
        raise ValueError(f"{size:g} is no size of {name}: {FAULTS[name]}")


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


def aimed(phone):
    """The same for a phone that looks at a point of the table, with a level picture."""
    eye, aim = np.array(phone["position_m"]), np.array(phone["aim_m"])
    ahead = (aim - eye) / np.linalg.norm(aim - eye)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    axes = np.column_stack((right, np.cross(ahead, right), ahead))
    return blocks.rigid(axes, np.add(eye, (0, 0, pick.DESK)))


def matrix(phone):
    """The camera matrix of a phone whose picture is as large as that of the first."""
    with patch.object(blocks, "FOVY", phone["fovy_deg"]):
        return blocks.intrinsics()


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


def move_light(model, room):
    """As World.set_light() and World.photo() of scripts/find_blocks.py do it."""
    lamp, head = model.light(0), model.vis.headlight
    if room.lamp:
        ahead = np.array([0.15, 0, 0.42]) - room.lamp
        lamp.pos[:], lamp.dir[:] = room.lamp, ahead / np.linalg.norm(ahead)
    lamp.diffuse[:] *= room.power
    head.diffuse[:] *= room.sky
    head.ambient[:] *= room.sky


def turn_like_a_tower(model):
    """A box that lies on the table alone gets the direction of the boxes of a tower.

    bin_layout.arrange() then moves and turns it as in the drawing of the layout.
    """
    place = model.joint("box_free").qposadr[0]
    for pose in (model.qpos0, *model.key_qpos):
        pose[place + 3 : place + 7] = np.sqrt([0.5, 0, 0, 0.5])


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


def add_thing(spec, number, kind, bright):
    """Something that somebody left in a bin. Study.place() moves it there.

    It lies beside a wall. In the bins 6 and 7 that is the one next to the first camera,
    which hides a little of what lies behind it, and in 8 the farthest one. bright: of
    its grey, 1 is the brightest. The bin itself has 0.82, and the paper of a mark 1.
    """
    shape = SETUP["thing"][kind]
    half, wall = np.array(shape["size_m"]) / 2, shapes.INNER
    turn = np.deg2rad(shape["turn_deg"])
    reach = np.abs((np.sin(turn), np.cos(turn))) @ half[:2]  # towards the wall
    side = -1 if number % 2 else 1
    body = spec.worldbody.add_body(
        name=f"thing_{number}",
        pos=[
            0,
            side * (wall - reach) * shape["aside"],
            pick.DESK + bins.FLOOR + half[2],
        ],
        quat=[np.cos(turn / 2), 0, 0, np.sin(turn / 2)],
    )
    geom = {"type": mj.mjtGeom.mjGEOM_BOX, "size": half}
    if shape["round"]:  # it lies along its own x axis
        geom = {
            "type": mj.mjtGeom.mjGEOM_CAPSULE,
            "size": [half[2], half[0] - half[2], 0],
        }
        geom["quat"] = [np.sqrt(0.5), 0, np.sqrt(0.5), 0]
    body.add_geom(rgba=[bright, bright, bright, 1], contype=0, conaffinity=0, **geom)


class Study:
    """One set of marks seen by the cameras, while released functions are exchanged.

    table: one of TABLES.
    level: one of LEVELS.
    phones: how many cameras there are, the first one with it.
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
        level=5,
        phones=1,
        trust=False,
        photo=False,
    ):
        self.names = {"marks": marks, "camera": camera, "phones": phones}
        self.names |= {"table": table, "level": level}
        self.level, self.tower = LEVELS[level], LEVELS[level].boxes == 2
        self.marks, self.camera, self.fault = SETS[marks], CAMERAS[camera], fault
        self.color, self.trust, self.photo = TABLES[table], trust, photo
        self.own = self.marks and self.marks.reference not in ("corners", "diagonal")
        self.as_released = not self.marks or self.marks.others
        self.by_shape = bool(self.marks) and not self.marks.floors
        self.phones = dict(list(PHONES.items())[: phones - 1])
        if self.phones and not self.by_shape:
            raise ValueError(f"The set {marks} looks at the first picture only")
        if fault:
            check_fault(*fault)
            if not self.own:
                raise ValueError("A fault needs a reference that lies there alone")
        widest = max((one["fovy_deg"] for one in self.phones.values()), default=0)
        if widest > self.camera["fovy_deg"]:
            raise ValueError("A phone sees more than the first camera does")
        if self.border() < SETUP["border_min_px"]:
            raise ValueError(f"The reference does not fit into the picture of {camera}")
        self.released, self.model, self.look, self.spoil = {}, None, None, None
        self.misplace = self.smear = None  # what --error does, see prepare()
        self.first = self.known = None  # the first picture and what it told, or else
        self.untold = ""  # why it told nothing
        self.goal = None  # the measured place that the robot goes to
        self.seed, self.others, self.thing = 0, {}, None  # see draw(), read(), place()
        self.room = None  # one of ROOMS, see draw()

    def border(self):
        """Pixels between the reference and the edge of the picture, before a knock."""
        reference = self.marks.reference if self.marks else "corners"
        points = np.concatenate(list(measured(reference).values()))
        with lens(self.camera):
            pixels = blocks.in_picture(hung(self.camera), points)
        return np.minimum(pixels, np.array(self.camera["size_px"]) - 1 - pixels).min()

    def words(self):
        """For the name of a file: marks and camera, and what is not as in the scene."""
        marks, camera, phones, table, level = self.names.values()
        more = [f"phones{phones}"] * self.by_shape + [table] * bool(self.color)
        return [marks, camera, *more, *[f"level{level}"] * (level != 5)]

    def fault_words(self):
        return ["fault", self.fault[0], f"{self.fault[1]:g}"] if self.fault else []

    @contextmanager
    def running(self):
        """The released program with this study in it. Afterwards it is as before."""
        self.released = {"build": bins.build, "sense": bins.sense, "plan": bins.plan}
        self.released["prepare"] = bin_errors.prepare
        self.misplace = self.smear = None
        with ExitStack() as swaps:
            swaps.enter_context(lens(self.camera))
            swaps.enter_context(patch.object(bin_errors, "prepare", self.prepare))
            swaps.enter_context(patch.object(bins, "build", self.build))
            if self.marks or self.photo:
                swaps.enter_context(patch.object(bins, "sense", self.sense))
            if not self.as_released:
                swaps.enter_context(patch.object(bins, "plan", self.plan))
            if self.own and self.as_released:
                # All that the released sense() is told: where the marks 1 to 4 are.
                places = [spot.tolist() for spot, _ in squares("sheet").values()]
                swaps.enter_context(patch.dict(pick.TASK, desk_xy_m=places))
            self.released |= {"draw": bin_layout.draw, "arrange": bin_layout.arrange}
            swaps.enter_context(patch.object(bin_layout, "draw", self.draw))
            swaps.enter_context(patch.object(bin_layout, "arrange", self.arrange))
            if self.level != LEVELS[5]:
                self.released["run"] = bins.run
                swaps.enter_context(patch.object(bins, "BIN_IDS", self.level.bins))
                swaps.enter_context(patch.object(bins, "run", self.run))
            if self.phones:
                self.released["read"] = bin_capture.read
                swaps.enter_context(patch.object(bin_capture, "read", self.read))
            yield self

    def run(self, **options):
        """In the place of multi_bin.run(). A person says how high the boxes stand."""
        return self.released["run"](**options | {"tower": self.tower})

    def draw(self, seed, condition="layout"):
        """In the place of bin_layout.draw(). The same places, but fewer things."""
        self.seed, self.room = seed, ROOMS.get(condition)
        with patch.object(bins, "BIN_IDS", LEVELS[5].bins):
            known = "camera" if self.room else condition
            layout = self.released["draw"](seed, known)
        here = {number: layout.bins[number] for number in self.level.bins}
        full = {n: p for n, p in layout.stored.items() if self.level.full and n in here}
        return replace(layout, bins=here, stored=full)

    def arrange(self, model, layout):
        """In the place of bin_layout.arrange(). Every phone gets a knock of its own."""
        self.released["arrange"](model, layout)
        limits = [bin_layout.SETUP[f"camera_{how}"] for how in ("shift_m", "turn_deg")]
        for number, name in enumerate(self.phones):
            draw = np.random.default_rng((self.seed, number)).uniform(-1, 1, (2, 3))
            shift, turn = draw * np.array([limits]).T * (layout.condition == "camera")
            view, knock, pose = model.camera(name), np.empty(4), np.empty(4)
            view.pos[:] += shift
            mj.mju_euler2Quat(knock, np.deg2rad(turn), "xyz")
            mj.mju_mulQuat(pose, view.quat, knock)
            view.quat[:] = pose
        if self.room:
            move_light(model, self.room)
        if self.thing:
            self.place(model, layout)

    def read(self, renderer, data, *request):
        """In the place of bin_capture.read(). All phones at the same moment."""
        image = self.released["read"](renderer, data, *request).copy()
        for name in self.phones:
            renderer.update_scene(data, camera=name)
            self.others[name] = renderer.render().copy()
        return image

    def prepare(self, seed, *error):
        """In the place of bin_errors.prepare(), for a picture and for an episode alike.

        The lens is exchanged by now, so the error fits this camera. "base" moves the
        marks 1 to 4 of the released scene. If another reference lies there, build()
        moves that one by the same draw, before anybody calibrates with it.
        """
        faults = self.released["prepare"](seed, *error)
        self.smear = faults.spoil  # the first picture of "once" has the same lens
        if "base" not in bin_errors.sizes(error) or not self.own:
            return faults
        self.misplace = faults.disturb
        return faults._replace(disturb=lambda model: None)

    def build(self, *args, **options):
        """The released scene with this camera and these marks."""
        load = pick.load_spec

        def with_reference(path):
            spec = load(path)
            if self.own:
                lay_reference(spec, self.marks.reference)
            for name, phone in self.phones.items():
                pose, quat = aimed(phone), np.empty(4)
                axes = pose[:3, :3] @ np.diag([1, -1, -1])
                mj.mju_mat2Quat(quat, axes.ravel())
                view = spec.worldbody.add_camera(name=name, pos=pose[:3, 3], quat=quat)
                view.fovy = phone["fovy_deg"]
            if self.thing:
                for number in self.level.bins:
                    add_thing(spec, number, *self.thing)
            return spec

        with patch.object(pick, "load_spec", with_reference):
            model = self.released["build"](*args, **options)
        place_camera(model, self.camera)
        if not self.tower:
            turn_like_a_tower(model)
        if self.color:
            model.geom("desk").rgba[:3] = self.color
        self.model, self.spoil = model, None
        self.look = self.first = self.known = self.goal = None
        self.untold, self.others = "", {}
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
                self.calibrate(model)
        return model

    def take_marks_away(self, model):
        """Invisible, as in scripts/bin_recheck.py. They never touch anything."""
        used = [] if self.own else [*squares(self.marks.reference)]
        used += [pick.BOX, *bins.BIN_IDS] if self.marks.others else []
        printed = *pick.DESK_TAGS, pick.BOX, *bins.BIN_IDS
        hidden = [f"marker_{n}" for n in printed if n not in used]
        if not self.marks.floors:
            cells = range(bins.TASK["grid_cells"] ** 2)
            hidden += [f"grid_{n}_{i}" for n in bins.BIN_IDS for i in cells]
        for name in hidden:
            model.geom(name).rgba[3] = 0
        if not self.marks.plates:  # these would touch something
            for number in bins.BIN_IDS:
                plate = model.geom(f"tab_{number}")
                plate.rgba[3] = plate.contype[0] = plate.conaffinity[0] = 0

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
                self.spoil = self.released["prepare"](0, "smudge", 1).spoil
        elif name == "shrunk":
            model.geom_pos[parts, :2] *= 1 - size
            model.geom_size[parts, :2] *= 1 - size
        elif name == "turned":
            half = np.deg2rad(size) / 2
            body.quat[:] = [np.cos(half), 0, 0, np.sin(half)]
        elif name == "moved":
            body.pos[1] += size
        else:  # nearer
            body.pos[0] -= size

    def calibrate(self, model):
        """One picture before anybody touches the camera. Then the reference goes.

        No episode has begun yet. So a picture in which a mark cannot be read is kept
        like any other answer, and sense() stops the robot with it.
        """
        data = bins.start(model)
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            image = bin_capture.read(renderer, data, "calibration", 1).copy()
        self.first = self.shown(self.smear(image) if self.smear else image)
        model.geom_rgba[model.geom_bodyid == model.body("reference").id, 3] = 0
        try:
            most = SETUP["table_off_max_m"]
            self.known = calibrate(self.first, self.marks, hung(self.camera), most)
        except ValueError as fault:
            self.untold = str(fault)

    def place(self, model, layout):
        """Put the things of add_thing() into the bins that are empty."""
        for number, (x, y, heading) in layout.bins.items():
            body = model.body(f"thing_{number}")
            if number in layout.stored:
                body.pos[2] = -1  # below the floor of the room
                continue
            beside, turn = body.pos[:2].copy(), heading + 2 * np.arccos(body.quat[0])
            body.pos[:2] = np.add((x, y), bins.turned(beside, heading))
            body.quat[:] = [np.cos(turn / 2), 0, 0, np.sin(turn / 2)]

    def shown(self, image):
        """The picture as the lens and then the sensor of the camera give it."""
        image = self.spoil(image) if self.spoil else image
        return as_photo(image) if self.photo else image

    def sense(self, image, tag, ids, tower):
        """In the place of multi_bin.sense(). Everything it returns is measured.

        No mark shows the number of a bin any more. The numbers from 1 on only keep the
        measured places apart, see plan().
        """
        image = self.shown(image)
        if self.as_released:
            return self.released["sense"](image, tag, ids, tower)
        if tag != TAG or tuple(ids) != bins.BIN_IDS:
            raise ValueError("The study has AprilTags and all bins of its level")
        self.look = look = Look(self.marks, self.camera, self.known, self.trust)
        if self.untold:
            raise ValueError(self.untold)
        tiers = 2 if tower else 1
        if self.by_shape:
            others = {
                n: as_photo(i) if self.photo else i for n, i in self.others.items()
            }
            look.compare(image, others, tiers)
        else:
            look.read(image, tiers)
        # With checkerboards only the empty bins are known.
        known = [one.place[:2] for one in look.bins] or look.floors
        if any(bins.too_near(look.spot, place) for place in known):
            raise ValueError("Box too near a bin")
        places = dict(enumerate(look.floors, 1))
        return bins.Observation(look.spot, look.yaw, places, tuple(places))

    def plan(self, observation, target, tower, area, room=None):
        """In the place of multi_bin.plan(). The robot chooses a place by its picture.

        Only the judge has to know which bin that is, so its number is looked up after
        the choice, however far beside the bin the place is. A target is the answer of
        an earlier call: a retry goes to the place next to the one that it chose then.
        """
        own = None
        if target is not None:
            if self.goal is None:
                raise ValueError("Unknown destination")
            near = {
                number: np.linalg.norm(observation.bins[number] - self.goal)
                for number in observation.empty
            }
            own = min(near, key=near.get, default=None)
            if own is None or near[own] > bins.HALF:  # no other bin is that near
                raise ValueError("Selected bin is occupied or obscured")
        number, moves = self.released["plan"](observation, own, tower, area, room)
        if target is None:
            self.goal = observation.bins[number]
            target = self.bin_at(self.goal)
        return target, moves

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

    def bin_at(self, place):
        """The bin next to a measured place. For the judge and for the tables only,
        because it comes from the true places.
        """
        away = {
            number: np.linalg.norm(self.model.body(body_name(number)).pos[:2] - place)
            for number in bins.BIN_IDS
        }
        return min(away, key=away.get)

    def bin_near(self, place):
        """The same, or None if the place is too far beside the middle of that bin."""
        number = self.bin_at(place)
        middle = self.model.body(body_name(number)).pos[:2]
        near = np.linalg.norm(middle - place) <= bins.stack.STACK["center_max_m"]
        return number if near else None


# --- Controller: the picture, measured sizes and the joint readings only. ---


@cache
def arm():
    return blocks.arm_model()


def masked(pose):
    """Where the folded arm may be in the picture, from the joint readings."""
    joints = pick.CONFIG["posture_rad"]["standby"]
    return blocks.arm_in_picture(arm(), joints, pose)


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
        if points.min() < 0 or (points > np.array(gray.shape[::-1]) - 1).any():
            raise ValueError("Reference not read: a mark is cut off")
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


def table_off(view):
    """Metres between the edges of the table and where this pose puts them.

    The table is no print, and the planner knows its edges anyway. So they tell what the
    paper cannot: that it lies in a wrong place or turned, or came out too small. They
    also show that somebody touched the camera. A camera above the table sees the two
    long edges only, and a move along them stays unnoticed. None if no edge is clear.
    """
    area, reach = default_workspace(), SETUP["table_reach_m"]
    half, near = (
        round(length / SETUP["table_sample_m"])
        for length in (reach, SETUP["table_clear_m"])
    )
    across, worst = np.linspace(-reach, reach, 2 * half + 1), None
    size = np.array([blocks.WIDTH, blocks.HEIGHT])
    for axis, out in product((0, 1), (-1, 1)):
        limit = area.lower if out < 0 else area.upper
        ends = area.lower[1 - axis], area.upper[1 - axis]
        along = np.arange(*ends, SETUP["table_step_m"])
        points = np.full((len(along), len(across), 3), area.top)
        points[..., axis] = limit[axis] + out * across
        points[..., 1 - axis] = along[:, None]
        pixels = blocks.in_picture(view.pose, points.reshape(-1, 3))
        pixels = pixels.reshape(*points.shape[:2], 2)
        known = ((pixels >= 1) & (pixels <= size - 2)).all(axis=2)
        u, v = np.clip(np.rint(pixels).astype(int), 0, size - 1).transpose(2, 0, 1)
        known &= ~view.hidden[v, u]
        # To both sides, as far as the picture goes and nothing is in between
        inside, outside = (
            np.logical_and.accumulate(side, axis=1)
            for side in (known[:, half::-1], known[:, half:])
        )
        known = np.hstack((inside[:, :0:-1], outside))
        shown = known[:, half - near : half + near + 1].all(axis=1)
        if shown.sum() < SETUP["table_places_min"]:
            continue
        pixels, at, known = pixels[shown], along[shown], known[shown]
        way = np.gradient(pixels, axis=1)
        step = np.linalg.norm(way, axis=2, keepdims=True)
        way /= step
        pixel = SETUP["table_sample_m"] / np.median(step)  # its size on the table
        spots = pixels.astype(np.float32)
        right, down = (
            cv2.remap(slope, spots[..., 0], spots[..., 1], cv2.INTER_LINEAR)
            for slope in view.slopes
        )
        steep = abs(right * way[..., 0] + down * way[..., 1])[:, 1:-1]
        # From the table outwards, the first clear edge. Its side face has another below
        # that, which is the steeper one above a bright floor
        padded = np.pad(steep, ((0, 0), (1, 1)))
        peak = (steep >= padded[:, :-2]) & (steep > padded[:, 2:])
        peak &= known[:, :-2] & known[:, 2:]
        peak &= steep >= SETUP["table_slope_min"]
        clear = peak.any(axis=1)
        off, at = across[1:-1][peak.argmax(axis=1)][clear], at[clear]
        if len(at) < SETUP["table_places_min"]:
            continue
        # At some places another thing is seen first, such as a mark of the sheet. It
        # would tilt the line, so what is far from most of the others does not count.
        one, other = np.triu_indices(len(at), 1)
        slope = np.median((off[other] - off[one]) / (at[other] - at[one]))
        level = off - slope * at
        used = abs(level - np.median(level)) <= SETUP["table_other_px"] * pixel
        if used.sum() < SETUP["table_places_min"]:
            continue  # the places show different things
        for _ in range(5):  # a thing near the edge touches some places
            line = np.polyfit(at[used], off[used], 1)
            rest = abs(np.polyval(line, at) - off)
            used = rest <= max(2.5 * np.median(rest), SETUP["table_line_px"] * pixel)
        # Where the floor behind it is as bright as the table, no edge is there to see
        ragged = np.median(rest) > SETUP["table_ragged_max_m"]
        if ragged or used.sum() < SETUP["table_places_min"]:
            continue
        far = abs(np.polyval(line, [at.min(), at.max()])).max()
        worst = max(worst or 0, float(far))
    return worst


def doubt(view, found, corners, planned, most):
    """Why this camera pose should not be used, or an empty text.

    One bad corner of a single square bends the pose and leaves hardly any error in the
    picture, so the pose is compared with what else is known: the place where the camera
    was hung and the edges of the table. planned: that place. most: how far the edges
    may be from their places, in metres.
    """
    pose = view.pose
    if corners:
        pixels = np.concatenate([found[number] for number in corners])
        error = blocks.in_picture(pose, np.concatenate(list(corners.values()))) - pixels
        worst = np.linalg.norm(error, axis=1).max()
        if not worst <= SETUP["reference_error_max_px"]:
            return f"Reference bent or covered: a corner {worst:.1f} px off"
        away, turn = apart(pose, planned)
        limits = 1000 * SETUP["camera_off_max_m"], SETUP["camera_turn_max_deg"]
        if away > limits[0] or turn > limits[1]:
            where = f"{away:.0f} mm and {turn:.1f} deg off"
            return f"Reference or camera in a wrong place: {where}"
    off = table_off(view)
    if off is None:
        return "No edge of the table in sight to check the camera with"
    if off > most:
        cause = "Reference in a wrong place or size" if corners else "Camera moved"
        return f"{cause}: table edge {1000 * off:.1f} mm off"
    return ""


def on_table(white, outline, mask):
    """Whether the plain table lies around it. Around a box in a bin is the checkerboard
    of its floor, so there is black and white, whatever colour the table has."""
    area = np.zeros(mask.shape, np.uint8)
    cv2.fillConvexPoly(area, np.rint(outline.pixels).astype(np.int32), 1)
    inner, outer = (
        cv2.dilate(area, np.ones([2 * round(n * blocks.WIDTH / 640) + 1] * 2)) > 0
        for n in SETUP["ring_px"]
    )
    ring = outer & ~inner & ~mask
    if not ring.any():
        return False
    light = cv2.cvtColor(white, cv2.COLOR_RGB2GRAY)[ring]
    dark, bright = light <= SETUP["ring_dark_max"], light >= SETUP["ring_bright_min"]
    return min(dark.mean(), bright.mean()) <= SETUP["ring_share_max"]


def find_box(white, pose, mask, tiers):
    """Place and direction of the box from its coloured outline.

    It stands on the table, while the other boxes lie in bins. A top that is one tier
    higher looks larger, so an outline of another size is not the told box. That takes
    the place of the height check of mark 5.
    """
    limits = {"box": ((shapes.SETUP["box_hue"],), blocks.STRONG, blocks.FADED)}
    size, fits = bins.stack.SIZE, []
    for outline in blocks.find_outlines(white, pose, mask, limits)["box"]:
        if not on_table(white, outline, mask):
            continue
        box, _, sure = blocks.fit_box([outline], (*size[:2], tiers * size[2]))
        same = abs(shapes.edge_offset(outline, box)) <= shapes.SETUP["box_edge_max_px"]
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


@dataclass(frozen=True)
class Known:
    """What a picture of the reference tells about the camera."""

    view: shapes.View
    found: dict[int, np.ndarray]  # its marks, for the colour of the light as well
    doubt: str  # why the pose should not be used, or an empty text

    def again(self, image):
        """Another picture of the same camera, when nobody has touched it."""
        white = in_daylight(image, self.view.image, self.found)
        return replace(self.view, image=image, white=white)


def in_daylight(image, paper, found):
    """The picture as white light of the usual brightness would show it.

    So the limits for colours hold in every light. paper: the picture in which the marks
    were found.
    """
    lit = [blocks.paper_color(paper, corners).max() for corners in found.values()]
    return blocks.whiten(image * (SETUP["paper_level"] / max(lit)), paper, found)


def calibrate(image, marks, planned, most, beyond=False):
    """The camera pose from the marks of the reference. All of them must be read.

    planned: where the camera was hung. most: see doubt(). beyond: True for the pixels
    that this camera has not seen.
    """
    corners = measured(marks.reference)
    found = read_reference(image, corners, marks.fine)
    pose = camera_from(found, corners)
    white = in_daylight(image, image, found)
    view = shapes.View(image, white, pose, masked(pose) | beyond)
    return Known(view, found, doubt(view, found, corners, planned, most))


class Look:
    """What one picture tells without marks on the box and on the bins.

    known: what an earlier picture told, when no mark has been there since then.
    """

    def __init__(self, marks, camera, known=None, trust=False):
        self.marks, self.camera, self.known = marks, camera, known
        self.trust, self.doubt = trust, ""
        self.pose = self.spot = self.yaw = None
        self.floors = []  # the middles of all bins that look empty
        self.bins, self.full, self.views = [], [], []  # of compare(): why one is full
        self.others = {}  # the pictures of the other phones, as the first one's
        self.sure = 1  # in how many pictures the box was found

    def read(self, image, tiers):
        """The first picture alone, with checkerboards in the bins."""
        most = SETUP["table_off_max_m"]
        known = self.known or calibrate(image, self.marks, hung(self.camera), most)
        self.pose, self.doubt = known.view.pose, known.doubt
        view = known.again(image) if self.known else known.view
        if self.known:  # only the table can tell that somebody touched the camera
            self.doubt = self.doubt or doubt(view, {}, {}, None, most)
        if self.doubt and not self.trust:
            raise ValueError(self.doubt)
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        self.floors = find_patterns(gray, self.pose)
        self.spot, self.yaw = find_box(view.white, self.pose, view.hidden, tiers)

    def compare(self, image, others, tiers):
        """All pictures together. Nothing is printed but the sheet, which all of them
        must show."""
        lenses = {name: matrix(PHONES[name]) for name in others}
        self.others = {n: shapes.same_lens(i, lenses[n]) for n, i in others.items()}
        for name, picture in {"": image, **self.others}.items():
            whose = f" by the {name} phone" if name else ""
            pose = aimed(PHONES[name]) if name else hung(self.camera)
            most = SETUP["table_off_phone_max_m" if name else "table_off_max_m"]
            beyond = shapes.beyond(lenses[name]) if name else False
            try:
                known = calibrate(picture, self.marks, pose, most, beyond)
            except ValueError as fault:
                raise ValueError(f"{fault}{whose}") from None
            self.doubt = self.doubt or (known.doubt and known.doubt + whose)
            self.views.append(known.view)
        self.pose = self.views[0].pose
        if self.doubt and not self.trust:
            raise ValueError(self.doubt)
        self.bins = shapes.find_bins(self.views)
        askew = shapes.find_bins(self.views, "search_askew_deg")
        limit = np.deg2rad(bins.stack.STACK["alignment_max_deg"])
        if any(abs(one.place[2]) > limit for one in (*self.bins, *askew)):
            raise ValueError("A bin is not aligned")
        box, self.sure = shapes.find_box(self.views, self.bins, tiers)
        self.spot, self.yaw = box[:2], box[2] % np.pi
        clear = [shapes.behind(view, box) for view in self.views]
        self.full = [shapes.why_full(clear, one) for one in self.bins]
        pairs = zip(self.bins, self.full, strict=True)
        self.floors = [one.place[:2] for one, why in pairs if not why]


# --- Tables: they compare what was seen with the truth. ---


@cache
def versions():
    """The commit as in scripts/eval30.py, and what Git calls the files of this study.

    The commit says nothing about files that are not committed yet. The other names, 7
    digits for this file, for bin_shapes.py and for the settings, fit the commit that
    adds them.
    """
    command = ["git", "hash-object", Path(__file__), Path(shapes.__file__), CONFIG]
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
        "error": bin_errors.label(error or ()),
    }


def unread(image, numbers):
    """Marks that the detector does not find, not even in its second look."""
    found = blocks.find_markers(image, WORDS)
    if missing := set(numbers) - found.keys():
        found |= blocks.find_small_markers(image, WORDS, missing)
    return sorted(set(numbers) - found.keys())


def compare(study, seed, condition, error=None, save=None, told=None):
    """One picture and no motion: how far off everything is that it tells.

    With study.trust the errors are there even when the reason says why to stop.
    save: gives the path for the picture, when there is one.
    told: how many boxes stand on each other as the robot hears it. None: as many as do.
    """
    told = told or study.level.boxes
    row = describe(study, condition, error) | {"told": told, "seed": seed}
    with study.running():
        layout, ids = bin_layout.draw(seed, condition), bins.BIN_IDS
        faults = bin_errors.prepare(seed, *(error or ()))
        model = bins.build(
            TAG, ids, study.tower, False, layout.occupied, faults.rebuild
        )
        faults.disturb(model)
        bin_layout.arrange(model, layout)
        data = bins.start(model, faults.rested)
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            image = bin_capture.read(renderer, data, "compare", 1).copy()
        image = faults.spoil(image) if faults.spoil else image
        photo, seen, reason = study.shown(image), None, ""
        try:
            seen = bins.sense(image, TAG, ids, told == 2)
        except ValueError as fault:
            reason = str(fault)
        pose, needed = study.pose_from(photo), (*pick.DESK_TAGS, pick.BOX, *ids)
        pictures = [photo if study.first is None else study.first]
        if not study.as_released:  # the robot stops at the first thing that is wrong
            needed = measured(study.marks.reference)
            reason = study.look.doubt or reason
            pictures += study.look.others.values()
        lost = sorted({n for picture in pictures for n in unread(picture, needed)})
        if save:  # the phones beside each other, also one that cannot read the sheet
            others = study.look.others.values() if study.look else ()
            poses = [view.pose for view in study.look.views[1:]] if study.look else ()
            shots = [(photo, pose), *zip_longest(others, poses)]
            shots = [findings(*shot, seen, told) for shot in shots]
            bins.save(save(), np.hstack(shots))
        off = apart(pose, blocks.camera_pose(data)) if pose is not None else ("", "")
        box = data.geom("box")
        yaw = np.arctan2(*box.xmat.reshape(3, 3)[[1, 0], 0])
        true = {n: data.body(body_name(n)).xpos[:2] for n in ids}
        floors = []  # that look empty: the bin, and how far beside its middle
        for number in seen.empty if seen else ():
            place = seen.bins[number]
            real = number if study.as_released else study.bin_at(place)
            floors.append((real, np.linalg.norm(true[real] - place)))
    empty, most = set(ids) - set(layout.occupied), bins.stack.STACK["center_max_m"]
    found = [n for n, away in floors if n in empty and away <= most]
    row |= {
        "unread": " ".join(map(str, lost)),
        "reason": reason,
        "camera_mm": off[0],
        "camera_deg": off[1],
        "box_mm": 1000 * np.linalg.norm(seen.spot - box.xpos[:2]) if seen else "",
        "box_deg": blocks.turn_between(seen.yaw, yaw) if seen else "",
        "box_in": study.look.sure if seen and not study.as_released else "",
        "bins_mm": " ".join(f"{1000 * away:.3f}" for _, away in sorted(floors)),
        "empty_bins": len(empty),
        "found": len(set(found)),
        "wrong": len(floors) - len(found),  # a full bin, or a place beside an empty one
    }
    for name, value in row.items():
        row[name] = round(float(value), 3) if isinstance(value, float) else value
    return row | versions()


def look_inside(study, seed, condition, save=None):
    """One picture of bins in which something lies. How many of them look empty?

    A bin that is not found at all is safe as well, so it is counted by itself. What was
    found beside a bin and does not look empty is safe too. The study goes on when a
    check would stop the robot, and the reason tells of it.
    """
    row = describe(study, condition, None)
    row |= {"thing": study.thing[0], "bright": study.thing[1], "seed": seed}
    study.trust = True
    with study.running():
        layout = bin_layout.draw(seed, condition)
        ids = bins.BIN_IDS
        model = bins.build(TAG, ids, study.tower, False, layout.occupied)
        bin_layout.arrange(model, layout)
        data = bins.start(model)
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            image = bin_capture.read(renderer, data, "things", 1).copy()
        places, reason = [], ""
        try:
            seen = bins.sense(image, TAG, ids, study.tower)
            places = [seen.bins[number] for number in seen.empty]
        except ValueError as fault:
            reason = str(fault)
        if not study.as_released:
            reason = study.look.doubt or reason
        if save:
            others = study.look.others.values() if study.look else ()
            bins.save(save(), np.hstack([study.shown(image), *others]))
        with_thing = {number for number in ids if number not in layout.occupied}
        chosen = [study.bin_near(place) for place in places]
        found = study.look.bins if study.by_shape and study.look else []
        known = [study.bin_near(one.place[:2]) for one in found]
    counts = {
        "bins": len(with_thing),
        "as_empty": len(with_thing & {*chosen}),
        "not_found": len(with_thing - {*known}) if study.by_shape else "",
        # A place without a bin, or a bin with a box that looks empty
        "wrong": sum(n is None or n in layout.occupied for n in chosen),
    }
    return row | counts | {"reason": reason} | versions()


def findings(image, pose, seen, tiers):
    """The picture with a line around the box and a cross in every empty bin found.

    pose: None for a camera that could not read the sheet. Then nothing was found.
    """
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
    return image


def report(rows):
    """Median and largest error for all that the names of a study tell.

    Of the pictures with which the robot goes on. It uses none of the others.
    """
    keys = "marks", "camera", "phones", "table", "level", "fault"
    print(
        f"\n{'marks':11}{'camera':8}{'phones':>6} {'table':6}{'level':>5}{'box mm':>15}"
        f"{'bins mm':>15}{'empty bins':>12}{'wrong':>7}{'unread':>8}{'stops':>7}"
    )
    for names in dict.fromkeys(tuple(row[key] for key in keys) for row in rows):
        own = [row for row in rows if tuple(row[key] for key in keys) == names]
        used = [row for row in own if not row["reason"]]
        box = [row["box_mm"] for row in used if row["box_mm"] != ""]
        floors = [float(error) for row in used for error in row["bins_mm"].split()]
        count = {
            name: sum(row[name] for row in used)
            for name in ("empty_bins", "found", "wrong")
        }
        marks, camera, phones, table, level, fault = names
        print(
            f"{marks:11}{camera:8}{phones:>6} {table:6}{level:>5}"
            f"{middle_and_worst(box):>15}{middle_and_worst(floors):>15}"
            f"{count['found']:>8}/{count['empty_bins']:<3}{count['wrong']:>7}"
            f"{sum(bool(row['unread']) for row in own):>8}"
            f"{sum(map(stops, own)):>7}  {fault}"
        )


def stops(row):
    """Whether the robot does not go on with this picture. A bin that is empty and that
    it does not see so is no reason to stop, but no other one is left to go to."""
    return bool(row["reason"] or (row["empty_bins"] and not row["bins_mm"]))


def middle_and_worst(values):
    return f"{np.median(values):.2f} / {max(values):.2f}" if values else "-"


def episode(study, seed, condition, error=None):
    """A whole episode through scripts/eval30.py, so the released judge decides."""
    with TemporaryDirectory() as folder, chdir(folder), study.running():
        row = eval30.evaluate(seed, condition, error)
    own = describe(study, condition, error) | {"trusted": int(study.trust)}
    return {**own, **row, **versions()}  # not what somebody has committed since then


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
        choices=("hidden", "pictures", "things", "episodes"),
        help="hidden: floor cells that something hides, for many places of the camera. "
        "pictures: errors in one picture. things: what is overlooked in a bin. "
        "episodes: whole episodes and their judge",
    )
    parser.add_argument("--marks", nargs="+", choices=SETS)
    parser.add_argument("--camera", nargs="+", choices=CAMERAS)
    parser.add_argument(
        "--phones",
        nargs="+",
        type=int,
        choices=range(1, len(PHONES) + 2),
        help="cameras that take a picture at the same moment. For sheet_only and bare",
    )
    parser.add_argument(
        "--table",
        nargs="+",
        choices=TABLES,
        help="colour of the table top. wood: as in the scene",
    )
    parser.add_argument(
        "--level",
        nargs="+",
        type=int,
        choices=LEVELS,
        help="what lies on the table, from 1, one box and one bin, to 5",
    )
    parser.add_argument("--seeds", type=int, nargs=2, metavar=("FIRST", "LAST"))
    parser.add_argument("--condition", choices=CONDITIONS)
    for name, sizes, action in (
        ("error", bin_errors.ERRORS, "store"),
        ("fault", FAULTS, "append"),  # several of them, one after the other
    ):
        words = "; ".join(f"{name}: {size}" for name, size in sizes.items())
        parser.add_argument(
            f"--{name}", nargs=2, metavar=("NAME", "SIZE"), action=action, help=words
        )
    parser.add_argument(
        "--told",
        type=int,
        choices=(1, 2),
        help="pictures: how many boxes stand on each other as the robot hears it",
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
    if args.what == "hidden":  # it looks at no picture, so these would change nothing
        kept = "what", "seeds", "out"
        for name, value in vars(args).items():
            if name not in kept and value not in (None, False):
                parser.error(f"--{name} is not for hidden")
    usual = {"marks": ["now"], "camera": ["now"], "phones": [1], "table": ["wood"]}
    usual |= {"level": [5], "condition": "camera", "seeds": (1000, 1029)}
    if args.what == "things":
        usual |= {"marks": ["sheet_only"], "camera": ["s8_here"]}
    for name, value in usual.items():
        if getattr(args, name) is None:
            setattr(args, name, value)
        if name not in ("condition", "seeds"):  # nothing is counted twice
            setattr(args, name, [*dict.fromkeys(getattr(args, name))])
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    if args.what not in ("pictures", "things") and args.save:
        parser.error("--save is for pictures and things")
    if args.told and args.what != "pictures":
        parser.error("--told is for pictures")
    if args.what == "things" and (args.fault or args.error):
        parser.error("things has no --fault and no --error")
    if args.trust and args.what != "episodes":
        parser.error("--trust is for episodes. Pictures always go on")
    own = [name for name in args.marks if SETS[name] and not SETS[name].others]
    if args.trust and len(own) < len(args.marks):
        parser.error("--trust is for the marks that this file reads, not now or joined")
    if "once" in args.marks and args.condition not in ("layout", "camera"):
        parser.error("once has its first picture in the usual light")
    if args.what == "episodes" and args.condition in ROOMS:
        parser.error("The released program knows no light from another side")
    try:
        error = (args.error[0], float(args.error[1])) if args.error else None
        faults = [*dict.fromkeys((n, float(size)) for n, size in args.fault or [])]
        if error:
            bin_errors.check(*error)
            if error[0] == "noise" and not args.sharp:
                raise ValueError("The blur of the pictures would take the noise away")
            if error[0] in ("noise", "lens") and max(args.phones) > 1:
                raise ValueError(f"Only the first camera would get the {error[0]}")
            if args.what == "pictures" and error[0] not in SHOWN:
                raise ValueError(f"No picture shows the error {error[0]}")
            # "together" has it as well
            if "base" in bin_errors.sizes(error) and own and not args.trust:
                raise ValueError(
                    "It moves the marks, not the arm. So the edges of the table would"
                    " tell the robot of it, which they cannot when the arm has moved"
                )
        for fault in faults:
            check_fault(*fault)
        how = {"trust": args.trust or args.what != "episodes", "photo": not args.sharp}
        names = args.marks, args.camera, args.phones, args.table, args.level
        studies = [] if args.what == "hidden" else choose(names, faults or [None], how)
        for folder in filter(None, (args.save, args.out)):
            folder.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as wrong:
        parser.error(str(wrong))
    versions()  # of the files that run, before anybody changes one of them
    seeds = range(first, last + 1)
    setting, sharp = [args.condition, *(args.error or [])], ["sharp"] * args.sharp
    if args.told:
        setting += ["told", str(args.told)]
    ways = [*sharp, *["trusted"] * args.trust, str(first), str(last)]

    def picture(study, *words):
        words = [*study.words(), *setting, *study.fault_words(), *words]
        return args.save and partial(new_picture, args.save, words)

    if args.what == "hidden":
        words = [args.what, str(first), str(last)]
        table(args.out, words, hidden_cells(seeds), tell_hidden)
    elif args.what == "pictures":

        def photograph(study, seed):
            save = picture(study, *sharp, str(seed))
            return compare(study, seed, args.condition, error, save, args.told)

        rows = (photograph(study, seed) for study in studies for seed in seeds)
        words = [args.what, *setting, *["faults"] * bool(faults), *ways]
        report(table(args.out, words, rows, tell))
    elif args.what == "things":

        def look_for(study, seed, kind, bright):
            study.thing = kind, bright
            save = picture(study, kind, f"{bright:g}", *sharp, str(seed))
            return look_inside(study, seed, args.condition, save)

        rows = (
            look_for(study, seed, *thing)
            for study in studies
            for thing in product(SETUP["thing"], SETUP["thing_bright"])
            for seed in seeds
        )
        words = [args.what, *setting, *ways]
        report_things(table(args.out, words, rows, tell_things))
    else:
        for study in studies:
            words = [*study.words(), *setting, *study.fault_words(), *ways]
            print(f"\n{' '.join(words)}")
            rows = (episode(study, seed, args.condition, error) for seed in seeds)
            with new_table(args.out, words) as stream:
                eval30.report(eval30.fill(stream, rows))
                print(f"Wrote {stream.name}")


def choose(names, faults, how):
    """All sets in which the reference fits into the picture, with every fault."""
    studies = []
    for marks, camera, phones, table, level in product(*names):
        try:
            own = {"phones": phones, "table": table, "level": level, **how}
            studies += [Study(marks, camera, fault, **own) for fault in faults]
        except ValueError as wrong:
            print(f"Left out {marks} {camera} {phones}: {wrong}")
    if not studies:
        raise ValueError("Nothing is left to do")
    return studies


@contextmanager
def new_table(folder, words):
    """A table that was not there before. It goes again if a run breaks off before the
    first row, because an empty file would look like a result."""
    stream = eval30.create(folder / f"{'_'.join(words)}.csv", numbered=True)
    try:
        with stream:
            yield stream
    finally:
        new = Path(stream.name)
        if not new.stat().st_size:
            new.unlink()


def new_picture(folder, words):
    """A file that was not there before, so no picture of another run is lost."""
    with eval30.create(folder / f"{'_'.join(words)}.png", numbered=True) as stream:
        return Path(stream.name)


def table(folder, words, rows, tell):
    """Write a line after every row, because a long study may be interrupted."""
    done = []
    with new_table(folder, words) as stream:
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


def tell_things(row):
    words = [row[k] for k in ("marks", "phones", "table", "thing", "bright", "seed")]
    print(*words, f"{row['as_empty']} of {row['bins']} look empty", row["reason"])


def report_things(rows):
    """For everything that lay in a bin: how often the bin looked empty.

    The robot goes to no bin with a picture that stops it, so these are left out.
    """
    keys = "marks", "camera", "phones", "table", "level", "thing", "bright"
    print("\nHow many bins with a thing in them look empty")
    for names in dict.fromkeys(tuple(row[key] for key in keys) for row in rows):
        own = [row for row in rows if tuple(row[key] for key in keys) == names]
        used = [row for row in own if not row["reason"]]
        empty, count = (sum(row[key] for row in used) for key in ("as_empty", "bins"))
        words = [f"{empty} of {count}", f"wrong {sum(row['wrong'] for row in used)}"]
        words.append(f"stops {len(own) - len(used)}")
        if own[0]["not_found"] != "":
            words.append(f"not found {sum(row['not_found'] for row in used)}")
        print(*names, ":", ", ".join(words))


def tell_hidden(row):
    print(
        f"{1000 * row['ahead_m']:4.0f} mm ahead, {1000 * row['above_m']:5.0f} mm above,"
        f" wrist {row['wrist_deg']:3}: {row['hidden']:3} of {row['layouts']}"
        f" (arm {row['by_arm']}, wall {row['by_wall']})"
    )


def tell(row):
    print(
        f"{row['marks']:11}{row['camera']:8}{row['table']:6}level {row['level']}"
        f"  seed {row['seed']}"
        f"  box {row['box_mm']} mm"
        f"  bins {row['bins_mm']} mm  {row['reason']}",
        flush=True,
    )


if __name__ == "__main__":
    main()
