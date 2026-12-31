"""Where the robot stands, from the folded arm that it sees in its own photograph.

The mark tells how the camera hangs over the sheet. But nobody measures where the sheet
lies. The robot knows the shape of its arm and the angles of its joints, so the outline
of the arm in the photograph tells how it stands to the sheet.
"""

from dataclasses import dataclass
from itertools import product

import cv2
import numpy as np

from robo_cleaner.perception import mark
from robo_cleaner.perception.lens import SETUP

ARM = SETUP["own_arm"]
MIDDLE = np.array([*mark.MARK["place_m"], mark.DESK])
BESIDE = np.array([(1, 0), (-1, 0), (0, 1), (0, -1)]) * ARM["beside_m"]
BESIDE = np.column_stack((BESIDE, np.zeros((4, 2))))  # see moved()


@dataclass(frozen=True)
class Fit:
    """How well the arm of the drawing lies over the one in the photograph."""

    sheet: np.ndarray  # see moved()
    good: float  # from 1 on it is the arm
    doubt: float = 0.0  # standard deviation of the last number of the sheet that moved


def moved(camera, sheet):
    """The camera after the sheet and everything with it moved about the robot.

    sheet: x and y in metres and the heading in radians, all about the origin. Then the
        share by which the mark on it is larger than it should be. The camera is as much
        farther away from it.
    """
    x, y, heading, larger = sheet
    c, s = np.cos(heading), np.sin(heading)
    move = np.array([[c, -s, 0, x], [s, c, 0, y], [0, 0, 1, 0], [0, 0, 0, 1]])
    away = camera.copy()
    away[:3, 3] += larger * (camera[:3, 3] - MIDDLE)
    return move @ away


def _around(mask, lens, step):
    """Every step-th pixel on the border of the parts of a mask, and the direction out
    of them."""
    found = [(np.empty((0, 2)),) * 2]
    lines, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    for line in lines:
        line, count, far = line[:, 0].astype(float), len(line), ARM["straight_px"]
        at = np.arange(0, count, step)
        way = line[(at + far) % count] - line[(at - far) % count]
        long = np.linalg.norm(way, axis=1)
        straight = long > 1.5 * far  # a corner of the border has no direction
        spots, way = line[at][straight], way[straight] / long[straight][:, None]
        out = np.column_stack((way[:, 1], -way[:, 0]))
        u, v = lens.nearest(spots + 3 * out)
        out[mask[v, u] > 0] *= -1
        found.append((spots, out))
    return map(np.concatenate, zip(*found, strict=True))


def outline(drawn, lens, camera, step):
    """Every step-th point on the edges of the arm.

    drawn: how far its surface is from the camera, 0 where there is none, and where the
        motors are. They are black, so they have an edge to the printed parts.
    The values are the pixels, the direction outwards, the places in the world and
    whether it is an edge of a motor. What lies out of that is brighter.
    """
    depth, motors = drawn
    arm = (depth > 0).astype(np.uint8)
    spots, out = _around(arm, lens, step)
    if not len(spots):
        raise ValueError("The arm is not in the photograph")
    if ARM["printed_black"]:  # as the motors, so there is no edge between them
        motors = np.zeros_like(motors)
    inner, away = _around(motors.astype(np.uint8), lens, step)
    u, v = lens.nearest(inner + 3 * away)
    printed = (arm[v, u] > 0) & ~motors[v, u]
    motor = np.repeat((False, True), (len(spots), printed.sum()))
    spots = np.concatenate((spots, inner[printed]))
    out = np.concatenate((out, away[printed]))
    # Of two parts beside each other the nearer one has the edge
    near = cv2.erode(np.where(arm > 0, depth, np.float32(9)), np.ones((3, 3)))
    column, row = spots.astype(int).T
    places = lens.places(camera, spots, near[row, column])
    # The edge is between this pixel and the next one
    return spots + 0.5 * out, out, places, motor


def about(point, sheet):
    """The same move of the sheet, with its turn about this point given about the
    origin."""
    x, y, heading = sheet
    c, s = np.cos(heading), np.sin(heading)
    move = np.add(point, (x, y)) - np.array([[c, -s], [s, c]]) @ point
    return np.array([*move, heading])


def starts(view, told, spots, out, places, motor):
    """Places where the sheet may lie, the likeliest first.

    The arm of one drawing is moved over the edges in the photograph. told: where the
    middle of the sheet should lie, x and y.
    """
    reach, step = ARM["search_m"], ARM["search_step_m"]
    turn, by = ARM["search_deg"], ARM["search_step_deg"]
    line = np.arange(-reach, reach + step / 2, step)
    turns = np.deg2rad(np.arange(-turn, turn + by / 2, by))
    sheets = np.array([about(told, one) for one in product(line, line, turns)])
    c, s = np.cos(sheets[:, 2]), np.sin(sheets[:, 2])
    turning = np.moveaxis(np.array([[c, -s], [s, c]]), 2, 0)  # one for every sheet
    # The sheet moves with the camera. So the arm moves the other way in its axes
    apart = places[None, :, :2] - sheets[:, None, :2]
    seen = np.concatenate(
        (apart @ turning, np.broadcast_to(places[:, 2:], (*apart.shape[:2], 1))), axis=2
    )
    pixels = view.lens.pixels(view.camera, seen)
    inside = view.lens.inside(pixels)
    far = np.minimum(view.distance(pixels, out @ turning, ~motor), ARM["near_px"])
    count = inside.sum(axis=1)
    scores = np.where(
        count > len(places) / 2, (far * inside).sum(axis=1) / np.maximum(count, 1), 99
    )
    found = []
    for number in np.argsort(scores):
        sheet = sheets[number]
        apart = (  # the arm stands at the origin
            np.linalg.norm(sheet[:2] - other[:2]) > 1.5 * step
            or abs(sheet[2] - other[2]) > 1.5 * np.deg2rad(by)
            for other in found
        )
        if all(apart):
            found.append(np.append(sheet, 0))
        if len(found) == ARM["starts"]:
            break
    return found


