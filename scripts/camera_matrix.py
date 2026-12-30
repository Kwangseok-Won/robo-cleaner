"""Compare where one to three phones should stand, for every task and light level.

18 observation points of the experiments x 26 arrangements of the phones x 8 light
levels give 3,744 rows. Every picture is drawn once per scene, place, angle and light,
and all rows that need it share it. The rows judge what the phones see. No arm moves for
them: the scenes after a roll and at the end of an in-air turn come from one run of that
experiment each, the others are start layouts.

All lenses aim at the same point of the tabletop, [bin_views] in the config file:

  T  above it, straight down        D  beyond the far edge, 49.5 degrees down
  R  right edge, 60.4 degrees down  F  the stand of D, lowered until it looks down at 45

An arrangement names the place of each phone in turn. TD: phone 0 above, phone 1 at D.
F and D are the same stand, so no arrangement has both.

The main view of a row is the first of T, F, D and R in use. The diagnosis is the first
of these problems, and the JSON file keeps the others as well:

  number  the main view does not show every marker that the task needs
  pose    its markers 1 to 4 give no camera pose within max_reprojection_px
  floor   an empty bin does not show all 36 cells. A ray from the lens has to reach the
          middle of the cell, and 3 x 3 pixels there have to be dark or bright enough.
  height  another view has no such pose or no target marker, or its corners and those of
          the main view do not meet in space or do not give the known height
          (max_reprojection_px and height_tolerance_m, as in scripts/bin_views.py)
  ok      none of them

At the end of an in-air turn only marker 5 counts: seen in any view, or hidden in all.
For T, TD and TDR the bin selection of scripts/bin_views.py runs on the same pictures.

Usage (from the repository root). Two processes need 10 to 20 minutes:
    uv run --locked python scripts/camera_matrix.py results/matrix.json --jobs 2
    uv run --locked python scripts/camera_matrix.py results/first.json --fovy 53 43 50
scripts/camera_workbook.py puts the result into static/camera_matrix.xlsx. This script
draws pictures, so it needs a graphics context (see scripts/find_blocks.py).

The second command repeats the first edition of the workbook, of 26 December 2026. All
cells agree but 18 bin selections from 150 % of the light on: scripts/pick_place.py has
looked twice for small markers since then (D-02 in docs/fixes.md).
"""

import argparse
import contextlib
import copy
import io
import json
import multiprocessing
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from itertools import permutations, product
from pathlib import Path

import air_turn
import bin_views as views
import cv2
import mujoco as mj
import multi_bin as bins
import new_file
import numpy as np
import pick_place as pick
import roll_stack
import stack_boxes as stack
import top_box
import tower_bridge
import tower_height
import wrist_place
from find_blocks import TAGS, find_markers

TAG = "apriltag"
LEVELS = (0.05, 0.25, 0.5, 0.75, 1, 1.5, 2, 4)  # share of the lamp and the headlight
PLACES = "TFDR"  # the first one in use is the main view
ARRANGEMENTS = [
    "".join(places)
    for count in (1, 2, 3)
    for places in permutations(PLACES, count)
    if not {"F", "D"} <= set(places)
]
SELECTED = ("T", "TD", "TDR")  # what scripts/bin_views.py uses, one more view each
AIM = np.array(views.SETUP["aim_m"])
MAX_PX = pick.TASK["max_reprojection_px"]
BASE_MM = 500, 100  # U and V of the base on the table, docs/setup.md
DESK_POINTS = np.array(  # the corners of markers 1 to 4
    [
        [*(xy + corner * pick.TASK["marker_m"]), views.PAPER_TOP]
        for xy, corner in product(pick.TASK["desk_xy_m"], pick.SQUARE)
    ]
)


def standby(model):
    """The layout before the first picture, with the arm folded over its base."""
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    return model, data


def after_roll(angle):
    """The moment at which scripts/roll_stack.py reads the face that is now on top."""
    last = []

    def keep(model, data, stage):
        if stage == "scan":  # once per quarter turn. Its last step is the moment.
            last[:] = model, copy.copy(data)

    roll_stack.run(angle, TAG, on_step=keep)
    return last


