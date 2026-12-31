"""Bins without any print, and what is in them, by their shape in one photograph.

A wall that stands upright is lit in another way than all that looks up: the desk, the
rim and the floor. So the upper and the lower edge of a wall are visible even when a
white bin stands on a white desk. The sizes of a bin are known, its place is not.
"""

from dataclasses import dataclass, replace
from functools import cache

import cv2
import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.perception.lens import SETUP

CONFIG = load_config()
BINS = SETUP["bins"]
DESK, FLOOR, RIM = (
    CONFIG[name] for name in ("desk_top_m", "bin_floor_height_m", "bin_wall_height_m")
)
WALL = CONFIG["pick_place"]["wall_thickness_m"]
INNER = CONFIG["bin_inside_m"] / 2  # half a side
OUTER = INNER + WALL
# Every millimetre of the desk around a bin, where its walls may throw a shadow
WAYS = (1, 0), (0, 1)
AROUND = np.arange(-OUTER - 0.0365, OUTER + 0.037, 0.001)
AROUND = np.stack(np.meshgrid(AROUND, AROUND, indexing="ij"), axis=-1).reshape(-1, 2)
AROUND = AROUND[(abs(AROUND) > OUTER + 0.001).any(axis=1)]


def turned(points, heading):
    """Points in the axes of a bin, seen in those of the desk."""
    c, s = np.cos(heading), np.sin(heading)
    return points @ np.array([[c, s], [-s, c]])


@dataclass(frozen=True)
class Faces:
    """Points along the edges of all upright faces of a bin, in its own axes.

    Every side has an outer face from the desk to the rim and an inner one from the
    floor to the rim.
    """

    points: np.ndarray
    along: np.ndarray  # the direction of the edge at every point
    normals: np.ndarray  # the side that its face looks at
    middles: np.ndarray  # a point of the face
    lower: np.ndarray  # below that, on the lower edge of the face
    sides: np.ndarray  # number of the side of the bin
    numbers: np.ndarray  # and of the face
    deep: np.ndarray  # whether it lies on the lower edge of an inner face
    known: np.ndarray  # whether something that looks up and is as bright as the rim is
    # on the other side of the edge. At the desk and at a corner nobody knows that.

    def every(self, step):
        return Faces(*(value[::step] for value in vars(self).values()))


def _faces():
    rows = []
    for side in range(4):
        turn = turned(np.eye(2), side * np.pi / 2).T
        for out, half, low in ((1, OUTER, 0), (-1, INNER, FLOOR)):
            corners = [(-half, low), (half, low), (half, RIM), (-half, RIM)]
            corners = np.array([(half, y, z) for y, z in corners])
            corners[:, :2] = corners[:, :2] @ turn.T
            normal, middle = np.append(turn @ [out, 0], 0), corners.mean(axis=0)
            lower = np.append(middle[:2], low)
            for number in range(4):
                first, last = corners[number], corners[(number + 1) % 4]
                long = np.linalg.norm(last - first)
                count = max(round(long / BINS["step_m"]), 2)
                deep = out < 0 and number == 0
                known = deep or number == 2
                rows += [
                    (
                        first + (at + 0.5) / count * (last - first),
                        (last - first) / long,
                        normal,
                        middle,
                        lower,
                        side,
                        2 * side + (out < 0),
                        deep,
                        known,
                    )
                    for at in range(count)
                ]
    return Faces(*map(np.array, zip(*rows, strict=True)))


FACES = _faces()
FEW = FACES.every(5)


def placed(points, places, height=DESK):
    """Points of a bin for every place (x, y, heading), as an array of all of them."""
    x, y, heading = np.asarray(places, float).T[..., None]
    c, s = np.cos(heading), np.sin(heading)
    a, b, z = points.T
    z = np.broadcast_to(z + height, (len(x), len(points)))
    return np.stack((x + c * a - s * b, y + s * a + c * b, z), axis=-1)


def behind(ground, slope):
    """Whether a wall stands in the way from these places of the desk up along a line.

    slope: how far the line goes to the side for every metre that it goes up. One for
    all places or one for every place.
    """
    way = np.zeros(len(ground), bool)
    for height in np.linspace(0, RIM, 9):
        way |= (abs(ground + height * slope) < OUTER).all(axis=1)
    return way


