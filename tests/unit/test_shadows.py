"""R6 of docs/spec/perception.md: the light on the floor of a bin that is empty.

Nothing is drawn here. The brightness is made up from the shape of a bin and from where
the light comes from. tests/integration/test_perception.py looks at photographs.
"""

from functools import cache

import numpy as np
import pytest

from robo_cleaner.perception import bins

SIDE = round(1000 * 2 * bins.INNER)  # millimetres
LINE = (np.arange(SIDE) + 0.5) / 1000 - bins.INNER
FLOOR = np.stack(np.meshgrid(LINE, LINE, indexing="ij"), axis=-1)
DEEP = bins.RIM - bins.FLOOR
INSIDE = (abs(FLOOR) < bins.INNER - 0.005).all(axis=2)  # the edge of a wall is blurred
# How far the light goes to the side for every metre that it goes up
SLOPES = [(0.4, 0), (-0.4, 0), (0, 0.6), (0.3, -0.3), (-0.6, 0.2), (0.8, 0.8)]


def dark_floor(slope):
    """Where the walls keep the light off the floor. Traced from every place upwards."""
    dark = np.zeros((SIDE, SIDE), bool)
    for height in np.linspace(0, DEEP, 26):  # millimetre by millimetre
        dark |= (abs(FLOOR + height * np.array(slope)) > bins.INNER).any(axis=2)
    return dark