@dataclass(frozen=True)
class Task:
    """One observation point: what is on the desk, and what a picture has to show."""

    name: str
    scene: Callable  # returns the model and its state
    needed: tuple  # numbers of the markers
    target: int = pick.BOX  # the marker whose height counts
    tiers: int | None = 1  # boxes from the desk up to the target. None: in the air
    empty: tuple = ()  # bins that show the pattern of their floor


def with_bins(name, count, tower, empty):
    """Several bins with rim markers. Bin 6 holds a box."""
    ids = bins.BIN_IDS[:count]

    def scene():
        return standby(bins.build(TAG, ids, tower, False, (6,)))

    needed = (*pick.DESK_TAGS, pick.BOX, *ids)
    return Task(name, scene, needed, tiers=1 + tower, empty=empty)


def at_start(name, make, *args, needed=(5, 6), **kwargs):
    """The start layout of an experiment. Marker 6 is the goal of the box."""

    def scene():
        return standby(make(*args))

    return Task(name, scene, (*pick.DESK_TAGS, *needed), **kwargs)


TASKS = (
    with_bins("bins_3_tower", 3, True, (7, 8)),
    with_bins("bins_3_desk", 3, False, (7, 8)),
    with_bins("bins_2_desk", 2, False, (7,)),
    at_start("bin_1", pick.make_model, TAG),
    at_start("wrist_home", wrist_place.make_model, "home", -90, TAG),
    at_start("stack", stack.make_model, TAG),
    at_start("wrist_stack", wrist_place.make_model, "stack", -90, TAG),
    at_start("roll_start", roll_stack.make_model, TAG),
    Task("roll_90", partial(after_roll, 90), (*pick.DESK_TAGS, 6, 7), target=7),
    Task("roll_180", partial(after_roll, 180), (*pick.DESK_TAGS, 6, 8), target=8),
    at_start("top_desk", top_box.make_model, "desk", TAG, tiers=2),
    at_start("top_bin", top_box.make_model, "bin", TAG, tiers=2),
    at_start("fourth_parallel", tower_height.make_model, False, 4, TAG),
    at_start("fourth_crossed", tower_height.make_model, True, 4, TAG),
    at_start("bridge_0", tower_bridge.make_model, 0, 0, 0, needed=(5, 6, 7)),
    at_start("bridge_90", tower_bridge.make_model, 90, 90, 90, needed=(5, 6, 7)),
    Task("air_90", partial(air_turn.run, 90, TAG), (pick.BOX,), tiers=None),
    Task("air_180", partial(air_turn.run, 180, TAG), (pick.BOX,), tiers=None),
)


def lenses():
    """Where each place holds the lens, relative to the base on the tabletop."""
    above, beyond, right = (
        np.array(views.SETUP[name]["position_m"]) for name in views.VIEWS
    )
    lowered = beyond.copy()
    lowered[2] = AIM[2] + np.linalg.norm(beyond[:2] - AIM[:2])
    return {"T": above, "F": lowered, "D": beyond, "R": right}


def intrinsic(fovy):
    """A pinhole camera, with pixel centers at integer coordinates."""
    x, y = (views.WIDTH - 1) / 2, (views.HEIGHT - 1) / 2
    focal = views.HEIGHT / (2 * np.tan(np.deg2rad(fovy) / 2))
    return np.array([[focal, 0, x], [0, focal, y], [0, 0, 1]])


def off_by(projection, points, pixels):
    """The largest distance in pixels between projected points and what was found."""
    seen = points @ projection[:, :3].T + projection[:, 3]
    if not (seen[:, 2] > 0).all():
        return np.inf  # what is behind the lens is in no picture
    return np.linalg.norm(seen[:, :2] / seen[:, 2:] - pixels, axis=1).max()


@dataclass(frozen=True, eq=False)
class Look:
    """What one picture shows."""

    found: dict  # number of a marker: its corners in pixels
    projection: np.ndarray | None  # from markers 1 to 4. None: one of them is missing
    error_px: float | None  # of the worst of their 16 corners
    floors: dict  # number of a bin: cells that fit, hidden cells, wrong brightness

    @property
    def placed(self):
        return self.projection is not None and self.error_px <= MAX_PX