@cache
def shadows():
    """The slopes of the light that are tried, and the shadow of the walls on every
    other millimetre of the floor for each of them."""
    most = BINS["shadow_slope_max"]
    line = np.linspace(-most, most, BINS["shadow_slopes"])
    slopes = np.stack(np.meshgrid(line, line, indexing="ij"), axis=-1).reshape(-1, 2)
    line = np.arange(1, round(2000 * INNER), 2) / 1000 + 0.0005 - INNER
    floor = np.stack(np.meshgrid(line, line, indexing="ij"), axis=-1).reshape(-1, 2)
    dark = [(abs(floor + (RIM - FLOOR) * s) > INNER).any(axis=1) for s in slopes]
    return slopes, np.array(dark, float)


def _across(view, points, way):
    """The direction across a line through these points in the photograph."""
    line = view.pixels(points + 0.001 * way) - view.pixels(points)
    across = np.stack((-line[..., 1], line[..., 0]), axis=-1)
    return across / np.maximum(np.linalg.norm(across, axis=-1, keepdims=True), 1e-9)


def edges(view, places, faces=FACES):
    """Where the edges of a bin appear, the direction out of their face, and which are
    in sight.

    A face that is seen almost from its edge is a line without two sides. A wall right
    below the camera is such a one. It tells nothing.
    """
    places = np.atleast_2d(places)
    points = placed(faces.points, places)
    ways = np.column_stack((places[:, :2] * 0, places[:, 2]))
    normals, along = (placed(way, ways, 0) for way in (faces.normals, faces.along))
    middles, lower = (placed(point, places) for point in (faces.middles, faces.lower))
    eye = view.camera[:3, 3] - middles
    pixels, across = view.pixels(points), _across(view, points, along)
    level = np.stack((-normals[..., 1], normals[..., 0], normals[..., 2]), axis=-1)
    high = view.pixels(middles) - view.pixels(lower)
    high = 2 * np.abs((high * _across(view, middles, level)).sum(axis=-1))
    outwards = ((pixels - view.pixels(middles)) * across).sum(axis=-1, keepdims=True)
    across = np.where(outwards < 0, -across, across)
    u, v = view.lens.nearest(pixels)
    sight = ((eye * normals).sum(axis=-1) > 0) & (high >= BINS["face_min_px"])
    sight &= view.lens.inside(pixels, 2) & ~view.hidden[v, u]
    return pixels, across, sight


def likeness(view, places):
    """How near the edges of a bin at every place are to edges, from 0 to 1, and how
    many of them are in sight."""
    pixels, across, sight = edges(view, places, FEW)
    near = np.maximum(1 - view.distance(pixels, across) / BINS["reach_px"], 0)
    count = sight.sum(axis=1)
    return (near * sight).sum(axis=1) / np.maximum(count, 1), count


def _outwards(view, pixels, across, sight):
    """The directions in which it gets brighter at the edges in sight.

    What looks up has more light from the ceiling than an upright face. So the edges of
    a face get brighter outwards, unless a window lights this face more.
    """
    bright, dark = (
        view.steepest(pixels, way, BINS["slide_px"], 17, either=False)[1]
        for way in (across, -across)
    )
    way = across.copy()
    for number in range(8):
        own = (FACES.numbers[sight] == number) & FACES.known[sight]
        if own.any() and dark[own].sum() > BINS["face_light"] * bright[own].sum():
            way[own] *= -1
    return way


def slide(view, place, reach, rounds):
    """Move a bin until its edges lie on the steepest places beside them."""
    place = np.array(place, float)
    for _ in range(rounds):
        (pixels,), (across,), (sight,) = edges(view, place)
        if not sight.any():
            break
        pixels = pixels[sight]
        across = _outwards(view, pixels, across[sight], sight)
        off, steep = view.steepest(pixels, across, reach, 17, ~FACES.known[sight])
        found, steps = steep >= SETUP["slope_min"], (1e-4, 1e-4, 1e-3)
        if found.sum() < 20:
            break
        rows = [
            (view.pixels(placed(FACES.points, [place + by]))[0][sight] - pixels)
            for by in np.diag(steps)
        ]
        rows = np.column_stack(
            [
                (row * across).sum(axis=1) / by
                for row, by in zip(rows, steps, strict=True)
            ]
        )[found]
        off, weight, move = off[found], np.ones(found.sum()), np.zeros(3)
        for _ in range(5):  # edges of other things lose their pull
            move = np.linalg.lstsq(rows * weight[:, None], off * weight, rcond=None)[0]
            weight = 1 / np.sqrt(1 + ((rows @ move - off) / 0.7) ** 2)
        place += move
        if (abs(move) < (2e-5, 2e-5, 1e-4)).all():
            break
    return place