def fit(view, arm, sheet, reaches=ARM["reach_px"], free=3):
    """Move the sheet until the arm fits, and tell how well.

    arm: arm(camera, lens) draws it, see outline().
    sheet: see moved(). free: how many of its numbers may change.
    reaches: how far beside the arm an edge is looked for, round by round.
    """
    sheet = np.array(sheet, float)
    for number, reach in enumerate(reaches):
        camera = moved(view.camera, sheet)
        if number % 2 == 0:  # drawing takes the most time
            edges = outline(arm(camera, view.lens), view.lens, camera, 3)
        _, out, places, motor = edges
        spots = view.lens.pixels(camera, places) + 0.5 * out
        clear = view.lens.inside(spots, reach + 2)
        spots, out, places, motor = (one[clear] for one in (spots, out, places, motor))
        if len(spots) < ARM["points_min"]:
            return Fit(sheet, 0.0)
        off, steep = view.steepest(spots, out, reach, 49, ~motor)
        there = steep >= ARM["slope_min"]
        if there.sum() < ARM["points_min"]:
            return Fit(sheet, 0.0)
        now = view.lens.pixels(camera, places)
        rows = [
            (
                (view.lens.pixels(moved(view.camera, sheet + by), places) - now) * out
            ).sum(axis=1)
            for by in np.eye(4)[:free] * 1e-4
        ]
        # The last number is the same for all: an edge may look sharp or soft
        rows = np.column_stack((*np.divide(rows, 1e-4), np.ones(len(places))))[there]
        off, weight = off[there], np.ones(there.sum())
        for _ in range(12):  # the edges of other things lose their pull
            move = np.linalg.lstsq(rows * weight[:, None], off * weight, rcond=None)[0]
            rest = rows @ move - off
            pull, weight = weight, 1 / np.sqrt(1 + (rest / ARM["loose_px"]) ** 2)
        sheet[:free] += move[:free]
    # The last move once more, for how much the edges leave open
    rows, rest = rows * pull[:, None], rest * pull
    spread = np.linalg.pinv(rows.T @ rows)[free - 1, free - 1]
    doubt = np.sqrt(spread * (rest @ rest) / len(rest))
    # Beside the outline may be a clearer edge, such as that of a shadow. So the nearest
    # edge of every point counts here
    camera = moved(view.camera, sheet)
    spots, out, _, motor = outline(arm(camera, view.lens), view.lens, camera, 3)
    clear = view.lens.inside(spots, 2)
    near = view.distance(spots, out, ~motor) <= ARM["close_px"]
    parts = [(clear & ~motor, ARM["outline_min"])]
    if not ARM["printed_black"]:
        parts.append((clear & motor, ARM["motors_min"]))
    if min(part.sum() for part, _ in parts) < ARM["points_min"]:
        return Fit(sheet, 0.0)
    good = min(near[part].mean() / least for part, least in parts)
    return Fit(sheet, good, doubt)


def find_robot(view, told, arm):
    """The pose of the camera from the robot, and how the sheet moved for that.

    view: its camera pose holds if the sheet lies where it was told, x and y.
    The arm has its own size, so it also tells whether the mark was printed as large as
    it should be. Otherwise every distance would be wrong by the same share.
    """
    try:
        drawn = arm(view.camera, view.lens)
        likely = starts(view, told, *outline(drawn, view.lens, view.camera, 8))
    except ValueError:
        likely = []
    best = Fit(np.zeros(4), 0.0)
    for sheet in likely:
        now = fit(view, arm, sheet)
        if now.good >= ARM["promising"]:
            # Two edges of the gripper lie beside each other. It may have been the other
            for by in BESIDE:
                if now.good >= 1:
                    break
                now = max(now, fit(view, arm, now.sheet + by), key=lambda one: one.good)
        best = max(best, now, key=lambda one: one.good)
        if best.good >= 1:
            break
    seen = best.good >= 1
    if seen:
        grown = fit(view, arm, best.sheet, ARM["reach_px"][-2:], free=4)
    else:  # the size may be what is wrong. Then the best place is no good start either
        for sheet in (best.sheet, *likely[: ARM["starts_grown"]]):
            grown = fit(view, arm, sheet, free=4)
            if grown.good >= 1:
                break
    off = grown.sheet[3]
    # With few edges in sight the size is not sure enough to blame the print
    if abs(off) > ARM["print_off_max"] + 3 * grown.doubt and grown.good >= 1:
        size = f"{100 * abs(off):.1f} % too {'large' if off > 0 else 'small'}"
        raise ValueError(f"The printed mark is {size}")
    if not seen:
        raise ValueError("The arm is not where the joints tell")
    return moved(view.camera, best.sheet), best.sheet


def lies(told, sheet):
    """Where the middle of the sheet lies, x, y and heading, after this move of it."""
    x, y, heading, _ = sheet
    c, s = np.cos(heading), np.sin(heading)
    middle = np.array([[c, -s], [s, c]]) @ told[:2] + (x, y)
    return np.array([*middle, told[2] + heading])


def shade(drawn):
    """The pixels where the arm may be. Its joints and its cables take some more."""
    depth, _ = drawn
    wide = np.ones((2 * ARM["margin_px"] + 1,) * 2, np.uint8)
    return cv2.dilate((depth > 0).astype(np.uint8), wide) > 0