def camera_from(found, matrix):
    """Pose and error from the four measured desk markers, never from the scene."""
    if not set(pick.DESK_TAGS) <= found.keys():
        return None, None
    pixels = np.concatenate([found[number] for number in pick.DESK_TAGS])
    ok, turn, shift = cv2.solvePnP(DESK_POINTS, pixels, matrix, None)
    if not ok:
        return None, None
    projection = matrix @ np.column_stack((cv2.Rodrigues(turn)[0], shift))
    error = float(off_by(projection, DESK_POINTS, pixels))
    return (projection, error) if np.isfinite(error) else (None, None)


def visible_cells(model, data, lens, number):
    """Middles of the cells on the floor of a bin, and which of them the lens sees."""
    cells, _ = bins.grid()
    height = np.full(len(cells), pick.DESK + bins.FLOOR + pick.PAPER)
    middle = data.body(bins.body_name(number)).xpos[:2]
    points = np.column_stack((middle + cells, height))
    hit, seen = np.zeros(1, np.int32), []
    for index, point in enumerate(points):
        mj.mj_ray(model, data, lens, point - lens, None, 1, -1, hit)
        seen.append(hit[0] == model.geom(f"grid_{number}_{index}").id)
    return points, np.array(seen)


def count_cells(gray, uv, seen):
    """How many cells fit, are hidden, and are visible with the wrong brightness.

    A cell over the edge of the picture is hidden as well, because nobody sees it.
    """
    _, bright = bins.grid()
    r = bins.TASK["sample_radius_px"]
    height, width = gray.shape
    fits, seen = np.zeros(len(uv), bool), seen.copy()
    for index, (x, y) in enumerate(np.rint(uv).astype(int)):
        if not (r <= x < width - r and r <= y < height - r):
            seen[index] = False
            continue
        patch = gray[y - r : y + r + 1, x - r : x + r + 1]
        fits[index] = (
            patch.min() >= bins.TASK["bright_min"]
            if bright[index]
            else patch.max() <= bins.TASK["dark_max"]
        )
    return [int(n.sum()) for n in (seen & fits, ~seen, seen & ~fits)]


def compare_height(task, main, other):
    """Height of the target in mm by two views, and what speaks against it."""
    problems = []
    if not other.placed:
        problems.append("pose")
    if task.target not in other.found:
        problems.append("target")
    if problems or not main.placed or task.target not in main.found:
        return None, problems
    (a, p), (b, q) = (
        (look.projection, look.found[task.target]) for look in (main, other)
    )
    xyzw = cv2.triangulatePoints(a, b, p.T, q.T).T
    if not np.isfinite(xyzw).all() or (np.abs(xyzw[:, 3]) < 1e-10).any():
        return None, ["rays"]  # they do not meet, as in scripts/bin_views.py
    points = xyzw[:, :3] / xyzw[:, 3:]
    error = max(off_by(a, points, p), off_by(b, points, q))
    if np.isinf(error):
        return None, ["behind"]  # a lens, where it sees nothing
    if error > MAX_PX:
        problems.append("corners")
    heights = points[:, 2] - views.PAPER_TOP
    known = task.tiers * pick.TASK["box_size_m"][2]
    if np.abs(heights - known).max() > views.SETUP["height_tolerance_m"]:
        problems.append("height")
    return round(float(1000 * heights.mean()), 3), problems


def judge(task, places, looks):
    """Diagnose one arrangement in one light. Looks has one picture for each phone."""
    first, *others = sorted(range(len(places)), key=lambda i: PLACES.index(places[i]))
    main = looks[first]
    view = {
        "main": f"{places[first]}{first}",
        "error_px": rounded(main.error_px),
        "placed": main.placed,  # before the error was rounded
    }
    if task.tiers is None:
        seen = any(task.target in look.found for look in looks)
        return {"diagnosis": "seen" if seen else "hidden", **view}
    missing = [number for number in task.needed if number not in main.found]
    heights, trouble = {}, {}
    for i in others:
        name = f"{places[i]}{i}"
        heights[name], trouble[name] = compare_height(task, main, looks[i])
    if missing:
        diagnosis = "number"
    elif not main.placed:
        diagnosis = "pose"
    elif any(hidden or wrong for _, hidden, wrong in main.floors.values()):
        diagnosis = "floor"
    elif any(trouble.values()):
        diagnosis = "height"
    else:
        diagnosis = "ok"
    return {
        "diagnosis": diagnosis,
        **view,
        "missing": missing,
        "floors": main.floors,
        "heights_mm": heights,
        "trouble": trouble,
    }


