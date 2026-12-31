"""Draw where the boxes, the bins and the camera stand from the seed of an episode.

A test fixture for C-01 and C-02 in docs/tests.md. The controller gets a photograph
only, so nothing here may reach sense() or plan(). The ranges are in [evaluation] of
config/robo_cleaner.toml.
"""

import random
from dataclasses import dataclass, replace
from itertools import combinations, product
from typing import NamedTuple

import mujoco as mj
import multi_bin as bins
import numpy as np
from bin_motion import body_name
from bin_views import PRESETS, illuminate

SETUP = bins.pick.CONFIG["evaluation"]
# C-01 changes the layout alone. C-02 adds a camera that was knocked, or another light.
CONDITIONS = ("layout", "camera", *PRESETS[1:])
BOX = bins.stack.SIZE[:2] / 2
TAB = bins.TASK["tab_m"] / 2


class Level(NamedTuple):
    """How much stands on the desk."""

    bins: tuple[int, ...]
    boxes: int  # that stand on each other, without those in the bins
    full: bool  # whether a bin may hold a box already


LEVELS = {  # each has one thing more on the desk than the one before
    1: Level((6,), 1, full=False),
    2: Level((6,), 1, full=True),
    3: Level((6, 7), 1, full=True),
    4: Level((6, 7, 8), 1, full=True),
    5: Level((6, 7, 8), 2, full=True),
}


@dataclass(frozen=True)
class Layout:
    """Positions in metres and headings in radians, in world coordinates."""

    condition: str
    tower: tuple  # x, y, change of the heading of both boxes
    bins: dict  # number to x, y, heading
    stored: dict  # the same for the box in every bin that is full
    camera: tuple  # shift in x, y, z and turn about x, y, z

    @property
    def occupied(self):
        return tuple(self.stored)


def _corners(x, y, heading, half):
    c, s = np.cos(heading), np.sin(heading)
    signs = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]])
    return signs * half @ np.array([[c, s], [-s, c]]) + (x, y)


def _gap(first, second):
    """Free space between two rectangles. Negative when they overlap."""
    normals = [side[1] - side[0] for side in (first[:2], first[1:3])]
    normals += [side[1] - side[0] for side in (second[:2], second[1:3])]
    gaps = []
    for normal in normals:
        a, b = (shape @ normal / np.linalg.norm(normal) for shape in (first, second))
        gaps.append(max(a.min() - b.max(), b.min() - a.max()))
    return max(gaps)


def _bin_parts(x, y, heading):
    """The walls and the tab that carries the marker."""
    ahead = np.array([np.cos(heading), np.sin(heading)])
    tab = np.array([x, y]) - bins.OFFSET * ahead
    return [
        _corners(x, y, heading, [bins.HALF, bins.HALF]),
        _corners(*tab, heading, [TAB, TAB]),
    ]


def draw(seed, condition="layout"):
    """The same seed gives the same layout under every condition."""
    if condition not in CONDITIONS:
        raise ValueError(f"Unknown condition: {condition}")
    rng = random.Random(seed)

    def around(x, y, heading, shift, turn_deg):
        turn = np.deg2rad(rng.uniform(-turn_deg, turn_deg))
        return (
            x + rng.uniform(-shift, shift),
            y + rng.uniform(-shift, shift),
            heading + float(turn),
        )

    while True:  # until nothing overlaps
        tower = around(
            *SETUP["tower_m"], 0.0, SETUP["tower_shift_m"], SETUP["tower_turn_deg"]
        )
        places = {
            number: around(*site, 0.0, SETUP["bin_shift_m"], SETUP["bin_turn_deg"])
            for number, site in zip(bins.BIN_IDS, bins.TASK["sites_m"], strict=True)
        }
        groups = [[_corners(*tower[:2], np.pi / 2 + tower[2], BOX)]]
        groups += [_bin_parts(*place) for place in places.values()]
        gaps = [
            _gap(*pair) for a, b in combinations(groups, 2) for pair in product(a, b)
        ]
        if min(gaps) >= SETUP["gap_min_m"]:
            break
    stored = {
        number: around(*places[number], SETUP["stored_shift_m"], 0.0)
        for number in bins.BIN_IDS
        if rng.random() < SETUP["bin_full"]
    }
    shift, tilt = SETUP["camera_shift_m"], np.deg2rad(SETUP["camera_turn_deg"])
    knock = [rng.uniform(-limit, limit) for limit in (shift,) * 3 + (tilt,) * 3]
    camera = tuple(knock) if condition == "camera" else (0.0,) * 6
    return Layout(condition, tower, places, stored, camera)


def of_level(layout, level):
    """The same layout with the bins of this level only, see LEVELS."""
    numbers, _, full = LEVELS[level]
    places = {number: layout.bins[number] for number in numbers}
    stored = {n: place for n, place in layout.stored.items() if full and n in places}
    return replace(layout, bins=places, stored=stored)


def turn_like_a_tower(model):
    """A box that lies on the desk alone gets the direction of the boxes of a tower.

    arrange() then moves and turns it as in the drawing of the layout.
    """
    place = model.joint("box_free").qposadr[0]
    for pose in (model.qpos0, *model.key_qpos):
        pose[place + 3 : place + 7] = np.sqrt([0.5, 0, 0, 0.5])


def _turned(quat, heading):
    """Turn a pose about the vertical axis of the world."""
    turn, result = np.empty(4), np.empty(4)
    mj.mju_axisAngle2Quat(turn, np.array([0.0, 0.0, 1.0]), heading)
    mj.mju_mulQuat(result, turn, quat)
    return result


def arrange(model, layout):
    """Move the fixture of a compiled model before the first photograph."""
    for number, (x, y, heading) in layout.bins.items():
        body = model.body(body_name(number))
        body.pos[:2] = x, y
        body.quat[:] = _turned(body.quat, heading)
    free = {"box_free": layout.tower, "support_free": layout.tower}
    free |= {f"stored_{i}_free": place for i, place in layout.stored.items()}
    if mj.mj_name2id(model, mj.mjtObj.mjOBJ_JOINT, "support_free") < 0:
        del free["support_free"]  # a scene with one box has no lower one
    for name, (x, y, heading) in free.items():
        start = model.joint(name).qposadr[0]
        for pose in (model.qpos0, *model.key_qpos):
            pose[start : start + 2] = x, y
            pose[start + 3 : start + 7] = _turned(pose[start + 3 : start + 7], heading)
    camera = model.camera("top")
    camera.pos[:] += layout.camera[:3]
    turn, result = np.empty(4), np.empty(4)
    mj.mju_euler2Quat(turn, np.array(layout.camera[3:]), "xyz")
    mj.mju_mulQuat(result, camera.quat, turn)
    camera.quat[:] = result
    if layout.condition in PRESETS:
        illuminate(model, layout.condition)