@dataclass(frozen=True)
class Bin:
    """A bin that was found, and how much of it the photograph confirms, from 0 to 1."""

    place: np.ndarray  # x, y and heading
    share: float  # of all its edges in sight
    side: float  # the same for the side with the least of them
    beside: float = 0  # the same as share for the best place that is not this one
    why: str = ""  # why it does not count as empty


def _near(view, pixels, across, sight):
    """Which points in sight have an edge of the right kind beside them."""
    near = np.zeros(len(pixels), bool)
    way = _outwards(view, pixels[sight], across[sight], sight)
    away = view.distance(pixels[sight], way, ~FACES.known[sight])
    near[sight] = away <= BINS["close_px"]
    return near


def confirm(view, place):
    """How much of a bin at this place the photograph shows."""
    (pixels,), (across,), (sight,) = edges(view, place)
    if not sight.any():
        return Bin(place, 0, 0)
    near = _near(view, pixels, across, sight)
    sides = (near[sight & (FACES.sides == side)] for side in range(4))
    return Bin(place, near[sight].mean(), min(one.mean() for one in sides if len(one)))


def look_down(view, place):
    """The floor of a bin as seen from straight above, one pixel for every millimetre,
    and which part of it is in sight.

    A wall hides the floor behind it. A thing in the bin stands on the floor, so it
    hides the place below it from every side.
    """
    long = round(1000 * 2 * INNER)
    line = (np.arange(long) + 0.5) / 1000 - INNER
    a, b = np.meshgrid(line, line, indexing="ij")
    floor = np.column_stack((a.ravel(), b.ravel(), np.full(a.size, FLOOR)))
    pixels = view.pixels(placed(floor, [place]))[0].astype(np.float32)
    eye = view.camera[:3, 3] - (place[0], place[1], DESK)
    eye[:2] = turned(eye[None, :2], -place[2])[0]
    part = (RIM - FLOOR) / (eye[2] - FLOOR)
    through = floor[:, :2] + part * (eye[:2] - floor[:, :2])  # at the height of the rim
    sight = (abs(through) <= INNER - BINS["beside_rim_m"]).all(axis=1)
    sight &= (abs(floor[:, :2]) <= INNER - BINS["beside_wall_m"]).all(axis=1)
    u, v = view.lens.nearest(pixels)
    sight &= view.lens.inside(pixels, 1) & ~view.hidden[v, u]
    pixels = pixels.reshape(*a.shape, 2)
    image = cv2.remap(view.white, pixels[..., 0], pixels[..., 1], cv2.INTER_LINEAR)
    return image, sight.reshape(a.shape)


def rims_lit(view, place):
    """Whether the rims are as bright as the floor. Both look up.

    One wall beside its place a bin has nearly the same edges. But then the middle of a
    rim lies on a wall, which is lit in another way. Where the phone or the arm keeps
    the light away, a rim is as dark as the floor beside it.
    """
    long = INNER - 2 * WALL
    line = np.linspace(-long, long, 40)
    rim = np.column_stack((np.full(40, (OUTER + INNER) / 2), line))
    points = np.concatenate([turned(rim, side * np.pi / 2) for side in range(4)])
    pixels = view.pixels(placed(np.c_[points, np.full(160, RIM)], [place]))[0]
    u, v = view.lens.nearest(pixels)
    seen = (view.lens.inside(pixels, 1) & ~view.hidden[v, u]).reshape(4, 40)
    image, sight = look_down(view, place)
    if sight.sum() < BINS["rim_floor_mm2"]:
        return False
    bright = image.max(axis=2)
    smooth = as_empty(bright[..., None], sight)[1][..., 0]
    border = round(1000 * BINS["beside_wall_m"])
    beside = np.rint(1000 * (points + INNER) - 0.5).astype(int)
    beside = np.clip(beside, border, len(image) - 1 - border)
    floor = np.minimum(np.percentile(bright[sight], 75), smooth[tuple(beside.T)])
    x, y = pixels.astype(np.float32).T
    light = cv2.remap(view.light, x, y, cv2.INTER_LINEAR).ravel()
    lit = (light >= BINS["rim_light_min"] * floor).reshape(4, 40)
    shares = [lit[k][seen[k]].mean() for k in range(4) if seen[k].sum() >= 10]
    return min(shares, default=0) >= BINS["rim_share_min"]