def rounded(pixels):
    """Five decimals. scripts/camera_workbook.py shows three of them."""
    return None if pixels is None else round(pixels, 5)


def select(task, images):
    """The bin that scripts/bin_views.py proposes, or the words with which it stops."""
    frames = dict(zip(views.VIEWS, images, strict=False))
    tower = task.tiers == 2
    try:
        seen, _ = views.inspect_views(frames, TAG, tower)
        return bins.plan(seen, None, tower, views.default_workspace())[0]
    except (ValueError, cv2.error) as reason:
        return str(reason)


def study(job):
    """Draw all pictures of one task and judge every row. Runs in its own process."""
    number, fovy = job
    own = {name: dict(views.SETUP[name]) for name in views.VIEWS}
    try:  # what scripts/bin_views.py works with, until the end of this
        for name, angle in zip(views.VIEWS, fovy, strict=True):
            views.SETUP[name]["fovy_deg"] = angle
        return look_at(TASKS[number], fovy)
    finally:
        views.SETUP.update(own)


def look_at(task, fovy):
    selecting = set(task.empty) == {7, 8}  # scripts/bin_views.py expects three bins
    with contextlib.redirect_stdout(io.StringIO()):  # the experiments report a lot
        model, data = task.scene()
    lamp, head = model.light(0), model.vis.headlight
    channels = (lamp.diffuse, lamp.specular, head.diffuse, head.ambient)
    full = [channel.copy() for channel in channels]
    camera = model.camera("top")
    looks, images, facts = {}, {}, []
    with mj.Renderer(model, views.HEIGHT, views.WIDTH) as renderer:
        for place, lens in lenses().items():
            axes = views.axes_of(lens, above=place == "T")
            mj.mju_mat2Quat(camera.quat, axes.ravel())
            camera.pos[:] = lens + np.array([0, 0, pick.DESK])
            eye = camera.pos.copy()
            floors = {n: visible_cells(model, data, eye, n) for n in task.empty}
            for angle, level in product(sorted(set(fovy)), LEVELS):
                camera.fovy[0] = angle
                for channel, value in zip(channels, full, strict=True):
                    channel[:] = value * level
                mj.mj_forward(model, data)
                renderer.update_scene(data, camera="top")
                image = renderer.render()
                gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
                matrix = intrinsic(angle)
                counts = {}
                for n, (points, seen) in floors.items():
                    # The axes of a picture point right, down and ahead.
                    ahead = (points - eye) @ axes * (1, -1, -1) @ matrix.T
                    seen = seen & (ahead[:, 2] > 0)  # not what is behind the lens
                    counts[n] = count_cells(gray, ahead[:, :2] / ahead[:, 2:], seen)
                found = find_markers(image, TAGS[TAG], unique=True)
                look = Look(found, *camera_from(found, matrix), counts)
                looks[place, angle, level] = look
                if selecting:
                    images[place, angle, level] = image
                facts.append(
                    {
                        "task": task.name,
                        "place": place,
                        "fovy_deg": angle,
                        "light": level,
                        "numbers": sorted(found),
                        "error_px": rounded(look.error_px),
                        "floors": counts,
                    }
                )
    rows = []
    for places, level in product(ARRANGEMENTS, LEVELS):
        keys = [(place, fovy[i], level) for i, place in enumerate(places)]
        row = {"task": task.name, "places": places, "light": level}
        row |= judge(task, places, [looks[key] for key in keys])
        if selecting and places in SELECTED:
            row["selected"] = select(task, [images[key] for key in keys])
        rows.append(row)
    return rows, facts


