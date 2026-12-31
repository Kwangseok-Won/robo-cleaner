"""The plain coloured box that stands on the desk, by the outline of its colour."""

from dataclasses import dataclass

import cv2
import numpy as np

from robo_cleaner.perception.bins import DESK, OUTER, turned
from robo_cleaner.perception.lens import SETUP

BOX = SETUP["box"]
TURNS = np.deg2rad(np.arange(0, 360, 360 / BOX["directions"]))
DIRECTIONS = np.column_stack((np.cos(TURNS), np.sin(TURNS)))
UNIT = np.array([[a, b, c] for a in (-0.5, 0.5) for b in (-0.5, 0.5) for c in (0, 1)])


@dataclass(frozen=True)
class Outline:
    """A coloured patch: its hull in pixels, how far it reaches in each of the
    directions, and where the arm hides nothing of that."""

    hull: np.ndarray
    reach: np.ndarray
    clear: np.ndarray


def outlines(view):
    """The strongly coloured patches of the photograph.

    At the edge of a box the colour fades into that of the desk. So a patch starts from
    the strong pixels and grows by up to two pixels while the hue stays.
    """
    hue, saturation, value = cv2.split(cv2.cvtColor(view.white, cv2.COLOR_RGB2HSV))
    low, high = BOX["hue"]
    tint = (hue >= low) & (hue <= high) & (value >= BOX["dark"])
    strong = (tint & (saturation >= BOX["strong"])).astype(np.uint8)
    strong = cv2.morphologyEx(strong, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    near = cv2.dilate(strong, np.ones((5, 5), np.uint8)) > 0
    patches = (strong > 0) | (near & tint & (saturation >= BOX["faded"]))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(patches.astype(np.uint8))
    found = []
    for label in np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= BOX["pixels_min"]) + 1:
        rows, columns = np.nonzero(labels == label)
        hull = cv2.convexHull(np.column_stack((columns, rows)).astype(np.int32))[:, 0]
        along = DIRECTIONS @ hull.T
        u, v = hull[along.argmax(axis=1)].T
        reach = along.max(axis=1) + 0.5  # from the pixel's centre to its edge
        found.append(Outline(hull.astype(float), reach, ~view.hidden[v, u]))
    return found


def corners(box, size):
    """The corners of a box on the desk.

    box: x, y and heading. size: two sides and the height.
    """
    x, y, yaw = box
    points = UNIT * size
    flat = np.add(turned(points[:, :2], yaw), (x, y))
    return np.column_stack((flat, DESK + points[:, 2]))


def _least_squares(residual, x, step):
    """Damped least squares with a numeric Jacobian. Errors far above a pixel lose their
    pull, so a hidden part of an outline does no harm."""
    error, damping = residual(x), 1e-3

    def cost(error):
        return np.log1p(error**2).sum()

    for _ in range(40):
        rows = np.column_stack(
            [(residual(x + by) - error) / step for by in np.eye(len(x)) * step]
        )
        weight = 1 / np.sqrt(1 + error**2)
        a, b = rows * weight[:, None], error * weight
        square = a.T @ a
        for _ in range(8):
            move = np.linalg.solve(
                square + damping * np.diag(np.diag(square) + 1e-12), -a.T @ b
            )
            fresh = residual(x + move)
            if cost(fresh) < cost(error):
                break
            damping *= 10
        else:
            break
        x, error, damping = x + move, fresh, damping / 10
        if np.abs(move).max() < 1e-7:
            break
    return x, error


def fit(view, outline, size):
    """The box of this size that fits an outline: x, y and heading, the share of the
    directions in which it fits, and how many pixels the outline lies outside of it.

    One offset in pixels is free, for an edge that looks sharp or soft.
    """

    def residual(x):
        pixels = view.pixels(corners(x[:3], size))
        fitted = (DIRECTIONS @ pixels.T).max(axis=1)
        return (fitted + 1000 * x[3] - outline.reach) * outline.clear

    away = view.camera[2, 3] - DESK - size[2] / 2  # nearly, for the start only
    flat = view.lens.places(view.camera, outline.hull, np.full(len(outline.hull), away))
    middle, _, angle = cv2.minAreaRect((1000 * flat[:, :2]).astype(np.float32))
    best = None
    for turn in (0, np.pi / 2):
        start = np.array([*np.divide(middle, 1000), np.deg2rad(angle) + turn, 0])
        x, error = _least_squares(residual, start, 1e-5)
        cost = np.log1p(error**2).sum()
        if best is None or cost < best[0]:
            best = cost, x, error
    _, x, error = best
    # A soft edge moves an outline by a pixel. A larger offset would hide a wrong size
    offset = 1000 * x[3]
    error = error + outline.clear * (np.clip(offset, -1, 1) - offset)
    close = outline.clear & (abs(error) < BOX["close_px"])
    share = close.sum() / max(outline.clear.sum(), 0.75 * len(outline.clear))
    return x[:3], share, -offset


def find(view, found, size):
    """The only box of this size that stands on the desk: x, y and heading.

    found: the bins. What stands in one of them is not the box to pick.
    """
    fits = []
    for outline in outlines(view):
        box, share, outside = fit(view, outline, size)
        own = (turned((box[:2] - b.place[:2])[None], -b.place[2])[0] for b in found)
        inside = any((abs(spot) < OUTER).all() for spot in own)
        same = abs(outside) <= BOX["edge_max_px"]
        if same and share >= BOX["share_min"] and not inside:
            fits.append(box)
    if len(fits) != 1:
        raise ValueError(f"{len(fits)} boxes look like the one to pick")
    return fits[0]


def behind(view, box, size):
    """The same photograph without what the box may hide. It is no thing in a bin."""
    hull = cv2.convexHull(view.pixels(corners(box, size)).astype(np.float32))
    hidden = np.zeros(view.hidden.shape, np.uint8)
    cv2.fillConvexPoly(hidden, np.rint(hull).astype(np.int32), 1)
    wide = np.ones((2 * BOX["margin_px"] + 1,) * 2, np.uint8)
    return view.but(hidden=view.hidden | (cv2.dilate(hidden, wide) > 0))
