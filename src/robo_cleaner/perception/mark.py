"""The one printed mark: how the camera hangs over it, and what white looks like."""

import cv2
import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.perception.lens import SETUP

DESK = load_config()["desk_top_m"]
MARK = SETUP["mark"]
WORDS = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
CELLS = WORDS.markerSize + 2  # along a side, with the black border
# Its corners from the middle, in the order of the detector. The upper side of the mark
# looks to the left of a robot that has the sheet in front of it.
SQUARE = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]]) * MARK["side_m"] / 2


def corners_at(sheet):
    """The corners of the black square in the world, if the sheet lies there.

    sheet: x, y and heading of its middle.
    """
    x, y, heading = sheet
    c, s = np.cos(heading), np.sin(heading)
    flat = SQUARE @ np.array([[c, s], [-s, c]]) + (x, y)
    return np.column_stack((flat, np.full(4, DESK)))


def find(photo):
    """The corners of the black square in pixels.

    The detector finds it in a small copy. Then its sides are measured in the
    photograph.
    """
    gray = cv2.cvtColor(photo, cv2.COLOR_RGB2GRAY)
    factor = min(MARK["search_px"] / max(gray.shape), 1)
    small = cv2.resize(gray, None, None, factor, factor, cv2.INTER_AREA)
    options = cv2.aruco.DetectorParameters()
    options.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_APRILTAG
    corners, ids, _ = cv2.aruco.ArucoDetector(WORDS, options).detectMarkers(small)
    numbers = np.ravel(ids).tolist() if len(corners) else []
    if (times := numbers.count(MARK["id"])) != 1:
        raise ValueError("Two printed marks in sight" if times else "No printed mark")
    # This method counts from the corner of the first pixel, a lens from its centre.
    square = corners[numbers.index(MARK["id"])].reshape(4, 2).astype(float)
    square = square / factor - 0.5
    for reach in MARK["side_reach"]:
        square = _sides(gray, square, reach)
    return square


def _sides(gray, square, reach):
    """The corners again, where the four measured sides cross.

    The detector gives a corner to half a pixel only. A side is measured all along its
    middle part. Where the edge of the black paper is follows from how much of a line
    across it is bright. The paper gets darker away from the lamp. So every line has its
    own white and black, and a shorter one tells it better.

    reach: how far this line goes to both sides, in cells of the mark.
    """
    middle, lines = square.mean(axis=0), []
    first, last = MARK["side_part"]
    for a, b in zip(square, np.roll(square, -1, axis=0), strict=True):
        long = np.linalg.norm(b - a)
        along = (b - a) / long
        out = np.array([along[1], -along[0]])
        out = out if out @ (a - middle) > 0 else -out
        far = reach * long / CELLS
        steps = np.linspace(-far, far, 41)
        places = np.linspace(first * long, last * long, 100)
        points = a + places[:, None, None] * along + steps[:, None] * out
        if points.min() < 0 or (points > np.array(gray.shape[::-1]) - 1).any():
            raise ValueError("The printed mark is cut off")
        points = points.astype(np.float32)
        value = cv2.remap(gray, points[..., 0], points[..., 1], cv2.INTER_LINEAR)
        value = value.astype(float)
        dark, light = (
            np.polyval(np.polyfit(places, end.mean(axis=1), 1), places)
            for end in (value[:, :6], value[:, -6:])
        )
        share = (value.mean(axis=1) - dark) / np.maximum(light - dark, 1)
        slope, start = np.polyfit(places, far * (1 - 2 * share), 1)
        lines.append([a + t * along + (start + slope * t) * out for t in (0, long)])
    corners = []
    for (a, b), (c, d) in zip([lines[-1], *lines], lines, strict=False):
        part = np.linalg.solve(np.column_stack((b - a, c - d)), c - a)[0]
        corners.append(a + part * (b - a))
    return np.array(corners)


def hang(corners, lens, sheet):
    """The pose of the camera, if the sheet lies there, and how far off a corner is.

    One square has two solutions. The one that explains its corners better is taken.
    """
    points = corners_at(sheet)
    middle, best = points.mean(axis=0), None
    _, turns, moves, _ = cv2.solvePnPGeneric(
        points - middle, corners, lens.matrix, None, flags=cv2.SOLVEPNP_IPPE
    )
    for turn, move in zip(turns, moves, strict=True):
        turn, move = cv2.solvePnPRefineLM(
            points - middle, corners, lens.matrix, None, turn, move
        )
        seen = np.eye(4)  # the world in the axes of the camera
        seen[:3, :3], seen[:3, 3] = cv2.Rodrigues(turn)[0], move.ravel()
        camera = np.linalg.inv(seen)
        camera[:3, 3] += middle
        error = np.linalg.norm(lens.pixels(camera, points) - corners, axis=1).max()
        if best is None or error < best[1]:
            best = camera, error
    return best


def in_daylight(photo, corners):
    """The photograph as white light of the usual brightness would show it.

    So the limits for colours hold in every light. The paper around the black square is
    white: nothing without a gloss is brighter.
    """
    middle, mask = corners.mean(axis=0), np.zeros(photo.shape[:2], np.uint8)
    paper = np.round(middle + MARK["paper"] * (corners - middle)).astype(np.int32)
    cv2.fillConvexPoly(mask, paper, 1)
    white = np.percentile(photo[mask > 0], 80, axis=0)
    picture = photo * (MARK["white"] / np.maximum(white, 1))
    # A colour that is too bright now gets darker. Cutting it off would change its hue.
    picture = picture / np.maximum(picture.max(axis=2, keepdims=True) / 255, 1)
    return picture.astype(np.uint8)