def settle(view, place):
    """The best place near this one, and how much the photograph shows of the next best.

    The two faces of a wall look alike, so the places beside it by the thickness of a
    wall are tried as well. The best of them may still be two walls away, so in the end
    comes the place all around that is most like a bin.
    """
    first = confirm(view, slide(view, place, BINS["slide_px"], 10))
    if first.share < BINS["weak_share"]:
        return first
    steps = (-WALL, 0, WALL)
    beside = np.array([(a, b) for a in steps for b in steps if a or b])
    beside = np.column_stack((turned(beside, first.place[2]), np.zeros(8)))
    near = BINS["slide_px"] / 2
    tried = [first]
    tried += [confirm(view, slide(view, first.place + by, near, 5)) for by in beside]
    line = np.arange(-BINS["around_m"], BINS["around_m"] + 1e-9, 0.002)
    around = np.stack(np.meshgrid(line, line, indexing="ij"), axis=-1).reshape(-1, 2)
    around = np.column_stack((around, np.zeros(len(around)))) + first.place
    most = around[likeness(view, around)[0].argmax()]
    tried.append(confirm(view, slide(view, most, near, 5)))
    tried.sort(key=lambda one: -one.share)
    lit = (one for one in tried if rims_lit(view, one.place))
    best = next(lit, None)
    if best is None:
        return replace(first, share=0)
    for one in lit:
        if np.linalg.norm(one.place[:2] - best.place[:2]) > WALL / 2:
            return replace(best, beside=one.share)
    return best


def on_desk(places, desk, slack=0.0):
    """For every place, whether a whole bin that stands there would be on the desk.

    desk: its lowest and its highest x and y. slack: how far it may stand out, in m.
    """
    foot = np.array([(1, 1, 0), (1, -1, 0), (-1, 1, 0), (-1, -1, 0)]) * OUTER
    foot = placed(foot, places)[..., :2]
    low, high = desk
    return ((foot >= low - slack) & (foot <= high + slack)).all(axis=(1, 2))


