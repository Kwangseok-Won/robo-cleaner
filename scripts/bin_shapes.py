"""Find the bins, what is in them and the box by their shape, in one to three pictures.

Nothing is printed on them. A wall that stands upright is lit in another way than all
that looks up: the table, the rim and the floor. So the upper and the lower edge of a
wall are visible even when a white bin stands on a white table. scripts/compare_marks.py
tries this with a single printed sheet, which tells where every camera is.

All pictures belong to one moment and to one camera matrix, see same_lens(). The sizes
of the bins and of the box are known. Nothing here knows a place.
"""

from dataclasses import dataclass, replace
from functools import cached_property
from itertools import combinations

import cv2
import find_blocks as blocks
import multi_bin as bins
import numpy as np
import pick_place as pick
from pick_poc import default_workspace

SETUP = pick.CONFIG["bin_shapes"]
WALL = pick.TASK["wall_thickness_m"]
OUTER, INNER = bins.HALF, bins.HALF - WALL  # half a side of a bin
WAYS = 6  # an edge counts only for a line that runs in nearly the same direction


@dataclass(frozen=True)
class View:
    """One picture, the same as in white light of the usual brightness, the pose of its
    camera and where the arm may hide something."""

    image: np.ndarray
    white: np.ndarray
    pose: np.ndarray
    hidden: np.ndarray

    @cached_property
    def slopes(self):
        """How much the picture changes for every pixel to the right and downwards.

        Of the colours, the one that changes most. Wood is as bright as some floors.
        """
        image = cv2.GaussianBlur(
            self.image.astype(np.float32), (0, 0), SETUP["blur_px"]
        )
        right, down = (
            cv2.Scharr(image, cv2.CV_32F, *way) / 32 for way in ((1, 0), (0, 1))
        )
        most = np.hypot(right, down).argmax(axis=2)[..., None]
        return tuple(
            np.take_along_axis(slope, most, axis=2)[..., 0] for slope in (right, down)
        )

    @cached_property
    def away(self):
        """Pixels from every place to the next edge, for each of the directions."""
        right, down = self.slopes
        steep = np.hypot(right, down)
        angle = np.arctan2(down, right)
        # The highest places of the slope, seen across the edge
        ways = np.rint(np.mod(angle, np.pi) / (np.pi / 4)).astype(int) % 4
        peak = np.zeros(steep.shape, bool)
        for number, step in enumerate(((1, 0), (1, 1), (0, 1), (-1, 1))):
            sides = (
                np.roll(steep, (s * step[1], s * step[0]), (0, 1)) for s in (1, -1)
            )
            one, other = sides
            peak |= (ways == number) & (steep >= one) & (steep > other)
        edge = peak & (steep >= SETUP["slope_min"])
        way = np.mod(angle, np.pi) / np.pi * WAYS
        layers = []
        for number in range(WAYS):
            off = np.abs(np.mod(way - number + WAYS / 2, WAYS) - WAYS / 2)
            blank = (~(edge & (off <= 1))).astype(np.uint8)
            layers.append(cv2.distanceTransform(blank, cv2.DIST_L2, 3))
        return np.stack(layers)


