"""scripts/check_camera.py: what either look takes for a block by mistake counts, once.

The first look uses the colour limits of the robot. If it finds nothing within 5 mm of
the true place, a second look uses limits around the colour there. OpenCV draws the
photo here, so these tests need no graphics context.
"""

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT

FINE = 4  # draw this many times larger, then shrink, so that the edges are soft


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import check_camera

    return check_camera


@pytest.fixture
def look(check):
    """Take a photo and let the script check it."""
    from find_blocks import rigid

    camera = rigid(np.diag([1.0, -1.0, -1.0]), [0, 0, check.DESK_TOP + 0.7])
    size = check.WIDTH, check.HEIGHT
    lens = check.Lens(size, check.K, np.zeros(4), 0, 0, used=20, cover=90)
    return lambda *scene: check.check_photo(take_photo(check, camera, *scene), lens)


def color(hue):
    return cv2.cvtColor(np.uint8([[[hue, 200, 200]]]), cv2.COLOR_HSV2RGB)[0, 0].tolist()


def take_photo(check, camera, green, others, moved=0):
    """The page with its blocks from straight above. The green block gets another hue.

    Others are things of the same size: their hue, and how far from its place in x and
    y, mm. The block itself can stand beside its place too, moved in x, mm.
    """

    def pixels(points):
        points = np.asarray(points, float)
        return (check.in_picture(camera, points) + 0.5) * FINE - 0.5

    page, (x, y) = check.blocks_page(), check.PAGE / 2000
    height, width = page.shape[:2]
    ends = np.array([[0, 0], [width, 0], [width, height], [0, height]]) - 0.5
    spots = [[-x, y], [x, y], [x, -y], [-x, -y]]
    spots = pixels(np.c_[spots, np.full(4, check.DESK_TOP)])
    warp = cv2.getPerspectiveTransform(np.float32(ends), np.float32(spots))
    size = np.array([check.WIDTH, check.HEIGHT])
    desk = (150, 120, 90)
    photo = cv2.warpPerspective(page, warp, size * FINE, borderValue=desk)
    target = check.true_box("green")
    boxes = [(check.true_box(name), check.INK[name]) for name in ("red", "blue")]
    for hue, x, y in [(green, moved, 0), *others]:
        place = [target[0] + x / 1000, target[1] + y / 1000]
        boxes.append(([*place, *target[2:]], color(hue)))
    for box, paint in boxes:
        hull = cv2.convexHull(np.round(pixels(check.box_corners(box))).astype(np.int32))
        cv2.fillConvexPoly(photo, hull, paint, cv2.LINE_AA)
    return cv2.resize(photo, size, interpolation=cv2.INTER_AREA)


# The robot takes the hues 45 to 80 for green. The second look takes hue +-9.
@pytest.mark.parametrize(
    ("green", "others", "wrong"),
    [
        (36, [], 0),  # that only the second look finds a block is no mistake
        (36, [(60, 0, -72)], 1),  # only the first look takes it for the block
        (36, [(60, -38, 18)], 1),  # so near that their short sides are 7 mm apart
        (36, [(60, -36, 16)], 1),  # and so near that it could be the block itself
        (40, [(47, 0, -72)], 1),  # both looks do, and it is still one thing
        (36, [(60, 0, -72), (40, 0, 72)], 2),  # one thing in each look
    ],
)
def test_mistakes_of_both_looks_count_once(check, look, green, others, wrong):
    result = look(green, others)
    assert result.tuned == {"green"}  # the first look misses the block itself
    assert max(result.gaps.values()) < 1000 * check.MAX_ERROR
    assert result.wrong == wrong
    line = check.sum_up([result])
    assert line["found"] == "3 of 3" and line["wrong"] == str(wrong)
    assert line["result"] == ("FAIL" if wrong else "PASS")


def test_no_second_look_when_the_robot_finds_the_block(check, look):
    """Only the second look would take the other thing for it. The robot never does."""
    result = look(47, [(40, 0, 72)])
    assert result.gaps["green"] < 1000 * check.MAX_ERROR and not result.tuned
    assert result.wrong == 0 and check.sum_up([result])["result"] == "PASS"


@pytest.mark.parametrize(
    ("green", "others", "wrong"),
    [
        (60, [], 0),
        (60, [(75, 0, -72)], 1),  # only the first look sees it
        (48, [(41, 0, -72)], 1),  # only the second look does
    ],
)
def test_a_block_beside_its_place_is_still_the_block(check, look, green, others, wrong):
    """The limits of the robot find it, so the robot would grip 8 mm off."""
    result = look(green, others, 8)
    assert result.gaps["green"] == pytest.approx(8, abs=0.5) and not result.tuned
    assert result.wrong == wrong
    assert check.sum_up([result])["result"] == "FAIL"