def find(view, desk, headings, step):
    """Every bin that the robot can reach.

    headings: those to try, in degrees. step: metres between two places to try.
    """
    area = CONFIG["safety"]
    middle, reach = area["axis_x_m"], area["radius_max_m"]
    ahead = np.arange(middle - reach, middle + reach + step, step)
    aside = np.arange(-reach, reach + step, step)
    grid = np.meshgrid(ahead, aside, np.deg2rad(headings), indexing="ij")
    grid = np.stack(grid, axis=-1).reshape(-1, 3)
    grid = grid[np.hypot(grid[:, 0] - middle, grid[:, 1]) <= reach]
    # A tile of the floor of the room is as square. The slack leads to the next place
    grid = grid[on_desk(grid, desk, step)]
    parts = [
        likeness(view, part) for part in np.array_split(grid, len(grid) // 400 + 1)
    ]
    alike, count = map(np.concatenate, zip(*parts, strict=True))
    alike[count < BINS["sight_min"] * count.max()] = 0
    found = []
    while alike.max() >= BINS["alike_min"]:
        start = grid[alike.argmax()]
        one = settle(view, start)
        near = np.linalg.norm(one.place[:2] - start[:2]) <= 2 * step
        alone = all(np.linalg.norm(one.place[:2] - b.place[:2]) > OUTER for b in found)
        good = one.share >= BINS["share_min"] and one.side >= BINS["side_min"]
        good &= on_desk([one.place], desk)[0]  # it may have moved over the edge
        if near and good:
            found += [one] if alone else []
            middle = one.place if alone else start
            done = np.linalg.norm(grid[:, :2] - middle[:2], axis=1) < 1.5 * OUTER
        else:  # another heading may still lead to a bin there
            done = np.linalg.norm(grid[:, :2] - start[:2], axis=1) < 2 * step
            done &= grid[:, 2] == start[2]
        alike[done] = 0
    return found


def _lower_edges(view, place):
    """How much of the lower edges of the inner faces is there, from 0 to 1.

    A thing in the bin hides the lower edge of the wall behind it, even when it is as
    white as the floor. A face that looks lower than face_px tells nothing about it: its
    upper edge would be too near to its lower one.
    """
    least = 1.0
    (pixels,), (across,), (sight,) = edges(view, place)
    near = _near(view, pixels, across, sight)
    high = np.add(FACES.points, (0, 0, RIM - FLOOR))
    upper = view.pixels(placed(high, [place]))[0]
    tall = np.abs(((upper - pixels) * across).sum(axis=1)) >= BINS["face_px"]
    for side in range(4):
        own = tall & sight & FACES.deep & (side == FACES.sides)
        if own.sum() >= BINS["face_points_min"]:
            least = min(least, near[own].mean())
    return least


def _desk(view, place):
    """The brightness of the desk around a bin at the points AROUND, and which of them
    are in sight. The bin hides some of it."""
    points = np.column_stack((AROUND, np.zeros(len(AROUND))))
    pixels = view.pixels(placed(points, [place]))[0]
    eye = view.camera[:3, 3] - (place[0], place[1], DESK)
    slope = turned(eye[None, :2], -place[2])[0] / eye[2]
    u, v = view.lens.nearest(pixels)
    sight = ~behind(AROUND, slope - AROUND / eye[2])
    sight &= view.lens.inside(pixels, 1) & ~view.hidden[v, u]
    x, y = pixels.astype(np.float32).T
    return cv2.remap(view.light, x, y, cv2.INTER_LINEAR).ravel().astype(float), sight


def shadow(light, sight, desk):
    """How far the light of a lamp goes to the side for every metre that it comes down,
    in the axes of the bin: every slope that fits, the best first. None fits without a
    shadow of the walls on the floor.

    A lamp beside the bin makes one along a wall or along two that meet. A thing that
    lies there may look the same. But the lamp makes another shadow, on the desk behind
    the opposite walls.

    light: brightness of the floor, one value for every millimetre. desk: see _desk().
    """
    slopes, on_floor = shadows()
    light, sight = light[1::2, 1::2].ravel(), sight[1::2, 1::2].ravel()
    dark, bright = on_floor @ sight, on_floor @ (light * sight)
    lit, rest = sight.sum() - dark, (light * sight).sum() - bright
    apart = rest / np.maximum(lit, 1) - bright / np.maximum(dark, 1)
    gain = np.where((dark > 0) & (lit > 0) & (apart > 0), dark * lit * apart**2, 0)
    if not gain.max():
        return []
    # Several slopes tell the same on the floor, because its border is not looked at
    likely = np.flatnonzero(gain >= BINS["shadow_alike"] * gain.max())
    around, free = desk

    def outside(slope):
        there = behind(AROUND, slope)
        if (there & free).sum() < BINS["shadow_mm2"]:
            return 1.0
        return np.median(around[there & free]) / np.median(around[free & ~there])

    # A wide lamp makes the end soft: a part of its light goes farther to the side
    wide = BINS["shadow_wide"] * np.sign(slopes)
    beside = [min(outside(slopes[k]), outside(slopes[k] + wide[k])) for k in likely]
    share = (bright / np.maximum(dark, 1) / (rest / np.maximum(lit, 1)))[likely]
    # Often only the end of that one is in sight, and it is not as dark as the rest
    least = np.maximum(BINS["shadow_part"] * (1 - share), BINS["shadow_min"])
    fits = 1 - np.array(beside) >= least
    return slopes[likely[fits][np.argsort(-gain[likely[fits]])]]


def as_empty(image, sight, slope=None):
    """What the floor would look like if nothing lay on it: the darkest and the
    brightest values at every place, in the light of this photograph.

    The brightness may change slowly from one side to the other: the lamp is nearer
    there, or the phone keeps some of its light away. slope: see shadow().
    """
    line = (np.arange(len(image)) + 0.5) / 1000 - INNER
    a, b = np.meshgrid(line, line, indexing="ij")
    shade = edge = np.zeros(sight.shape, bool)
    if slope is not None:
        ends = (x + (RIM - FLOOR) * by for x, by in zip((a, b), slope, strict=True))
        shade = np.maximum(*map(abs, ends)) > INNER
        wide = np.ones((2 * round(1000 * BINS["shadow_soft_m"]) + 1,) * 2)
        edge = cv2.morphologyEx(shade.astype(np.uint8), cv2.MORPH_GRADIENT, wide) > 0
    a, b = a / INNER, b / INNER
    forms = np.stack((np.ones_like(a), a, b, a * a, a * b, b * b), axis=-1)
    lit, dark = sight & ~shade & ~edge, sight & shade
    if (dark & ~edge).sum() >= 50:  # a narrow shadow has no part that is all dark
        dark = dark & ~edge
    low, high = np.empty(image.shape), np.empty(image.shape)
    for number, color in enumerate(np.moveaxis(image.astype(float), 2, 0)):
        smooth = np.median(color[lit if lit.any() else sight])
        for count in (3, 3, 6, 6, 6):  # what is unlike it does not count the next time
            good = abs(color - smooth) <= BINS["floor_change_max"] * smooth
            good &= lit
            if good.sum() < 200:
                break
            numbers = np.linalg.lstsq(forms[good][:, :count], color[good], rcond=None)[
                0
            ]
            smooth = np.maximum(forms[..., :count] @ numbers, 1)
        # Where a wall hides the lamp nothing of its light is left that could change.
        # The light of the room is still there, so a black pen is darker than a shadow
        deep = np.percentile(color[dark], 30) if dark.any() else smooth
        deep = np.clip(deep, BINS["shadow_deep_min"] * smooth, smooth)
        low[..., number] = np.where(edge | shade, deep, smooth)
        high[..., number] = np.where(edge | ~shade, smooth, deep)
    return low, high


def things(colors, sight, slope=None):
    """How much of the floor looks as if something lay on it, in mm2.

    Something that lies there has a sharp outline. The shadow of the arm, of the phone
    or of a box beside the bin comes from farther above and ends softly.
    """
    low, high = as_empty(colors, sight, slope)
    floor = np.median(colors[sight], axis=0).max()
    other = np.maximum(low - colors, colors - high).max(axis=2)
    other = ((other > BINS["floor_change_max"] * floor) & sight).astype(np.uint8)
    other = cv2.morphologyEx(other, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    across, along = (cv2.Sobel(colors, cv2.CV_32F, *by, scale=1 / 8) for by in WAYS)
    sharp = np.hypot(across, along).max(axis=2) > BINS["sharp_per_mm"] * floor
    # Beyond the border of what is in sight stand the walls
    sharp &= cv2.erode(sight.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    count, parts = cv2.connectedComponents(other)
    near = cv2.dilate(parts.astype(np.float32), np.ones((3, 3), np.uint8)).astype(int)
    lines = np.bincount(near[sharp], minlength=count)
    lines[0] = 0
    return int((lines[parts] >= BINS["sharp_mm"]).sum())


def why_full(view, one):
    """Why a bin does not count as empty, or an empty text.

    It is empty when the photograph shows nothing but its floor, when nearly all of the
    floor is in sight, and when the lower edges of the walls in sight are there. The bin
    has to stand in that place and in no other one as well.
    """
    image, sight = look_down(view, one.place)
    border = round(1000 * BINS["beside_wall_m"])
    seen = sight[border:-border, border:-border].mean()
    if seen < BINS["floor_seen_min"]:
        return f"only {100 * seen:.0f} % of its floor is in sight"
    colors = image.astype(np.float32)
    floor = np.median(colors[sight], axis=0)
    if np.ptp(floor) > BINS["floor_tint_max"] or floor.max() < BINS["floor_min"]:
        return "its floor has another colour"
    different = things(colors, sight)
    if different > BINS["floor_spot_mm2"]:  # unless it is the shadow of the walls
        _, light = as_empty(colors, sight)
        light = (colors / light).mean(axis=2)
        for slope in shadow(light, sight, _desk(view, one.place)):
            different = min(different, things(colors, sight, slope))
            if different <= BINS["floor_spot_mm2"]:
                break
        else:
            return f"{different} mm2 of its floor look different"
    if (least := _lower_edges(view, one.place)) < BINS["face_share_min"]:
        return f"only {100 * least:.0f} % of an edge of its floor is there"
    if one.share - one.beside < BINS["beside_min"]:
        return "it may as well stand beside this place"
    return ""