def same_lens(image, matrix):
    """The picture as the camera of find_blocks.K would have taken it from there.

    That one may see more, see beyond(). If it saw less, the edges would be lost.
    """
    if matrix[0, 0] < blocks.K[0, 0]:
        raise ValueError("This camera sees more than the first one does")
    return cv2.warpPerspective(
        image,
        blocks.K @ np.linalg.inv(matrix),
        (blocks.WIDTH, blocks.HEIGHT),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def beyond(matrix):
    """The pixels of same_lens() that the camera of this matrix has not seen."""
    seen = np.ones((blocks.HEIGHT, blocks.WIDTH), np.float32)
    turn = blocks.K @ np.linalg.inv(matrix)
    size = blocks.WIDTH, blocks.HEIGHT
    return cv2.warpPerspective(seen, turn, size) < 1


def _walls():
    """Points along the edges of all upright faces of a bin, in its own coordinates.

    Every side has an outer face from the table to the rim and an inner one from the
    floor to the rim. The values are the points, the direction of their edge, the side
    that the face looks at, a point of the face, the number of the side, and whether the
    edge is the lower one of an inner face.
    """
    points, along, normals, faces, sides, deep = [], [], [], [], [], []
    for side in range(4):
        turn = bins.turned(np.eye(2), side * np.pi / 2).T
        for out, half, low in ((1, OUTER, 0), (-1, INNER, bins.FLOOR)):
            high = bins.RIM
            corners = [(-half, low), (half, low), (half, high), (-half, high)]
            corners = np.array([(half, y, z) for y, z in corners])
            corners[:, :2] = corners[:, :2] @ turn.T
            normal = np.append(turn @ [out, 0], 0)
            for number in range(4):
                first, last = corners[number], corners[(number + 1) % 4]
                long = np.linalg.norm(last - first)
                count = max(round(long / SETUP["step_m"]), 2)
                part = (np.arange(count) + 0.5)[:, None] / count
                points.append(first + part * (last - first))
                along += [(last - first) / long] * count
                normals += [normal] * count
                faces += [corners.mean(axis=0)] * count
                sides += [side] * count
                deep += [out < 0 and number == 0] * count
    return (
        np.concatenate(points),
        *map(np.array, (along, normals, faces, sides, deep)),
    )


POINTS, ALONG, NORMALS, FACES, SIDES, DEEP = _walls()


def _placed(points, places, height=pick.DESK):
    """Points of a bin for every place (x, y, heading), as an array of all of them."""
    x, y, heading = np.asarray(places, float).T[..., None]
    c, s = np.cos(heading), np.sin(heading)
    a, b, z = points.T
    z = np.broadcast_to(z + height, (len(x), len(points)))
    return np.stack((x + c * a - s * b, y + s * a + c * b, z), axis=-1)


def _pixels(view, points):
    flat = blocks.in_picture(view.pose, points.reshape(-1, 3))
    return flat.reshape(*points.shape[:-1], 2)


def _edges(view, places, every=1):
    """Where the edges of a bin appear, the direction across, and which are in sight.

    every: 1 for all points of the edges, 3 for every third one.
    """
    places = np.atleast_2d(places)
    points = _placed(POINTS[::every], places)
    ways = np.column_stack((places[:, :2] * 0, places[:, 2]))
    normals, along = (_placed(way[::every], ways, 0) for way in (NORMALS, ALONG))
    eye = view.pose[:3, 3] - _placed(FACES[::every], places)
    pixels = _pixels(view, points)
    line = _pixels(view, points + 0.001 * along) - pixels
    across = np.stack((-line[..., 1], line[..., 0]), axis=-1)
    across /= np.maximum(np.linalg.norm(across, axis=-1, keepdims=True), 1e-9)
    size = np.array([blocks.WIDTH, blocks.HEIGHT])
    inside = ((pixels >= 2) & (pixels < size - 3)).all(axis=-1)
    u, v = np.clip(np.rint(pixels).astype(int), 0, size - 1).transpose(2, 0, 1)
    sight = ((eye * normals).sum(axis=-1) > 0) & inside & ~view.hidden[v, u]
    return pixels, across, sight


def _distance(view, pixels, across):
    """Pixels from every point to the next edge that runs in its direction."""
    way = np.mod(np.arctan2(across[..., 1], across[..., 0]), np.pi) / np.pi * WAYS
    size = np.array([blocks.WIDTH, blocks.HEIGHT]) - 1
    u, v = np.clip(np.rint(pixels).astype(int), 0, size).transpose(2, 0, 1)
    return view.away[np.rint(way).astype(int) % WAYS, v, u]


def likeness(views, places):
    """How near the edges of a bin at every place are to edges, from 0 to 1, and how
    many of them are in sight."""
    close, count = np.zeros(len(places)), np.zeros(len(places))
    for view in views:
        pixels, across, sight = _edges(view, places, every=3)
        near = 1 - _distance(view, pixels, across) / SETUP["reach_px"]
        close += (np.maximum(near, 0) * sight).sum(axis=1)
        count += sight.sum(axis=1)
    return close / np.maximum(count, 1), count


def _slide(views, place, reach, rounds):
    """Move a bin until its edges lie on the steepest places beside them."""
    place = np.array(place, float)
    steps = np.linspace(-reach, reach, 17)
    for _ in range(rounds):
        rows, offs = [], []
        for view in views:
            (pixels,), (across,), (sight,) = _edges(view, place)
            if not sight.any():
                continue
            pixels, across = pixels[sight], across[sight]
            spots = (pixels[:, None] + steps[:, None] * across[:, None]).astype(
                np.float32
            )
            right, down = (
                cv2.remap(slope, spots[..., 0], spots[..., 1], cv2.INTER_LINEAR)
                for slope in view.slopes
            )
            steep = np.abs(right * across[:, None, 0] + down * across[:, None, 1])
            best = np.clip(
                (steep * (1 - 0.3 * abs(steps) / reach)).argmax(axis=1), 1, 15
            )
            line = np.arange(len(best))
            a, b, c = (steep[line, best + k] for k in (-1, 0, 1))
            bend = a - 2 * b + c
            part = np.where(bend < 0, (a - c) / np.where(bend < 0, 2 * bend, 1), 0)
            found = b >= SETUP["slope_min"]
            offs.append(
                (steps[best] + np.clip(part, -1, 1) * (steps[1] - steps[0]))[found]
            )
            more = [
                ((_edges(view, place + step)[0][0][sight] - pixels) * across).sum(
                    axis=1
                )
                for step in np.diag((1e-4, 1e-4, 1e-3))
            ]
            rows.append((np.array(more).T / (1e-4, 1e-4, 1e-3))[found])
        if sum(map(len, offs)) < 20:
            break
        rows, offs = np.concatenate(rows), np.concatenate(offs)
        weight, move = np.ones(len(offs)), np.zeros(3)
        for _ in range(5):  # edges of other things lose their pull
            move = np.linalg.lstsq(rows * weight[:, None], offs * weight, rcond=None)[0]
            weight = 1 / np.sqrt(1 + ((rows @ move - offs) / 0.7) ** 2)
        place += move
        if (abs(move) < (2e-5, 2e-5, 1e-4)).all():
            break
    return place


@dataclass(frozen=True)
class Bin:
    """A bin that was found, and how much of it the pictures confirm, from 0 to 1."""

    place: np.ndarray  # x, y and heading
    share: float  # of all its edges in sight
    side: float  # the same for the side with the least of them, but see over_wall()
    beside: float = 0  # the same as share for the best place that is not this one


def over_wall(view, place):
    """For every side of a bin, whether the camera hangs right above its wall. It sees
    neither face of that wall then, so nothing can confirm it."""
    eye = bins.turned(view.pose[None, :2, 3] - place[:2], -place[2])[0]
    out = np.array([eye[0], eye[1], -eye[0], -eye[1]])
    return (out >= INNER) & (out <= OUTER)


def confirm(views, place):
    """How much of a bin at this place the pictures show."""
    blind = np.all([over_wall(view, place) for view in views], axis=0)
    hits, sides = [], []
    for view in views:
        (pixels,), (across,), (sight,) = _edges(view, place)
        near = _distance(view, pixels[None], across[None])[0] <= SETUP["close_px"]
        hits.append(near[sight])
        sides.append(SIDES[sight])
    hits, sides = map(np.concatenate, (hits, sides))
    if not len(hits):
        return Bin(place, 0, 0)
    each = [
        hits[sides == side].sum() / max((sides == side).sum(), 1) for side in range(4)
    ]
    least = min(share for share, over in zip(each, blind, strict=True) if not over)
    return Bin(place, hits.mean(), least)


def settle(views, place):
    """The best place near this one, and how much the pictures show of the next best.

    The two faces of a wall look alike, so the places beside it by the thickness of a
    wall are tried as well. From above alone, one of them may look as good.
    """
    first = confirm(views, _slide(views, place, SETUP["slide_px"], 10))
    if first.share < SETUP["weak_share"]:
        return first
    near, steps = SETUP["slide_px"] / 2, (-WALL, 0, WALL)
    beside = [(a, b) for a in steps for b in steps if a or b]
    beside = np.c_[bins.turned(np.array(beside), first.place[2]), np.zeros(8)]
    tried = (
        confirm(views, _slide(views, first.place + step, near, 5)) for step in beside
    )
    tried = first, *tried
    best = max(tried, key=lambda one: one.share)
    others = [
        one.share
        for one in tried
        if np.linalg.norm(one.place[:2] - best.place[:2]) > WALL / 2
    ]
    return replace(best, beside=max(others, default=0))


def on_table(places, slack=0.0):
    """For every place, whether a whole bin that stands there would be on the table.

    slack: how many metres it may stand out.
    """
    table = default_workspace()
    foot = np.array([(1, 1), (1, -1), (-1, 1), (-1, -1)]) * OUTER
    foot = _placed(np.column_stack((foot, np.zeros(4))), places)[..., :2]
    inside = (foot >= table.lower - slack) & (foot <= table.upper + slack)
    return inside.all(axis=(1, 2))


def find_bins(views, turns="search_turn_deg", trace=None):
    """Every bin that the robot can reach.

    turns: the setting with the headings to try. trace: a list for all that was tried.
    """
    area, step = pick.CONFIG["safety"], SETUP["search_m"]
    middle, reach = area["axis_x_m"], area["radius_max_m"]
    ahead = np.arange(middle - reach, middle + reach + step, step)
    aside = np.arange(-reach, reach + step, step)
    headings = np.deg2rad(SETUP[turns])
    grid = np.stack(np.meshgrid(ahead, aside, headings, indexing="ij"), axis=-1)
    grid = grid.reshape(-1, 3)
    grid = grid[np.hypot(grid[:, 0] - middle, grid[:, 1]) <= reach]
    # A tile of the floor of the room is as square. The slack leads to the next place
    grid = grid[on_table(grid, step)]
    parts = [
        likeness(views, part) for part in np.array_split(grid, len(grid) // 400 + 1)
    ]
    alike, count = map(np.concatenate, zip(*parts, strict=True))
    alike[count < SETUP["sight_min"] * count.max()] = 0
    found = []
    while alike.max() >= SETUP["alike_min"]:
        start = grid[alike.argmax()]
        one = settle(views, start)
        near = np.linalg.norm(one.place[:2] - start[:2]) <= 2 * step
        alone = all(np.linalg.norm(one.place[:2] - b.place[:2]) > OUTER for b in found)
        if trace is not None:
            trace.append(one)
        good = one.share >= SETUP["share_min"] and one.side >= SETUP["side_min"]
        good &= on_table([one.place])[0]  # it may have moved over the edge
        if near and alone and good:
            found.append(one)
            start = one.place
        gap = np.linalg.norm(grid[:, :2] - start[:2], axis=1)
        alike[gap < (1.5 * OUTER if near and good else 2 * step)] = 0
    return found


def look_down(view, place):
    """The floor of a bin as seen from straight above, and which part of it is in sight.

    A wall hides the floor behind it. A thing in the bin stands on the floor, so it
    hides the place below it from every side.
    """
    long = round(1000 * 2 * INNER)
    line = (np.arange(long) + 0.5) / 1000 - INNER
    a, b = np.meshgrid(line, line, indexing="ij")
    floor = np.column_stack((a.ravel(), b.ravel(), np.full(a.size, bins.FLOOR)))
    pixels = _pixels(view, _placed(floor, [place]))[0].astype(np.float32)
    eye = view.pose[:3, 3] - (place[0], place[1], pick.DESK)
    eye[:2] = bins.turned(eye[None, :2], -place[2])[0]
    part = (bins.RIM - bins.FLOOR) / (eye[2] - bins.FLOOR)
    through = floor[:, :2] + part * (eye[:2] - floor[:, :2])  # at the height of the rim
    sight = (abs(through) <= INNER - SETUP["beside_rim_m"]).all(axis=1)
    sight &= (abs(floor[:, :2]) <= INNER - SETUP["beside_wall_m"]).all(axis=1)
    size = np.array([blocks.WIDTH, blocks.HEIGHT])
    sight &= ((pixels >= 1) & (pixels <= size - 2)).all(axis=1)
    u, v = np.clip(np.rint(pixels).astype(int), 0, size - 1).T
    sight &= ~view.hidden[v, u]
    shape = a.shape
    pixels = pixels.reshape(*shape, 2)
    image = cv2.remap(view.white, pixels[..., 0], pixels[..., 1], cv2.INTER_LINEAR)
    return image, sight.reshape(shape)


def floor_edges(views, place):
    """How much of the lower edges of the walls is there, from 0 to 1.

    A thing in the bin hides the lower edge of the wall behind it, even when it is as
    white as the floor. So this is the share for the worst wall of the worst picture. A
    picture in which a wall looks lower than face_min_px tells nothing about it: its
    upper edge would be too near to its lower one. A wall whose inner face no picture
    shows is not asked. From three phones these are two of the four walls of each bin.
    """
    least, high = 1.0, np.array([0, 0, bins.RIM - bins.FLOOR])
    for view in views:
        (pixels,), (across,), (sight,) = _edges(view, place)
        near = _distance(view, pixels[None], across[None])[0] <= SETUP["close_px"]
        upper = _pixels(view, _placed(POINTS + high, [place]))[0]
        tall = np.abs(((upper - pixels) * across).sum(axis=1)) >= SETUP["face_min_px"]
        for side in range(4):
            own = tall & sight & DEEP & (side == SIDES)
            if own.sum() >= SETUP["face_points_min"]:
                least = min(least, near[own].mean())
    return least


def why_full(views, one):
    """Why a bin does not count as empty, or an empty text.

    It is empty when every picture shows nothing but its floor, when some picture shows
    every part of the floor, and when the lower edges of the walls in sight are there.
    What stands in front of a wall or is as flat as the floor is not looked for. The bin
    has to stand in that place and in no other one as well.
    """
    seen = np.zeros((round(2000 * INNER),) * 2, bool)
    for view in views:
        image, sight = look_down(view, one.place)
        if sight.mean() < SETUP["floor_part_min"]:
            continue
        colors = image.astype(np.float32)
        floor = np.median(colors[sight], axis=0)
        if np.ptp(floor) > SETUP["floor_tint_max"] or floor.max() < SETUP["floor_min"]:
            return "its floor has another colour"
        other = (
            abs(colors - floor).max(axis=2) > SETUP["floor_change_max"] * floor.max()
        )
        other = (other & sight).astype(np.uint8)
        other = cv2.morphologyEx(other, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        if other.sum() > SETUP["floor_spot_mm2"]:
            return f"{int(other.sum())} mm2 of its floor look different"
        seen |= sight
    border = round(1000 * SETUP["beside_wall_m"])
    seen = seen[border:-border, border:-border]
    if seen.mean() < SETUP["floor_seen_min"]:
        return f"only {100 * seen.mean():.0f} % of its floor is in sight"
    if (edges := floor_edges(views, one.place)) < SETUP["face_share_min"]:
        return f"only {100 * edges:.0f} % of an edge of its floor is there"
    if one.share - one.beside < SETUP["beside_min"]:
        return "it may as well stand beside this place"
    return ""


def _hull(view, box):
    """The outline of a box in a picture."""
    pixels = blocks.in_picture(view.pose, blocks.box_corners(box))
    return cv2.convexHull(pixels.astype(np.float32))[:, 0]


def edge_offset(outline, box):
    """How many pixels an outline lies outside of the box that fits it best."""
    corners = blocks.in_picture(outline.camera, blocks.box_corners(box))
    fitted = (blocks.DIRECTIONS @ corners.T).max(axis=1)
    return np.median((outline.reach - fitted)[outline.clear])


def _boxes(view, found, sizes):
    """Every coloured outline that fits a box of this size on the table, and that box.

    found: the bins. What stands in one of them is not the box to pick.
    """
    limits = {"box": ((SETUP["box_hue"],), blocks.STRONG, blocks.FADED)}
    outlines = blocks.find_outlines(view.white, view.pose, view.hidden, limits)
    fits = []
    for outline in outlines["box"]:
        box, _, sure = blocks.fit_box([outline], sizes)
        own = [bins.turned(box[:2] - b.place[:2], -b.place[2]) for b in found]
        inside = any((abs(spot) < OUTER).all() for spot in own)
        same = abs(edge_offset(outline, box)) <= SETUP["box_edge_max_px"]
        if same and sure >= blocks.SURE and not inside:
            fits.append((outline, box))
    return fits


def find_box(views, found, tiers):
    """The coloured box that stands on the table: x, y, heading, two sides and height.

    tiers: how many boxes stand on each other. A higher top looks larger, so an outline
    of another size is not the told box. The first picture has to show exactly one.
    Every other picture in which its outline fits makes the place more exact, and no two
    of them may tell places that are far apart. One box has to fit them all as well as a
    single one. The second value is the number of these pictures and of the first. With
    three pictures or more a second one has to show it: from above a sheet of paper may
    look like the top of the box.
    """
    sizes = (*bins.stack.SIZE[:2], tiers * bins.stack.SIZE[2])
    first, *others = (_boxes(view, found, sizes) for view in views)
    if len(first) != 1:
        raise ValueError(f"{len(first)} boxes look like the one to pick")
    ((outline, box),) = first
    outlines, spots = [outline], [box[:2]]
    for fits in filter(None, others):  # in none of them if something touches the box
        nearest = min(fits, key=lambda fit: np.linalg.norm(fit[1][:2] - box[:2]))
        outlines.append(nearest[0])
        spots.append(nearest[1][:2])
    if len(views) > 2 and len(outlines) < 2:
        raise ValueError("Only one picture shows the box")
    away = (np.linalg.norm(one - other) for one, other in combinations(spots, 2))
    if max(away, default=0) > SETUP["box_apart_max_m"]:
        raise ValueError("The pictures show the box in different places")
    if len(outlines) > 1:
        box, _, sure = blocks.fit_box(outlines, sizes)
        if sure < blocks.SURE:  # in the same place, but turned in another way
            raise ValueError("The pictures do not show one and the same box")
    return box, len(outlines)


def behind(view, box):
    """The same picture without what the box may hide. It is no thing in a bin."""
    hidden = np.zeros(view.hidden.shape, np.uint8)
    cv2.fillConvexPoly(hidden, np.rint(_hull(view, box)).astype(np.int32), 1)
    wide = 2 * SETUP["box_margin_px"] + 1
    return replace(
        view, hidden=view.hidden | (cv2.dilate(hidden, np.ones((wide,) * 2)) > 0)
    )
