"""scripts/bin_shapes.py: bins that are found by their walls, without any print.

The pictures are drawn here from the sizes in the settings, without MuJoCo. So the true
places are known, and a mistake in one of the two drawings does not hide in the other.
"""

from dataclasses import replace

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT

TABLE, RIM, FLOOR = 200, 225, 210  # white on white, all of them look up
SIDES = 150, 175, 120, 190  # brightness of the walls that look ahead, left, back, right
TEAL = np.array([10, 130, 140])
BINS = [(-0.03, -0.24, 0.05), (0.19, 0.06, -0.04), (-0.02, 0.24, 0.0)]
SCALE = 4  # a drawn picture is that much larger at first, for smooth edges


@pytest.fixture(scope="module")
def shapes():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_shapes
    return bin_shapes


@pytest.fixture(scope="module")
def poses(shapes):
    """The cameras above the table, in front of the robot and on its right side."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import compare_marks as marks
    return [
        marks.hung(marks.CAMERAS["now"]),
        *(marks.aimed(phone) for phone in marks.PHONES.values()),
    ]


class Drawing:
    """A picture of bins and boxes on a plain table, in the order in which they hide."""

    def __init__(self, shapes, pose, matrix=None):
        self.shapes, self.pose, self.blocks = shapes, pose, shapes.blocks
        self.matrix = self.blocks.K if matrix is None else matrix
        size = self.blocks.HEIGHT * SCALE, self.blocks.WIDTH * SCALE, 3
        self.image = np.full(size, TABLE, np.uint8)

    def fill(self, image, points, color):
        own = np.linalg.inv(self.pose)
        seen = (np.asarray(points) @ own[:3, :3].T + own[:3, 3]) @ self.matrix.T
        pixels = (seen[:, :2] / seen[:, 2:] + 0.5) * SCALE - 0.5
        color = np.broadcast_to(color, 3).tolist()
        cv2.fillPoly(image, [np.rint(pixels).astype(np.int32)], color)

    def square(self, place, half, height):
        corners = np.array([(1, -1), (1, 1), (-1, 1), (-1, -1)]) * half
        corners = self.shapes.bins.turned(corners, place[2]) + place[:2]
        return np.column_stack((corners, [self.shapes.pick.DESK + height] * 4))

    def walls(self, image, place, half, low, high, colors, way):
        """The upright faces that look to the camera. way: -1 for the inner ones."""
        lower, upper = (self.square(place, half, z) for z in (low, high))
        for side in range(4):
            ends = [side, (side + 1) % 4]
            face = [*lower[ends], *upper[ends[::-1]]]
            out = way * (lower[ends].mean(axis=0) - np.mean(lower, axis=0))
            if (self.pose[:3, 3] - face[0]) @ out > 0:
                self.fill(image, face, colors[side if way > 0 else (side + 2) % 4])

    def bin(self, place, things=(), floor=FLOOR, slab=None):
        """things: spots on the floor, as (x, y, half a side, colour) in the bin.

        slab: the middle in the bin, half its sides and the height of a thing that is
        exactly as bright as the floor on all its sides, so only what it hides tells.
        """
        bins, outer, inner = self.shapes.bins, self.shapes.OUTER, self.shapes.INNER
        self.walls(self.image, place, outer, 0, bins.RIM, SIDES, 1)
        self.fill(self.image, self.square(place, outer, bins.RIM), RIM)
        inside, opening = self.image.copy(), np.zeros(self.image.shape[:2], np.uint8)
        self.fill(inside, self.square(place, inner, bins.FLOOR), floor)
        for x, y, half, color in things:
            spot = bins.turned(np.array([(x, y)]), place[2])[0] + place[:2]
            self.fill(inside, self.square((*spot, place[2]), half, bins.FLOOR), color)
        self.walls(inside, place, inner, bins.FLOOR, bins.RIM, SIDES, -1)
        if slab:
            middle, half, top = slab[0], np.array(slab[1]), bins.FLOOR + slab[2]
            spot = bins.turned(np.array([middle]), place[2])[0] + place[:2]
            spot = *spot, place[2]
            self.walls(inside, spot, half, bins.FLOOR, top, [floor] * 4, 1)
            self.fill(inside, self.square(spot, half, top), floor)
        self.fill(opening, self.square(place, inner, bins.RIM), 1)
        self.image[opening > 0] = inside[opening > 0]
        return self

    def box(self, place, color=TEAL, tiers=1):
        """The box of the robot, or a tower of them, that stands on the table."""
        size = np.array([*self.shapes.bins.stack.SIZE[:2], 0]) / 2
        half, high = size[:2], tiers * self.shapes.bins.stack.SIZE[2]
        colors = [color * light / 200 for light in SIDES]
        self.walls(self.image, place, half, 0, high, colors, 1)
        self.fill(self.image, self.square(place, half, high), color)
        return self

    def view(self):
        size = self.blocks.WIDTH, self.blocks.HEIGHT
        image = cv2.resize(self.image, size, interpolation=cv2.INTER_AREA)
        image = cv2.GaussianBlur(image, (0, 0), 0.7)
        nothing = np.zeros(image.shape[:2], bool)
        return self.shapes.View(image, image, self.pose, nothing)


def draw(shapes, poses, places=(), **options):
    views = []
    for pose in poses:
        drawing = Drawing(shapes, pose)
        for place in places:
            drawing.bin(place, **options)
        views.append(drawing)
    return views


def views_of(shapes, poses, places=(), **options):
    return [one.view() for one in draw(shapes, poses, places, **options)]


def fitting(found, place):
    """The bin that was found next to a true place."""
    return min(found, key=lambda one: np.linalg.norm(one.place[:2] - place[:2]))


@pytest.mark.parametrize("count", [1, 2, 3])
def test_white_bins_on_a_white_table_are_found_where_they_are(shapes, poses, count):
    views = views_of(shapes, poses[:count], BINS)
    found = shapes.find_bins(views)
    assert len(found) == len(BINS)
    for place in BINS:
        one = fitting(found, place)
        assert np.linalg.norm(one.place[:2] - place[:2]) < 0.0007
        assert one.place[2] == pytest.approx(place[2], abs=0.01)
        assert one.share > 0.8 and one.side > 0.5 and one.share - one.beside > 0.1
        assert shapes.floor_edges(views, one.place) > 0.6


def test_a_table_without_a_bin_has_none(shapes, poses):
    drawings = draw(shapes, poses)
    for drawing in drawings:  # a tower and a sheet of paper have straight edges too
        drawing.box((0.2, -0.05, 0.3), tiers=2)
        drawing.fill(drawing.image, drawing.square((0, 0.2, 0), 0.0575, 0), 245)
    assert shapes.find_bins([drawing.view() for drawing in drawings]) == []


def test_no_bin_is_looked_for_beside_the_table(shapes, poses):
    """A tile of the floor of the room may look like one."""
    beside = (-0.20, 0.0, 0.0)
    assert shapes.find_bins(views_of(shapes, poses[:1], [beside])) == []
    places = np.array([beside, *BINS, (-0.04, 0, 0), (-0.05, 0, 0)])
    assert shapes.on_table(places).tolist() == [False, True, True, True, True, False]
    # Between two of the places that are looked at a bin may stand at the very edge.
    edge, step = shapes.default_workspace().lower[0] + shapes.OUTER, 0.008
    steps = np.array([(edge - part * step, 0, 0) for part in (-0.1, 0.1, 0.9, 1.1)])
    assert shapes.on_table(steps, step).tolist() == [True, True, True, False]
    assert shapes.on_table(steps).tolist() == [True, False, False, False]


@pytest.mark.parametrize(("over", "count"), [(-0.0045, 1), (0.0045, 0), (0.007, 0)])
def test_a_bin_that_stands_out_over_the_edge_is_none(shapes, poses, over, count):
    """The search begins on the table and ends beside it. The other three edges are
    farther away than the arm reaches."""
    edge = shapes.default_workspace().lower[0] + shapes.OUTER
    views = views_of(shapes, poses[:1], [(edge - over, 0.1, 0.0)])
    assert len(shapes.find_bins(views)) == count


def test_only_a_second_picture_unmasks_a_drawing_of_a_bin(shapes, poses):
    """In one picture nothing tells a bin from a flat drawing made for that place."""
    first, second = poses[:2]
    (real,), (table,) = (
        views_of(shapes, [pose], places)
        for pose, places in ((first, BINS), (second, ()))
    )
    assert len(shapes.find_bins([real])) == 3
    assert shapes.find_bins([real, table]) == []


def test_a_wall_right_below_the_camera_need_not_be_seen(shapes, poses):
    """None of its two faces looks to the camera, so nothing can confirm that side."""
    eye = poses[0][:2, 3]
    beside = (shapes.OUTER + shapes.INNER) / 2
    for heading in (0, np.pi / 2, np.pi, -np.pi / 2):
        away = shapes.bins.turned(np.array([(beside, 0)]), heading)[0]
        place = np.array([*(eye - away), heading])
        assert shapes.over_wall(replace_pose(shapes, poses[0]), place).tolist() == [
            True,
            False,
            False,
            False,
        ]
    place = (*(eye - (0, beside)), 0.0)
    (one,) = shapes.find_bins(views_of(shapes, poses[:1], [place]))
    assert np.linalg.norm(one.place[:2] - place[:2]) < 0.001 and one.side > 0.5


def replace_pose(shapes, pose):
    empty = np.zeros((1, 1))
    return shapes.View(empty, empty, pose, empty)


def test_a_side_that_the_arm_hides_is_not_confirmed(shapes, poses):
    """It could be seen, unlike a wall right below the camera."""
    (view,) = views_of(shapes, poses[:1], BINS[1:2])
    assert shapes.confirm([view], np.array(BINS[1])).side > 0.5
    hull = shapes._pixels(view, shapes._placed(shapes.POINTS, [BINS[1]]))[0]
    side = shapes.SIDES == 1
    hidden = view.hidden.copy()
    for u, v in np.rint(hull[side]).astype(int):
        hidden[v - 4 : v + 5, u - 4 : u + 5] = True
    assert shapes.confirm([replace(view, hidden=hidden)], np.array(BINS[1])).side == 0


def test_a_bin_is_not_confused_with_its_neighbour_by_the_thickness_of_a_wall(
    shapes, poses
):
    """The two faces of a wall look alike. From 5 mm beside it must still come back."""
    views = views_of(shapes, poses[:1], BINS[1:2])
    for step in ((0.005, 0), (-0.005, 0), (0, 0.005), (0.004, -0.005)):
        start = np.add(BINS[1], (*step, 0))
        one = shapes.settle(views, start)
        assert np.linalg.norm(one.place[:2] - BINS[1][:2]) < 0.0007, step


def test_a_bin_that_fits_two_places_is_not_used(shapes, poses):
    """From above alone, one place a wall beside the true one may look even better."""
    place = np.array([0.13, 0.159, 0.047])
    for count in (1, 2):
        views = views_of(shapes, poses[:count], [place])
        (one,) = shapes.find_bins(views)
        away = np.linalg.norm(one.place[:2] - place[:2])
        if count == 1:
            assert one.share - one.beside < 0.05 and 0.003 < away < 0.006
            why = shapes.why_full(views, one)
            assert why == "it may as well stand beside this place"
        else:
            assert away < 0.001 and shapes.why_full(views, one) == ""


FULL = {  # what lies in a bin, and why it is not empty then
    "a grey spot": ({"things": [(0.02, -0.01, 0.0025, 150)]}, "of its floor look"),
    "a white spot": ({"things": [(0.02, -0.01, 0.0025, 250)]}, "of its floor look"),
    "a teal box": ({"things": [(0, 0, 0.02, TEAL)]}, "of its floor look"),
    "a yellow floor": ({"floor": (230, 200, 120)}, "its floor has another colour"),
    "a black floor": ({"floor": 60}, "its floor has another colour"),
}


@pytest.mark.parametrize("count", [1, 3])
def test_a_bin_is_empty_when_only_its_floor_is_there(shapes, poses, count):
    views = views_of(shapes, poses[:count], BINS)
    for one in shapes.find_bins(views):
        assert shapes.why_full(views, one) == ""


@pytest.mark.parametrize("name", FULL)
def test_anything_else_in_a_bin_makes_it_full(shapes, poses, name):
    options, why = FULL[name]
    views = views_of(shapes, poses[:1], BINS[1:2], **options)
    assert why in shapes.why_full(views, shapes.confirm(views, np.array(BINS[1])))


def test_the_floor_has_to_be_seen_by_one_of_the_cameras(shapes, poses):
    """What the arm hides in one picture may be visible in another one."""
    views, place = views_of(shapes, poses[:2], BINS[1:2]), np.array(BINS[1])
    one = shapes.confirm(views, place)
    assert shapes.why_full(views, one) == ""
    height = shapes.pick.DESK + shapes.bins.FLOOR
    ((u, v),) = shapes._pixels(views[0], np.array([[*place[:2], height]])).astype(int)
    hidden = views[0].hidden.copy()
    hidden[v - 15 : v + 16, u - 15 : u + 16] = True
    above, front = replace(views[0], hidden=hidden), views[1]
    assert "% of its floor is in sight" in shapes.why_full([above], one)
    assert shapes.why_full([above, front], one) == ""


@pytest.mark.parametrize("place", BINS)
def test_a_slab_as_white_as_the_floor_hides_an_edge_from_the_side(shapes, poses, place):
    """Its top is as plain as a floor. From above, the edges are there beside it."""
    views = views_of(shapes, poses[:2], [place], slab=((0, 0), 0.050, 0.012))
    (one,) = shapes.find_bins(views)
    assert np.linalg.norm(one.place[:2] - place[:2]) < 0.001
    above, front = views
    assert shapes.floor_edges([above], one.place) > 0.8
    assert shapes.floor_edges([front], one.place) < 0.1
    why = shapes.why_full(views, one)
    assert why.endswith(" % of an edge of its floor is there")


@pytest.mark.parametrize(
    ("way", "half"), [((-1, 0), (0.004, 0.050)), ((0, 1), (0.050, 0.004))]
)
def test_one_wall_does_not_outvote_the_other_one_behind_a_rod(shapes, poses, way, half):
    """From the front, two walls of a turned bin can be seen. A white rod lies along one
    of them and hides its edge."""
    place, middle = (
        np.array([0.10, 0, np.pi / 4]),
        np.multiply(way, shapes.INNER - 0.005),
    )
    for slab, seen in ((None, 1), ((middle, half, 0.012), 0)):
        front = views_of(shapes, poses[1:2], [place], slab=slab)
        assert shapes.floor_edges(front, place) == pytest.approx(seen, abs=0.2)


def test_a_wall_that_looks_low_tells_nothing_about_its_edges(shapes, poses):
    """From right above, the upper and the lower edge of a wall are one line."""
    eye = poses[0][:2, 3]
    views = views_of(shapes, poses[:1], [(*eye, 0.0)], floor=(230, 200, 120))
    blurred = [replace(v, image=cv2.GaussianBlur(v.image, (0, 0), 20)) for v in views]
    assert shapes.floor_edges(blurred, np.array([*eye, 0.0])) == 1
    aside = np.array(BINS[0])
    assert shapes.floor_edges(blurred, aside) == 0


def test_the_picture_of_another_lens_becomes_one_of_the_first(shapes, poses):
    """Every phone has its own angle of view, and all are compared together."""
    blocks = shapes.blocks
    matrix = blocks.K.copy()
    matrix[[0, 1], [0, 1]] *= 1.15
    other = Drawing(shapes, poses[1], matrix).bin(BINS[1])
    same = Drawing(shapes, poses[1]).bin(BINS[1])
    turned = shapes.same_lens(other.view().image, matrix)
    # What lies outside of the narrower picture was not seen. There is no edge at its
    # end, and nobody may take that part for a part of the table.
    beyond = shapes.beyond(matrix)
    off = abs(turned.astype(int) - same.view().image)[~beyond]
    assert np.percentile(off, 99) <= 6 and off.mean() < 0.5
    assert beyond[30].all() and beyond[:, 40].all() and not beyond[40:-40, 60:-60].any()
    assert turned[beyond].min() > 100
    assert not shapes.beyond(blocks.K).any()
    assert shapes.same_lens(turned, blocks.K).shape == turned.shape


BOX = np.array([0.20, -0.10, 0.4])


@pytest.mark.parametrize("tiers", [1, 2])
@pytest.mark.parametrize("count", [1, 2, 3])
def test_the_box_is_found_in_every_picture(shapes, poses, count, tiers):
    drawings = draw(shapes, poses[:count], BINS)
    views = [one.box(BOX, tiers=tiers).view() for one in drawings]
    found = shapes.find_bins(views)
    box, pictures = shapes.find_box(views, found, tiers)
    assert pictures == count
    assert np.linalg.norm(box[:2] - BOX[:2]) < 0.0007
    assert np.rad2deg(abs(box[2] - BOX[2])) % 180 == pytest.approx(0, abs=1)
    with pytest.raises(ValueError, match=r"^0 boxes look like the one to pick$"):
        shapes.find_box(views, found, 3 - tiers)  # its top is higher or lower


def test_a_box_in_a_bin_and_a_second_one_are_told_apart(shapes, poses):
    views = [one.box(BINS[1]).view() for one in draw(shapes, poses[:1], BINS)]
    found = shapes.find_bins(views)
    with pytest.raises(ValueError, match=r"^0 boxes"):
        shapes.find_box(views, found, 1)
    two = [
        one.box(BOX).box(np.add(BOX, (0, 0.13, 0))).view()
        for one in draw(shapes, poses[:1], BINS[:1])
    ]
    with pytest.raises(ValueError, match=r"^2 boxes"):
        shapes.find_box(two, shapes.find_bins(two), 1)


def test_a_picture_in_which_something_touches_the_box_is_not_asked(shapes, poses):
    """From the side a box may stand before another one, which changes its outline."""
    first, second = (one.box(BOX) for one in draw(shapes, poses[:2]))
    second.box(np.add(BOX, (0.045, 0.01, 0)))
    box, pictures = shapes.find_box([first.view(), second.view()], [], 1)
    assert pictures == 1 and np.linalg.norm(box[:2] - BOX[:2]) < 0.0007


def test_one_picture_of_three_is_not_enough_for_a_box(shapes, poses):
    """With two of them nobody can say which one is right, so the first one decides."""
    bare = [Drawing(shapes, pose).view() for pose in poses]
    seen = [Drawing(shapes, pose).box(BOX).view() for pose in poses]
    assert shapes.find_box([seen[0], bare[1]], [], 1)[1] == 1
    for views in ([*seen[:2], bare[2]], [seen[0], bare[1], seen[2]]):
        assert shapes.find_box(views, [], 1)[1] == 2
    with pytest.raises(ValueError, match="Only one picture shows the box"):
        shapes.find_box([seen[0], *bare[1:]], [], 1)


def test_pictures_that_show_the_box_in_two_places_stop_the_robot(shapes, poses):
    """Somebody moved a camera or the box between the pictures."""
    first = Drawing(shapes, poses[0]).box(BOX).view()
    for far in (0.005, 0.020, 0.080):
        second = Drawing(shapes, poses[1]).box(np.add(BOX, (far, 0, 0))).view()
        with pytest.raises(ValueError, match="show the box in different places"):
            shapes.find_box([first, second], [], 1)


@pytest.mark.parametrize("turn", [90, 45, 15])
def test_pictures_that_show_the_box_turned_in_two_ways_stop_the_robot(
    shapes, poses, turn
):
    """Its middle stays where it is, so the places alone tell nothing."""
    first = Drawing(shapes, poses[0]).box(BOX).view()
    second = Drawing(shapes, poses[1]).box(np.add(BOX, (0, 0, np.deg2rad(turn))))
    second = second.view()
    boxes = [shapes.find_box([view], [], 1)[0] for view in (first, second)]
    assert np.linalg.norm(boxes[0][:2] - boxes[1][:2]) < 0.001
    with pytest.raises(ValueError, match="do not show one and the same box"):
        shapes.find_box([first, second], [], 1)


@pytest.mark.parametrize(("away", "stops"), [(0.0012, False), (0.0022, True)])
def test_no_two_pictures_may_show_the_box_far_apart(shapes, poses, away, stops):
    """Each of them is near to the first picture, but on another side of it."""
    views = [
        Drawing(shapes, pose).box(np.add(BOX, (step * away, 0, 0))).view()
        for pose, step in zip(poses, (0, 1, -1), strict=True)
    ]
    for others in (views[1:2], views[2:]):  # so every pair with the first one is fine
        assert shapes.find_box([views[0], *others], [], 1)[1] == 2
    if stops:
        with pytest.raises(ValueError, match="show the box in different places"):
            shapes.find_box(views, [], 1)
    else:
        assert shapes.find_box(views, [], 1)[1] == 3


def test_what_the_box_hides_is_no_thing_in_a_bin(shapes, poses):
    """From the side a tower may stand before a bin."""
    place, tower = np.array([0.02, 0.20, 0.0]), np.array([0.12, -0.02, 0.2])
    (drawing,) = draw(shapes, poses[2:], [place])
    view = drawing.box(tower, tiers=2).view()
    box = np.array([*tower, *shapes.bins.stack.SIZE[:2], 2 * shapes.bins.stack.SIZE[2]])
    clear = shapes.behind(view, box)
    assert (clear.hidden & ~view.hidden).sum() > 500
    top = np.array([[*tower[:2], shapes.pick.DESK + 0.08]])
    ((u, v),) = shapes._pixels(view, top).astype(int)
    assert clear.hidden[v, u] and not view.hidden[v, u]
    np.testing.assert_array_equal(clear.image, view.image)