@cache
def lit(slope, left=0.75, wide=0.0):
    """The brightness of an empty floor, and of the desk around the bin with what is in
    sight there.

    left: of the light where the walls hide all of the lamp. wide: half its width, as a
    slope. A bulb has none.
    """
    many = [np.add(slope, (a * wide, b * wide)) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    around = np.mean([bins.behind(bins.AROUND, one) for one in many], axis=0)
    around = 1 - (1 - left) * around
    floor = np.mean([dark_floor(one) for one in many], axis=0)
    return 1 - (1 - left) * floor, (around, around > 0)


def told(floor, desk):
    return bins.shadow(floor, INSIDE, desk)


def color(gray):
    return np.repeat(200 * gray[..., None], 3, axis=2).astype(np.float32)


def looks_empty(floor, desk):
    left = bins.left_over(color(floor), INSIDE, desk)
    return left <= bins.BINS["floor_spot_mm2"]


def in_sight(slope):
    """What a slope changes on the part of the floor that is looked at."""
    hidden = bins.BINS["beside_wall_m"] / DEEP
    return np.sign(slope) * np.maximum(np.abs(slope) - hidden, 0)


@pytest.mark.parametrize("wide", [0.0, 0.15])
def test_a_lamp_beside_the_bin_is_told_from_its_two_shadows(wide):
    """Wherever it hangs. A shadow of 2 mm may be too narrow."""
    rng = np.random.default_rng(3)
    for slope in map(tuple, rng.uniform(-1.0, 1.0, (24, 2))):
        found, seen = told(*lit(slope, wide=wide)), in_sight(slope)
        if len(found):
            off = np.abs([in_sight(one) - seen for one in found]).max(axis=1)
            assert off.min() < 0.13, slope
        else:
            assert np.abs(seen).max() * DEEP < 0.002, slope


@pytest.mark.parametrize("wide", [0.0, 0.08, 0.15, 0.25])
@pytest.mark.parametrize("slope", SLOPES)
def test_the_shadow_of_the_walls_is_no_thing(slope, wide):
    """Of a bulb, and of flat lamps of up to 80 cm. The code expects one of 50 cm."""
    floor, desk = lit(slope, wide=wide)
    assert looks_empty(floor, desk)
    broad = np.abs(slope).max() * DEEP - 0.005 > 0.003  # of what is in sight of it
    if wide < 0.1 and broad:  # its sharp end looks like a thing without that rule
        assert bins.things(color(floor), INSIDE) > bins.BINS["floor_spot_mm2"]


@pytest.mark.parametrize("wide", [0.0, 0.15])
@pytest.mark.parametrize("slope", SLOPES)
def test_a_thing_along_a_wall_throws_no_shadow_on_the_desk(slope, wide):
    """It may look just like the shadow of the wall. The desk tells the difference."""
    floor, _ = lit(slope, wide=wide)
    _, even = lit((0, 0))
    assert not len(told(floor, even))
    _, behind_the_wrong_walls = lit((-slope[0], -slope[1]), wide=wide)
    assert not len(told(floor, behind_the_wrong_walls))


def test_a_shadow_that_nobody_sees_on_the_desk_is_not_believed():
    slope, wide = np.array((0.4, 0)), np.array((bins.BINS["shadow_wide"], 0))
    floor, (around, _) = lit((0.4, 0))
    seen = ~bins.behind(bins.AROUND, slope) & ~bins.behind(bins.AROUND, slope + wide)
    assert not len(told(floor, (around, seen)))


def test_the_end_of_a_shadow_tells_how_dark_the_rest_is():
    """Phone and lamp are on the same side of the bin. So the wall hides most of its own
    shadow, on the desk as well as on the floor."""
    floor, (around, _) = lit((0.3, 0), 0.6, wide=0.15)
    beyond = bins.behind(bins.AROUND, np.array((0.25, 0)))
    sight = INSIDE & (FLOOR[..., 0] < bins.INNER - 0.0065)
    assert floor[sight].min() > 0.7  # nowhere is it as dark as below the wall
    left = bins.left_over(color(floor), sight, (around, ~beyond))
    assert left <= bins.BINS["floor_spot_mm2"]


def test_light_from_right_above_leaves_no_shadow():
    assert not bins.behind(bins.AROUND, np.zeros(2)).any()
    assert not dark_floor((0, 0)).any()
    assert not len(told(*lit((0, 0))))


@pytest.mark.parametrize("slope", [(0.4, 0), (0, -0.7)])
def test_the_desk_is_dark_behind_the_wall_that_faces_away_from_the_lamp(slope):
    """Light that goes up to one side comes over the wall there, and the bin keeps it
    off the desk on the other side, as far as its height allows."""
    way = np.array(slope) / np.linalg.norm(slope)
    long = bins.RIM * np.linalg.norm(slope)
    for far in np.arange(0.002, long + 0.02, 0.004):
        place = (-way * (bins.OUTER + far))[None]
        assert bins.behind(place, np.array(slope))[0] == (far < long)
        assert not bins.behind(-place, np.array(slope))[0]


def light_from_one_side():
    """A lamp that is nearer on one side, and a phone that keeps some light away."""
    x, y = np.moveaxis(FLOOR / bins.INNER, 2, 0)
    return 200 * (1 + 0.06 * x - 0.03 * y - 0.05 * (x - 0.3) ** 2)


def test_brightness_that_changes_slowly_belongs_to_the_light():
    image = np.repeat(light_from_one_side()[..., None], 3, axis=2)
    low, high = bins.as_empty(image, INSIDE)
    np.testing.assert_array_equal(low, high)
    assert abs(low - image)[INSIDE].max() < 0.01 * 200


@pytest.mark.parametrize("bright", [0.6, 0.85, 1.15])
@pytest.mark.parametrize("half_mm", [(20, 20), (45, 4), (50, 35)])
def test_a_thing_does_not_become_a_part_of_the_light(half_mm, bright):
    light = light_from_one_side()
    x, y = np.moveaxis(1000 * FLOOR, 2, 0)
    thing = (abs(x - 5) < half_mm[0]) & (abs(y + 8) < half_mm[1]) & INSIDE
    image = np.repeat(np.where(thing, bright, 1) * light, 3).reshape(SIDE, SIDE, 3)
    low, high = bins.as_empty(image, INSIDE)
    other = np.maximum(low - image, image - high).max(axis=2)
    other = other > bins.BINS["floor_change_max"] * 200
    if thing.sum() < INSIDE.sum() / 2:  # else the floor may be what looks different
        assert other[thing].all() and not other[INSIDE & ~thing].any()
    assert other[INSIDE].sum() > bins.BINS["floor_spot_mm2"]


@pytest.mark.parametrize("slope", SLOPES)
def test_a_black_pen_in_the_shadow_of_a_wall_is_darker_than_the_shadow(slope):
    """The light of the room gets everywhere, but nothing makes a black thing bright."""
    floor, desk = lit(slope, 0.5, wide=0.15)
    assert looks_empty(floor, desk)
    axis = np.abs(slope).argmax()  # it lies along the wall that is nearer to the lamp
    pen = bins.INNER - np.sign(slope[axis]) * FLOOR[..., axis] < 0.012
    assert not looks_empty(np.where(pen, 0.15, floor), desk)


@pytest.mark.parametrize(("wide_mm", "counts"), [(30, False), (15, False), (4, True)])
def test_a_shadow_that_ends_softly_comes_from_far_above(wide_mm, counts):
    """The arm and the phone keep some light of the lamp away. A thing on the floor has
    a sharp outline."""
    x = 1000 * FLOOR[..., 0]
    floor = 1 - 0.4 * np.clip(x / wide_mm + 0.5, 0, 1)
    seen = bins.things(color(floor), INSIDE)
    assert (seen > bins.BINS["floor_spot_mm2"]) == counts


@pytest.mark.parametrize(
    ("wide_mm", "from_wall_mm", "bright", "counts"),
    [
        (2, 5, 0.6, False),
        (2, 5, 0.2, True),  # the rest of a black pen
        (3, 5, 0.6, True),
        (2, 30, 0.6, True),
    ],
)
def test_where_the_wall_meets_the_floor_there_may_be_a_narrow_line(
    wide_mm, from_wall_mm, bright, counts
):
    """5 mm beside a wall are not looked at. The robot may be wrong by some of them."""
    x = 1000 * (bins.INNER - FLOOR[..., 0])
    line = (x > from_wall_mm) & (x < from_wall_mm + wide_mm)
    seen = bins.things(color(np.where(line, bright, 1.0)), INSIDE)
    assert (seen > bins.BINS["floor_spot_mm2"]) == counts