def on_the_table():
    """Where the lenses are, as the workbook tells it: U, V and H in mm, and how many
    degrees they look down."""
    places = {}
    for code, lens in lenses().items():
        x, y, z = 1000 * lens
        away = lens - np.array(views.SETUP["aim_m"])
        down = np.rad2deg(np.arctan2(away[2], np.hypot(*away[:2])))
        lens = BASE_MM[0] - y, BASE_MM[1] + x, z, down
        places[code] = [round(float(value), 1) for value in lens]
    return places


def conditions(fovy):
    """What was the same for all pictures. The sentences of the workbook tell it, and
    the settings may be other ones by then."""
    scene = pick.make_model(TAG)  # the table is the same in all of them
    depth, width, _ = 2 * scene.geom("desk").size
    table = width, depth, pick.DESK - scene.geom("floor").pos[2]
    x, y, z = 1000 * AIM
    aim = BASE_MM[0] - y, BASE_MM[1] + x, z
    return {
        "tag": TAG,
        "fovy_deg": fovy,
        "table_mm": [round(1000 * float(side), 1) for side in table],
        "aim_mm": [round(float(value), 1) for value in aim],
        "places": on_the_table(),
        "picture_px": [views.WIDTH, views.HEIGHT],
        "selection_px": [pick.WIDTH, pick.HEIGHT],
        "limits": {
            "error_px": MAX_PX,
            "height_mm": 1000 * views.SETUP["height_tolerance_m"],
            "cells": bins.TASK["grid_cells"] ** 2,
            "patch": 2 * bins.TASK["sample_radius_px"] + 1,
            "dark": bins.TASK["dark_max"],
            "bright": bins.TASK["bright_min"],
        },
    }


def save(path, fovy, rows, pictures):
    """One item per line, so that two results can be compared line by line."""
    tasks = []
    for task in TASKS:
        height = task.tiers and 1000 * task.tiers * pick.TASK["box_size_m"][2]
        height = height and round(height, 3)
        about = {"needed": task.needed, "target": task.target, "height_mm": height}
        tasks.append({"name": task.name, **about, "empty": task.empty})
    parts = [
        f'"{name}": {json.dumps(value)}' for name, value in conditions(fovy).items()
    ]
    for name, items in (("tasks", tasks), ("rows", rows), ("pictures", pictures)):
        lines = ",\n".join(json.dumps(item, allow_nan=False) for item in items)
        parts.append(f'"{name}": [\n{lines}\n]')
    new_file.save(path, ("{\n" + ",\n".join(parts) + "\n}\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="new JSON file for rows and pictures")
    parser.add_argument(
        "--fovy",
        type=float,
        nargs=3,
        default=[views.SETUP[name]["fovy_deg"] for name in views.VIEWS],
        metavar="DEG",
        help="vertical angles of view of the three phones (default: the config file)",
    )
    parser.add_argument("--jobs", type=int, default=1, help="tasks at the same time")
    args = parser.parse_args()
    if not all(0 < angle < 180 for angle in args.fovy):
        parser.error("--fovy needs angles between 0 and 180 degrees")
    if args.jobs < 1:
        parser.error("--jobs has to be 1 or more")
    # Here, or it would be noticed after many minutes.
    if args.out.suffix.lower() != ".json" or new_file.is_taken(args.out):
        parser.error("The result needs a new file that ends in .json")
    jobs = [(number, tuple(args.fovy)) for number in range(len(TASKS))]
    rows, pictures = [], []
    # A new interpreter for each process: a graphics context does not survive a fork.
    with multiprocessing.get_context("spawn").Pool(args.jobs) as pool:
        for task, (more, facts) in zip(TASKS, pool.imap(study, jobs), strict=True):
            rows += more
            pictures += facts
            count = Counter(row["diagnosis"] for row in more)
            print(f"{task.name:16}", dict(count.most_common()), flush=True)
    save(args.out, args.fovy, rows, pictures)
    count = Counter(row["diagnosis"] for row in rows)
    print(f"{len(rows)} rows from {len(pictures)} pictures:", dict(count.most_common()))


if __name__ == "__main__":
    main()
