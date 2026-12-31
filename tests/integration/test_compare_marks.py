"""docs/fewer_marks.md: a study of the released robot, which a bad reference stops."""

import csv
import os
import sys

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT

render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
SEED = 1003  # all three bins are empty
FULL = 1008  # every bin already holds a box
STEEP = 1235  # so do they here, and the outline of the tower also fits one box


@pytest.fixture(scope="module")
def marks():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import compare_marks
    return compare_marks


@pytest.fixture
def paint(marks, monkeypatch):
    """Give the things that already lie in the bins another colour and height."""

    def boxes(brightness, high):
        arrange = marks.bin_layout.arrange
        floor = marks.pick.DESK + marks.bins.FLOOR

        def arrange_and_paint(model, layout):
            arrange(model, layout)
            for number in layout.occupied:
                box = model.geom(f"stored_{number}")
                box.rgba[:3], box.size[2] = brightness, high / 2
                place = model.joint(f"stored_{number}_free").qposadr[0]
                for pose in (model.qpos0, *model.key_qpos):
                    pose[place + 2] = floor + high / 2

        monkeypatch.setattr(marks.bin_layout, "arrange", arrange_and_paint)

    return boxes


def errors(row):
    """Of the box and of every empty bin in a line of the table, in mm."""
    return [float(row["box_mm"]), *map(float, row["bins_mm"].split())]


def look(marks, seed, change=None, condition="camera", tower=True):
    """What the program that is active now makes of one layout: picture, observation."""
    bins, layout = marks.bins, marks.bin_layout.draw(seed, condition)
    model = bins.build(marks.TAG, bins.BIN_IDS, tower, False, layout.occupied)
    marks.bin_layout.arrange(model, layout)
    if change:
        change(model)
    data = bins.start(model)
    with marks.mj.Renderer(model, marks.pick.HEIGHT, marks.pick.WIDTH) as renderer:
        image = marks.bin_capture.read(renderer, data, "test", 1).copy()
    return image, bins.sense(image, marks.TAG, bins.BIN_IDS, tower)


@render
def test_with_the_present_marks_and_camera_it_sees_what_the_robot_sees(marks):
    picture, seen = look(marks, SEED)
    with marks.Study("now", "now").running():
        own_picture, own = look(marks, SEED)
    np.testing.assert_array_equal(own_picture, picture)
    np.testing.assert_array_equal(own.spot, seen.spot)
    assert own.yaw == seen.yaw and own.empty == seen.empty == (6, 7, 8)
    for number in seen.bins:
        np.testing.assert_array_equal(own.bins[number], seen.bins[number])


SHOWN = {  # numbers that can be read, and floors with a pattern
    ("joined", "now"): ({1, 2, 3, 4, 5, 6, 7, 8}, 3),
    ("sheet", "now"): ({1, 2, 3, 4}, 3),
    ("large", "now"): ({9}, 3),
    ("diagonal", "now"): ({1, 3}, 3),
    ("sheet_only", "s8_here"): ({1, 2, 3, 4}, 0),
    ("once", "now"): (set(), 3),
}


@render
@pytest.mark.parametrize(("name", "camera"), SHOWN)
def test_the_picture_shows_only_the_marks_of_its_set(marks, name, camera):
    """Otherwise the study would praise a set for marks that should be away."""
    with marks.Study(name, camera, trust=True).running() as study:
        picture, seen = look(marks, SEED)
        read = marks.blocks.find_markers(picture, marks.WORDS)
        gray = cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY)
        pose = study.pose_from(picture)
        floors = marks.find_patterns(gray, pose)
        middle = np.array([[*marks.SETUP["reference_m"], marks.pick.DESK]])
        ((x, y),) = np.rint(marks.blocks.in_picture(pose, middle)).astype(int)
    assert (read.keys(), len(floors)) == SHOWN[name, camera]
    assert len(seen.empty) == 3  # it finds them all the same
    if name != "large":  # between the four marks is the page, or else the table
        red, _, blue = picture[y, x].astype(int)
        assert (red - blue < 10) == (name in ("joined", "sheet", "sheet_only"))


@render
@pytest.mark.parametrize("table", ["wood", "white"])
def test_the_released_program_reads_the_marks_on_one_sheet(marks, table, monkeypatch):
    """It is told where the marks 1 to 4 are, and nothing else. No true place helps."""

    def forbidden(*args):
        pytest.fail("The released program does not need this")

    for name in ("plan", "bin_at", "calibrate"):
        monkeypatch.setattr(marks.Study, name, forbidden)
    monkeypatch.setattr(marks, "Look", forbidden)
    told = [[0.325, 0.112], [0.465, 0.112], [0.465, -0.112], [0.325, -0.112]]
    study = marks.Study("joined", table=table, photo=True)
    with study.running():
        np.testing.assert_allclose(marks.pick.TASK["desk_xy_m"], told)
    row = marks.compare(study, SEED, "camera")
    assert (row["table"], row["reason"], row["unread"]) == (table, "", "")
    assert row["found"] == 3 and max(errors(row)) < 1.5


def test_a_photo_is_soft_and_noisy_and_the_same_every_time(marks):
    """As the camera of scripts/find_blocks.py, so its measurements stay comparable."""
    picture = np.full((60, 80, 3), 128, np.uint8)
    picture[:, 40:] = 40
    photo = marks.as_photo(picture)
    np.testing.assert_array_equal(photo, marks.as_photo(picture))
    assert np.std(photo[:, :30].astype(float)) == pytest.approx(2, abs=0.2)
    middle = photo.astype(float).mean(axis=(0, 2))  # of every column
    assert middle[38] < 127 and 40 < middle[40] < 84 < middle[39] < 128
    assert marks.Study("sheet").shown(picture) is picture  # only on request
    np.testing.assert_array_equal(marks.Study("now", photo=True).shown(picture), photo)


def released(marks):
    """Everything that a study may exchange while it runs."""
    names = {
        marks.bins: ("build", "sense", "plan", "run", "BIN_IDS"),
        marks.bin_layout: ("draw", "arrange"),
        marks.blocks: ("WIDTH", "HEIGHT", "FOVY", "K"),
        marks.bin_capture: ("WIDTH", "HEIGHT", "K", "read"),
        marks.bin_errors: ("WIDTH", "HEIGHT", "K", "prepare"),
        marks.pick: ("WIDTH", "HEIGHT", "load_spec"),
    }
    own = {(m.__name__, n): getattr(m, n) for m in names for n in names[m]}
    own |= {("settings", "desk_xy_m"): marks.pick.TASK["desk_xy_m"]}
    finger = "smudge_px", "smudge_blur_px"
    return own | {("settings", n): marks.bin_errors.SETUP[n] for n in finger}


EASY = {("multi_bin", "run"), ("multi_bin", "BIN_IDS")}  # for less than the whole task


@pytest.mark.parametrize("name", ["sheet", "joined", "sheet_only"])
def test_after_a_run_that_broke_off_everything_is_as_released(marks, name):
    before, matrix = released(marks), marks.blocks.K.copy()
    many = {"level": 1, "phones": 3} if name == "sheet_only" else {}
    study = marks.Study(name, "near", **many)
    with pytest.raises(RuntimeError, match="broke off"), study.running():
        inside = released(marks)
        marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
        assert marks.pick.load_spec is before["pick_place", "load_spec"]
        raise RuntimeError("broke off")
    exchanged = {name for name in before if inside[name] is not before[name]}
    kept = {("pick_place", "load_spec")}
    if name == "joined":  # its marks tell which bin is which
        kept.add(("multi_bin", "plan"))
    else:  # only the released sense() has to be told where the marks are
        kept.add(("settings", "desk_xy_m"))
    if not many:
        kept |= EASY | {("bin_capture", "read")}
    assert exchanged == before.keys() - kept
    after = released(marks)
    assert all(after[name] is before[name] for name in before)
    np.testing.assert_array_equal(marks.blocks.K, matrix)
    np.testing.assert_array_equal(matrix, marks.blocks.intrinsics())


@render
@pytest.mark.parametrize(
    "pair", [("sheet", "near"), ("diagonal", "s8"), ("now", "s8_here")]
)
def test_another_lens_and_picture_give_the_right_places(marks, pair):
    """A camera matrix that does not belong to the lens gives wrong places, no error."""
    row = marks.compare(marks.Study(*pair), SEED, "camera")
    assert (row["reason"], row["unread"], row["found"]) == ("", "", 3)
    assert row["camera_mm"] < 3 and row["camera_deg"] < 0.3
    assert len(errors(row)) == 4 and max(errors(row)) < 1


@render
def test_an_error_is_made_for_the_lens_that_is_there(marks, monkeypatch):
    """Made before the lens is exchanged, it would fit the picture of 640 x 480."""
    made, errors_, prepare = [], marks.bin_errors, marks.bin_errors.prepare

    def record(*args):
        finger = *errors_.SETUP["smudge_px"], errors_.SETUP["smudge_blur_px"]
        made.append((errors_.WIDTH, errors_.HEIGHT, errors_.K[0, 0], *finger))
        return prepare(*args)

    monkeypatch.setattr(errors_, "prepare", record)
    study = marks.Study("sheet", "near")
    for row in (
        marks.compare(study, FULL, "camera", ("smudge", 1)),
        marks.episode(study, FULL, "camera", ("smudge", 1)),
    ):
        assert (row["error"], row["reason"]) in (
            ("smudge 1", ""),
            ("smudge 1", "No empty bin"),
        )
    focal = 360 / np.tan(np.deg2rad(53 / 2))
    assert len(made) == 2 and made[0] == made[1]
    assert made[0] == pytest.approx((960, 720, focal, 450, 225, 135, 2.4))


@render
@pytest.mark.parametrize("name", ["now", "diagonal", "joined", "sheet", "once"])
def test_an_arm_beside_its_place_shifts_all_that_it_sees(marks, name):
    """--error base moves the reference that is there, not marks that nobody sees."""
    study = marks.Study(name, trust=True)
    row = marks.compare(study, SEED, "layout", ("base", 0.02))
    assert errors(row) == pytest.approx([20] * 4, abs=1)
    row = marks.compare(study, SEED, "layout")  # the next run has no such error
    assert max(errors(row)) < 2


@pytest.mark.parametrize("camera", ["crown", "turned", "s8"])
def test_a_sheet_that_does_not_fit_into_the_picture_is_refused(marks, camera):
    with pytest.raises(ValueError, match="does not fit"):
        marks.Study("sheet", camera)


@pytest.mark.parametrize("camera", ["now", "s8_here"])
def test_the_edge_of_the_picture_is_that_of_this_camera(marks, camera):
    """It looks straight down on a point 120 mm ahead. The sheet ends at 490 mm."""
    study = marks.Study("sheet_only", camera, table="white")
    (width, height), half = study.camera["size_px"], study.camera["fovy_deg"] / 2
    meter = height / 2 / (0.650 * np.tan(np.deg2rad(half)))  # in pixels
    assert study.border() == pytest.approx(width / 2 - 0.370 * meter, abs=1)


def test_the_folded_arm_hides_floors_from_above_the_shoulder_only(marks, monkeypatch):
    """No picture, only lines of sight. A low camera far in front meets the walls."""
    monkeypatch.setitem(marks.SETUP, "hidden_ahead_m", [0.0388, 0.12, 0.6])
    monkeypatch.setitem(marks.SETUP, "hidden_above_m", [0.3, 0.65])
    hidden = {
        (row["ahead_m"], row["above_m"]): (row["by_arm"], row["by_wall"])
        for row in marks.hidden_cells(range(1000, 1004))
        if row["wrist_deg"] == 90
    }
    arm, wall = hidden[0.0388, 0.65]
    assert arm > 0 and wall == 0
    assert hidden[0.12, 0.65] == (0, 0)  # the present place
    assert hidden[0.6, 0.3][1] == 4


def test_a_cell_is_hidden_when_a_part_of_it_is(marks, monkeypatch):
    """The arm covers the middle of no cell in this layout, but the side of one."""
    monkeypatch.setitem(marks.SETUP, "hidden_ahead_m", [0.0388])
    monkeypatch.setitem(marks.SETUP, "hidden_above_m", [0.65])
    assert marks.hidden_cells([1017])[-1]["by_arm"] == 1
    monkeypatch.setitem(marks.SETUP, "cell_beside_m", 0)
    assert marks.hidden_cells([1017])[-1]["by_arm"] == 0


def test_the_floors_are_counted_from_where_a_knock_moves_the_camera(marks, monkeypatch):
    """C-02 moves it by up to 10 mm. Here it hangs far lower, which nobody misses."""
    monkeypatch.setitem(marks.SETUP, "hidden_ahead_m", [0.12])
    monkeypatch.setitem(marks.SETUP, "hidden_above_m", [0.65])
    draw = marks.bin_layout.draw
    walls = []
    for lower in (0, 0.45):
        camera = (0.0, 0.0, -lower, 0.0, 0.0, 0.0)
        monkeypatch.setattr(
            marks.bin_layout,
            "draw",
            lambda *args, camera=camera: marks.replace(draw(*args), camera=camera),
        )
        walls.append(marks.hidden_cells([1000])[-1]["by_wall"])
    assert walls == [0, 1]


FAULTS = {  # of a reference: what the robot says instead of a wrong grasp
    ("joined", "corner", 0.02): "Missing marker IDs",
    ("joined", "smudge", 8): "Missing marker IDs",
    ("joined", "turned", 180): "Rim marker is not aligned",
    ("sheet", "corner", 0.02): "Reference not read",
    ("sheet", "smudge", 8): "Reference not read",
    ("sheet", "turned", 1): "Reference in a wrong place or size",
    ("sheet", "turned", 180): "Reference or camera in a wrong place",
    ("sheet", "shrunk", 0.03): "Reference in a wrong place or size",
    ("large", "shrunk", 2 / 3): "Reference or camera in a wrong place",  # the 50 mm one
}


@render
@pytest.mark.parametrize("fault", FAULTS, ids=lambda fault: " ".join(map(str, fault)))
def test_a_bad_reference_stops_the_robot_before_it_moves(marks, fault, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("It moves with a bad reference")

    monkeypatch.setattr(marks.bins, "trial", forbidden)
    layout = marks.bin_layout.draw(SEED, "camera")
    study = marks.Study(fault[0], "now", fault[1:])
    with study.running(), pytest.raises(ValueError, match=f"^{FAULTS[fault]}"):
        marks.bins.run(
            tower=True, arrange=lambda m: marks.bin_layout.arrange(m, layout)
        )


@render
@pytest.mark.parametrize(
    ("fault", "least"), [(("turned", 1), 4), (("shrunk", 0.01), 2.5)]
)
def test_the_released_program_believes_a_sheet_that_lies_wrong(marks, fault, least):
    """It has no check for that, so docs/fewer_marks.md asks for a ruler."""
    row = marks.compare(marks.Study("joined", "now", fault), SEED, "camera")
    assert row["reason"] == "" and max(errors(row)) > least


@render
def test_calibrated_once_it_stops_when_somebody_touched_the_camera(marks):
    """Nothing lies on the table any more, but its edges are still there."""
    with marks.Study("once").running():
        assert len(look(marks, SEED, condition="layout")[1].empty) == 3
        with pytest.raises(ValueError, match=r"^Camera moved: table edge"):
            look(marks, SEED, condition="camera")


@render
def test_calibrated_once_it_needs_an_edge_of_the_table_in_every_picture(
    marks, monkeypatch
):
    """On a floor as bright as the table nothing would tell that the camera moved."""
    seen = iter([0.0, None])  # in the first picture, and when the reference is gone
    monkeypatch.setattr(marks, "table_off", lambda view: next(seen))
    why = pytest.raises(ValueError, match=r"^No edge of the table in sight")
    with marks.Study("once").running(), why:
        look(marks, SEED, condition="camera")


@render
@pytest.mark.parametrize(
    ("beside", "reason", "unread"),
    [
        (0.3, "Reference not read: [1, 2]", "1 2"),  # they are out of the picture
        (0.04, "Reference or camera in a wrong place: ", ""),
    ],
)
def test_a_bad_first_picture_is_a_line_of_the_table(marks, beside, reason, unread):
    """It is taken before the episode begins. Other seeds must follow all the same."""
    study = marks.Study("once", "now", ("moved", beside), trust=True)
    row = marks.compare(study, SEED, "layout")
    assert row["reason"].startswith(reason) and row["unread"] == unread
    if unread:
        assert {row[key] for key in ("camera_mm", "box_mm", "bins_mm")} == {""}
    else:  # a table of pictures goes on, to see how far off the answers would be
        assert errors(row) == pytest.approx([40] * 4, abs=1)
    row = marks.episode(marks.Study("once", "now", study.fault), SEED, "layout")
    assert row["outcome"] == "stop" and row["reason"].startswith(reason)


@render
def test_the_first_picture_comes_through_the_same_lens(marks):
    """A fingerprint is there from the beginning, and only once."""

    def first(fault=None, error=None):
        study = marks.Study("once", "now", fault, trust=True)
        with study.running():
            spoil = error and marks.bin_errors.prepare(SEED, *error)[1]
            marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
            return study.first, spoil or study.spoil

    clean, _ = first()
    soft = marks.Study("once", trust=True, photo=True)
    with soft.running():  # and from the same sensor
        marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
        np.testing.assert_array_equal(soft.first, marks.as_photo(clean))
    for dirt in ({"error": ("smudge", 1)}, {"fault": ("smudge", 1.6)}):
        dirty, spoil = first(**dirt)
        assert (dirty != clean).any()
        np.testing.assert_array_equal(dirty, spoil(clean))


@render
@pytest.mark.parametrize("name", ["sheet", "once"])
def test_every_later_picture_is_a_photo_as_well(marks, name, monkeypatch):
    """Also when the sheet is gone by then."""
    seen, read = [], marks.Look.read

    def watched(look, image, tiers):
        seen.append(image)
        read(look, image, tiers)

    monkeypatch.setattr(marks.Look, "read", watched)
    for photo in (False, True):
        study = marks.Study(name, trust=True, photo=photo)
        marks.compare(study, SEED, "layout")
    clean, soft = seen
    np.testing.assert_array_equal(soft, marks.as_photo(clean))


@render
@pytest.mark.parametrize(
    ("condition", "found", "reason"),
    [
        ("even", 3, ""),
        ("side_window", 0, ""),
        ("back_window", 0, "Reference not read: "),
    ],
)
def test_light_from_another_side_is_no_reason_for_a_wrong_answer(
    marks, condition, found, reason
):
    """The walls throw shadows into the bins, so none of them looks empty. Behind the
    robot the sun throws the shadow of the arm onto the sheet as well."""
    study = marks.Study("sheet_only", "s8_here", table="white", phones=3)
    row = marks.compare(study, SEED, condition)
    assert row["condition"] == condition and row["reason"].startswith(reason)
    assert bool(row["reason"]) == bool(reason)
    assert (row["found"], row["wrong"]) == (found, 0)
    if not reason:  # the camera was knocked as well, and the sheet tells it
        assert max(errors(row)) < 1
        assert marks.apart(study.look.pose, marks.hung(study.camera))[0] > 1
    if condition == "side_window":  # nor does the released robot find one
        now = marks.compare(marks.Study("now", table="white"), SEED, condition)
        assert (now["found"], now["wrong"]) == (0, 0)


def test_the_lamps_of_the_study_are_those_of_the_rooms(marks):
    """scripts/find_blocks.py lights its room in the same way."""
    world = marks.blocks.World(0)
    model = marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
    for name in ("window at the side", "window behind"):
        world.set_light(name)
        room = marks.blocks.LIGHTS[name]
        marks.move_light(model, room)
        for part in ("pos", "dir"):
            told, wanted = (getattr(m.light(0), part) for m in (model, world.model))
            np.testing.assert_allclose(told, wanted, atol=1e-7)


def test_even_light_comes_from_all_sides(marks):
    """The lamp hardly shines, and everything around the table does all the more."""
    model = marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
    lamp, head, own = model.light(0), model.vis.headlight, marks.SETUP["even_light"]
    before = [np.array(v) for v in (lamp.diffuse, head.diffuse, head.ambient, lamp.pos)]
    marks.move_light(model, marks.ROOMS["even"])
    after = lamp.diffuse, head.diffuse, head.ambient, lamp.pos
    assert own["power"] < 0.5 and own["sky"] > 1
    shares = own["power"], own["sky"], own["sky"], 1
    for told, was, share in zip(after, before, shares, strict=True):
        assert was.any()
        np.testing.assert_allclose(told, share * was, atol=1e-6)


@render
def test_the_released_program_gets_photos_as_well(marks, monkeypatch):
    """Otherwise the present marks would have an advantage in the comparison."""
    seen = []

    def sense(image, *_):
        seen.append(image)
        raise ValueError("enough")

    monkeypatch.setattr(marks.bins, "sense", sense)
    for photo in (False, True):
        marks.compare(marks.Study("now", photo=photo), SEED, "camera")
    sharp, photo = seen
    np.testing.assert_array_equal(photo, marks.as_photo(sharp))


@render
def test_a_sheet_with_its_print_down_stops_the_robot(marks):
    def turn_over(model):  # nothing but white paper is left
        for number in marks.measured("sheet"):
            model.geom(f"reference_{number}").matid = -1

    with (
        marks.Study("sheet").running(),
        pytest.raises(ValueError, match=r"^Reference not read: \[1, 2, 3, 4\]"),
    ):
        look(marks, SEED, turn_over)


@render
@pytest.mark.parametrize("fault", [("corner", 0.01), ("smudge", 1.6)])
def test_a_small_thing_or_the_known_fingerprint_does_no_harm(marks, fault):
    row = marks.compare(marks.Study("sheet", "now", fault), SEED, "camera")
    assert (row["reason"], row["found"]) == ("", 3)
    assert max(errors(row)) < 1


WRONG = [("shrunk", 3), ("shrunk", 1), ("shrunk", -0.1), ("corner", 0), ("smudge", 0)]
WRONG += [("corner", -0.01), ("turned", float("nan")), ("moved", float("inf"))]


@pytest.mark.parametrize("fault", [*WRONG, ("torn", 1)], ids=str)
def test_a_fault_of_no_possible_size_is_refused(marks, fault, monkeypatch, capsys):
    """3 percent are 0.03. A size of 3 would turn the paper inside out."""
    why = "Unknown fault" if fault[0] == "torn" else f"is no size of {fault[0]}: "
    with pytest.raises(ValueError, match=why):
        marks.Study("sheet", "now", fault)
    words = ["compare_marks.py", "pictures", "--marks", "sheet"]
    monkeypatch.setattr(sys, "argv", [*words, "--fault", *map(str, fault)])
    with pytest.raises(SystemExit):
        marks.main()
    assert why in capsys.readouterr().err
    marks.check_fault("shrunk", 0)
    marks.check_fault("turned", -1)


@pytest.mark.parametrize(("reference", "limit"), [("sheet", 1), ("large", 2)])
def test_one_wrong_corner_is_noticed_or_does_no_harm(marks, reference, limit):
    """No rendering: the corners follow from a camera pose, and the table is drawn."""
    blocks, bins, pick = marks.blocks, marks.bins, marks.pick
    area, corners = marks.default_workspace(), marks.measured(reference)
    camera, noise = marks.CAMERAS["now"], np.random.default_rng(0)
    true = marks.hung(camera)
    (left, right), (near, far) = zip(area.lower, area.upper, strict=True)
    table = [(left, near), (right, near), (right, far), (left, far)]
    image = np.full((blocks.HEIGHT, blocks.WIDTH, 3), (90, 100, 120), np.uint8)
    pixels = blocks.in_picture(true, np.array([(*xy, area.top) for xy in table]))
    cv2.fillConvexPoly(image, np.rint(pixels).astype(np.int32), (255, 213, 161))
    nothing = np.zeros(image.shape[:2], bool)
    height = pick.DESK + bins.FLOOR
    places = np.array([(*xy, height) for xy in bins.TASK["sites_m"]])
    seen = {n: blocks.in_picture(true, points) for n, points in corners.items()}
    noticed = 0
    for pixels_off in (0, 0.5, 1, 2, 3, 5, 10):
        for _ in range(12):
            found = {n: points.copy() for n, points in seen.items()}
            way = noise.uniform(0, 2 * np.pi)
            shift = pixels_off * np.array([np.cos(way), np.sin(way)])
            found[noise.choice(list(found))][noise.integers(4)] += shift
            pose = marks.camera_from(found, corners)
            view = marks.shapes.View(image, image, pose, nothing)
            if marks.doubt(view, found, corners, true, marks.SETUP["table_off_max_m"]):
                noticed += 1
                continue
            told = blocks.on_plane(pose, blocks.in_picture(true, places), height)
            error = np.linalg.norm((told - places)[:, :2], axis=1).max()
            assert 1000 * error < limit, (pixels_off, way)
    assert noticed >= 4 * 12  # from two pixels on


@pytest.mark.parametrize(("turn", "stops"), [(2.5, False), (3.5, True)])
def test_a_camera_that_hangs_turned_stops_the_robot(marks, turn, stops):
    """The pose fits the reference and the table, but nobody hung the camera so."""
    view, corners = drawn_table(marks, 40, 120), marks.measured("sheet")
    seen = {n: marks.blocks.in_picture(view.pose, c) for n, c in corners.items()}
    planned = view.pose.copy()
    planned[:3, :3] = planned[:3, :3] @ cv2.Rodrigues(np.deg2rad([0.0, turn, 0.0]))[0]
    why = marks.doubt(view, seen, corners, planned, 0.003)
    assert why.startswith("Reference or camera in a wrong place: 0 mm and 3.5") == stops
    assert stops or why == ""


def test_without_an_edge_of_the_table_no_picture_is_used(marks):
    """With the reference in it or without. A sheet beside its place looks right."""
    corners = marks.measured("sheet")
    for floor, begins in ((40, ""), (200, "No edge of the table in sight")):
        view = drawn_table(marks, floor, floor)
        seen = {n: marks.blocks.in_picture(view.pose, c) for n, c in corners.items()}
        for own in (corners, {}):
            why = marks.doubt(view, seen, own, view.pose, 0.003)
            assert why.startswith(begins) and bool(why) == bool(begins)


def drawn_table(marks, floor, side):
    """The view of the phone in front of the robot: a plain table and what is below it.

    floor: its brightness. side: that of the side faces of the table.
    """
    blocks, area = marks.blocks, marks.default_workspace()
    pose = marks.aimed(marks.PHONES["front"])
    large = np.full((4 * blocks.HEIGHT, 4 * blocks.WIDTH, 3), floor, np.uint8)
    ends = [(x, y) for x in (area.lower[0], area.upper[0]) for y in area.lower[1:2]]
    ends += [(x, area.upper[1]) for x, _ in ends[::-1]]
    upper, lower = (
        np.array([(*end, area.top - deep) for end in ends]) for deep in (0, 0.02)
    )
    for points, color in ((np.concatenate((upper, lower)), side), (upper, 200)):
        pixels = 4 * (blocks.in_picture(pose, points) + 0.5) - 0.5
        hull = cv2.convexHull(np.rint(pixels).astype(np.int32))
        cv2.fillConvexPoly(large, hull, (color,) * 3)
    size = blocks.WIDTH, blocks.HEIGHT
    image = cv2.resize(large, size, interpolation=cv2.INTER_AREA)
    nothing = np.zeros(image.shape[:2], bool)
    return marks.shapes.View(image, image, pose, nothing)


@pytest.mark.parametrize(("floor", "side"), [(40, 120), (250, 150), (120, 160)])
def test_the_edges_of_the_table_tell_how_far_off_a_pose_is(marks, floor, side):
    """Above a bright floor the lower edge of its side is the steeper one."""
    view = drawn_table(marks, floor, side)
    assert marks.table_off(view) < 0.0015
    for axis in (0, 1):
        pose = view.pose.copy()
        pose[axis, 3] += 0.006
        off = marks.table_off(marks.replace(view, pose=pose))
        assert off == pytest.approx(0.006, abs=0.0015)


def along_the_edges(marks, near, far, ends=(0, 1)):
    """A strip beside every edge of the table, from near to far metres inside. ends: the
    part of the edge along which it lies."""
    area, strips = marks.default_workspace(), []
    for axis in (0, 1):
        low, high = area.lower[1 - axis], area.upper[1 - axis]
        first, last = low + np.array(ends) * (high - low)
        for limit, way in ((area.lower, 1), (area.upper, -1)):
            strip = np.full((4, 3), area.top)
            strip[:, axis] = limit[axis] + way * np.array([near, near, far, far])
            strip[:, 1 - axis] = first, last, last, first
            strips.append(strip)
    return strips


def with_strips(marks, view, strips, color=None, *, known=False):
    """The view with these strips. known: the robot knows that something is in the way
    there, such as its own arm, and leaves out a pixel more."""
    image, hidden = view.image.copy(), np.zeros(view.hidden.shape, np.uint8)
    for strip in strips:
        pixels = np.rint(marks.blocks.in_picture(view.pose, strip)).astype(np.int32)
        if color is not None:
            cv2.fillConvexPoly(image, pixels, (color,) * 3)
        if known:
            cv2.fillConvexPoly(hidden, pixels, 1)
    hidden = cv2.dilate(hidden, np.ones((3, 3), np.uint8)) > 0
    return marks.shapes.View(image, image, view.pose, view.hidden | hidden)


def test_the_edges_are_found_beside_what_is_in_the_way(marks):
    """The arm may lie near an edge, and another thing behind the arm."""
    view = drawn_table(marks, 40, 120)
    pose = view.pose.copy()
    pose[0, 3] += 0.006
    for color in (None, 60):  # as bright as the table, or not
        arm = along_the_edges(marks, 0.032, 0.060)
        seen = with_strips(marks, view, arm, color, known=True)
        assert marks.table_off(seen) < 0.0015
        off = marks.table_off(marks.replace(seen, pose=pose))
        assert off == pytest.approx(0.006, abs=0.0015)
    seen = with_strips(marks, view, along_the_edges(marks, 0.041, 0.060), 60)
    arm = along_the_edges(marks, 0.026, 0.034)
    assert marks.table_off(with_strips(marks, seen, arm, known=True)) < 0.0015


@pytest.mark.parametrize(
    ("edge", "ends", "near", "far", "turn"),
    [
        (1, (0.02, 0.40), 0.0003, 0.0058, 0),
        (0, (0.01, 0.42), -0.0008, 0.0083, 0),
        (1, (0.49, 0.89), 0.0270, 0.0390, 0.33),
        (1, (0.50, 0.92), 0.0040, 0.0240, 1.08),
    ],
)
def test_a_thing_beside_a_part_of_an_edge_tilts_no_line(
    marks, edge, ends, near, far, turn
):
    """It lies along two fifths of the edge, as a mark of the sheet or a pen may. The
    answer is the same as without it, also when the camera seems to be turned."""
    view, middle = drawn_table(marks, 40, 120), np.array([0.2, 0, 0])
    about = cv2.Rodrigues(np.deg2rad([0.0, 0.0, turn]))[0]
    pose = marks.blocks.rigid(about, middle - about @ middle) @ view.pose
    thing = along_the_edges(marks, near, far, ends)[edge]
    plain, seen = (
        marks.table_off(marks.replace(one, pose=pose))
        for one in (view, with_strips(marks, view, [thing], 40))
    )
    assert seen == pytest.approx(plain, abs=0.001)


def test_an_edge_that_nobody_can_see_tells_nothing(marks):
    """The floor is as bright as the table, and things lie there at any distance."""
    view, blocks = drawn_table(marks, 200, 200), marks.blocks
    assert marks.table_off(view) is None
    area, image = marks.default_workspace(), view.image.copy()
    chance = np.random.default_rng(0)
    for axis, limit, out in ((0, area.lower, -1), (0, area.upper, 1)):
        for along in np.arange(area.lower[1], area.upper[1], 0.01):
            spot = np.full((4, 3), area.top)
            near = limit[axis] + out * chance.uniform(0.002, 0.018)
            spot[:, 0] = near + out * np.array([0, 0, 0.01, 0.01])
            spot[:, 1] = along + np.array([0, 0.01, 0.01, 0])
            pixels = np.rint(blocks.in_picture(view.pose, spot)).astype(np.int32)
            cv2.fillConvexPoly(image, pixels, (60, 60, 60))
    assert (
        marks.table_off(marks.shapes.View(image, image, view.pose, view.hidden)) is None
    )


@pytest.mark.parametrize("wide", [0.042, 0.043, 0.044])
def test_an_edge_in_two_places_tells_nothing(marks, wide):
    """Half of the places see something 2 mm behind the edge, and the others something
    36 mm farther away. So no line goes through most of them."""
    view, blocks = drawn_table(marks, 200, 200), marks.blocks
    area, image = marks.default_workspace(), view.image.copy()
    for number, place in enumerate(np.arange(area.lower[1], area.upper[1], 0.05)):
        far = number % 2
        away = np.array([0.002, 0.002, 0.012, 0.012]) + 0.036 * far
        spot = np.full((4, 3), area.top)
        spot[:, 0] = area.lower[0] - away
        spot[:, 1] = place + (0.05 if far else wide) * np.array([0, 1, 1, 0])
        pixels = np.rint(blocks.in_picture(view.pose, spot)).astype(np.int32)
        cv2.fillConvexPoly(image, pixels, (60, 60, 60))
    assert (
        marks.table_off(marks.shapes.View(image, image, view.pose, view.hidden)) is None
    )


@render
def test_only_the_tower_is_picked_and_only_an_empty_bin_is_used(marks):
    """Without mark 5 the colour and the height of the outline have to tell it."""

    def grey(model):
        model.geom("box").rgba[:3] = 0.5

    def away(model):  # somebody took the tower, but the boxes in the bins look the same
        for name in ("box", "support"):
            model.geom(name).rgba[3] = 0

    for name in (("sheet", "now"), ("sheet_only", "s8_here")):  # with patterns, without
        with marks.Study(*name).running() as study:
            _, seen = look(marks, FULL)
            assert seen.empty == () and study.look.floors == []
            with pytest.raises(ValueError, match="No empty bin"):
                marks.bins.plan(seen, None, True, marks.default_workspace())
            for change in (grey, away):
                with pytest.raises(ValueError, match=r"^0 boxes look like the one"):
                    look(marks, FULL, change)


@render
def test_two_boxes_on_the_table_leave_the_choice_to_people(marks):
    """Mark 5 names the box to pick. Its colour alone does not."""

    def add_another(model):
        start = model.joint("stored_6_free").qposadr[0]
        for pose in (model.qpos0, *model.key_qpos):
            pose[start : start + 3] = 0.22, -0.2, marks.pick.DESK + 0.02

    with (
        marks.Study("sheet", level=4).running(),
        pytest.raises(ValueError, match="2 boxes look like the one to pick"),
    ):
        look(marks, FULL, add_another, tower=False)


@render
@pytest.mark.parametrize("phones", [1, 2, 3])
def test_only_three_phones_tell_a_sheet_of_paper_from_the_box(marks, phones):
    """From above it looks like the top of the box, if it is as much larger as that is
    nearer to the camera. The document tells of this limit of one and two phones."""

    def flatten(model):
        box, start = model.geom("box"), model.joint("box_free").qposadr[0]
        box.size[:] = *(1.08 * box.size[:2]), 0.001  # 65 mm by 43 mm
        for pose in (model.qpos0, *model.key_qpos):
            pose[start : start + 3] = 0.17, -0.07, marks.pick.DESK + 0.001

    study = marks.Study("sheet_only", "s8_here", level=1, phones=phones, table="white")
    with study.running():
        if phones < 3:
            look(marks, SEED, flatten, tower=False)
            assert study.look.sure == 1
        else:
            with pytest.raises(ValueError, match="Only one picture shows the box"):
                look(marks, SEED, flatten, tower=False)


@render
def test_a_small_thing_on_the_pattern_makes_a_bin_full(marks):
    """It hides one black cell at the edge, so all inner corners still fit."""
    bins, layout = marks.bins, marks.bin_layout.draw(FULL, "camera")
    corner = np.full(2, -bins.TASK["cell_m"] * (bins.TASK["grid_cells"] - 1) / 2)

    def shrink(model):
        for number, (x, y, heading) in layout.bins.items():
            model.geom(f"stored_{number}").size[:] = 0.005
            start = model.joint(f"stored_{number}_free").qposadr[0]
            spot = np.array([x, y]) + bins.turned(corner, heading)
            for pose in (model.qpos0, *model.key_qpos):
                pose[start : start + 3] = *spot, marks.pick.DESK + bins.FLOOR + 0.005

    with marks.Study("sheet").running():
        _, seen = look(marks, FULL, shrink)
    assert seen.empty == ()


@render
@pytest.mark.parametrize("brightness", [0.16, 0.6, 0.95])  # of 1
def test_a_box_without_a_colour_fills_a_bin_without_a_pattern(marks, brightness, paint):
    """Black and grey have no colour either, and a white box has dark sides."""
    paint(brightness, 0.04)
    row = marks.compare(marks.Study("sheet_only", "s8_here"), FULL, "camera")
    assert (row["reason"], row["wrong"]) == ("", 0)


@render
@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize(
    ("name", "camera"), [("now", "now"), ("sheet", "now"), ("sheet_only", "s8_here")]
)
def test_the_jaws_come_down_only_where_no_bin_is_in_their_way(
    marks, name, camera, full, monkeypatch
):
    """The released robot stops when the box stands within 16 mm of a bin, even of one
    that is full. Without that check the gripper hits the wall, because the path knows
    of no bin."""
    draw = marks.bin_layout.draw
    study = marks.Study(name, camera, level=3 if full else 1)
    told = []
    for gap in (0.015, 0.020):

        def beside(seed, condition="layout", gap=gap):
            layout = draw(seed, condition)
            x, y, _ = layout.bins[6]
            ahead = marks.bins.HALF + marks.bins.stack.SIZE[1] / 2 + gap
            stored = {6: layout.bins[6]} if full else {}
            return marks.replace(layout, tower=(x + ahead, y, 0.0), stored=stored)

        monkeypatch.setattr(marks.bin_layout, "draw", beside)
        told.append(marks.compare(study, SEED, "layout")["reason"])
    # A full bin without a mark hides its checkerboard, so nobody knows where it stands.
    unknown = full and name == "sheet"
    assert told == ["" if unknown else "Box too near a bin", ""]


@render
@pytest.mark.parametrize("turn", [4, 7, 20, 45])
def test_a_bin_that_stands_askew_stops_the_robot(marks, turn, monkeypatch):
    """Up to 5 degrees are allowed. A bin that is turned by 20 is not found among those
    that stand straight, so nobody would know that the box in it is not the one to pick.
    """
    draw = marks.bin_layout.draw

    def askew(seed, condition="layout"):
        layout = draw(seed, condition)
        place = (*layout.bins[6][:2], np.deg2rad(turn))
        return marks.replace(layout, bins=layout.bins | {6: place}, stored={6: place})

    monkeypatch.setattr(marks.bin_layout, "draw", askew)
    study = marks.Study("sheet_only", "s8_here", level=3, table="white")
    row = marks.compare(study, SEED, "layout")
    assert row["reason"] == ("A bin is not aligned" if turn > 5 else "")
    assert turn > 5 or (row["empty_bins"], row["found"]) == (1, 1)


@render
@pytest.mark.parametrize("table", ["white", "grey", "dark"])
def test_the_colour_of_the_table_does_not_matter(marks, table):
    """The real table is as white as the bins."""
    for name in (("now", "now"), ("sheet", "now"), ("sheet_only", "s8_here")):
        study = marks.Study(*name, table=table)
        row = marks.compare(study, SEED, "camera")
        assert (row["reason"], row["found"]) == ("", 3), name
        assert max(errors(row)) < 1.5, name
    # The picture has that table: nothing lies there, and the light is a little warm.
    view, bare = study.look.views[0], [[0.10, -0.24, marks.pick.DESK]]
    ((u, v),) = np.rint(marks.blocks.in_picture(view.pose, bare)).astype(int)
    seen = view.image[v, u].astype(float)
    wanted = np.array(marks.TABLES[table])
    np.testing.assert_allclose(seen / seen.max(), wanted / wanted.max(), atol=0.1)


@render
@pytest.mark.parametrize(
    ("seed", "boxes", "told"), [(FULL, 1, 1), (FULL, 1, 2), (FULL, 2, 1), (STEEP, 2, 1)]
)
@pytest.mark.parametrize("name", [("sheet", "now"), ("sheet_only", "s8_here")])
def test_a_wrong_number_of_boxes_is_noticed_without_mark_5(
    marks, name, seed, boxes, told
):
    """A higher top looks larger, so the outline fits no box of the told height."""
    study = marks.Study(*name, level=3 + boxes)
    row = marks.compare(study, seed, "camera", told=told)
    if boxes == told:
        assert row["reason"] == "" and row["box_mm"] < 1
    else:
        assert row["reason"] == "0 boxes look like the one to pick"


def arranged(marks, study, seed, condition="camera"):
    """The scene of a study after everything has its place, and its layout."""
    with study.running():
        ids = marks.bins.BIN_IDS
        layout = marks.bin_layout.draw(seed, condition)
        full = layout.occupied
        model = marks.bins.build(marks.TAG, ids, study.tower, False, full)
        marks.bin_layout.arrange(model, layout)
        return model, marks.bins.start(model), layout


LEVELS = {  # which bins there are, how many boxes stand there, may a bin be full
    1: ((6,), 1, False),
    2: ((6,), 1, True),
    3: ((6, 7), 1, True),
    4: ((6, 7, 8), 1, True),
    5: ((6, 7, 8), 2, True),
}


def test_a_level_leaves_things_out_and_changes_nothing_else(marks):
    """An easier episode is the same one with fewer things. 5 is the released one."""
    released, whole = marks.bin_layout.draw(FULL, "camera"), None
    assert released.occupied == (6, 7, 8) and marks.LEVELS.keys() == LEVELS.keys()
    for level, (ids, boxes, full) in sorted(LEVELS.items(), reverse=True):
        study = marks.Study("now", level=level)
        model, data, layout = arranged(marks, study, FULL)
        assert layout.bins == {number: released.bins[number] for number in ids}
        assert layout.occupied == (ids if full else ())
        assert (layout.tower, layout.camera) == (released.tower, released.camera)
        names = {model.geom(number).name for number in range(model.ngeom)}
        for number in LEVELS[5][0]:
            assert (f"marker_{number}" in names) == (number in ids)
        assert ("support" in names) == study.tower == (boxes == 2)
        box, whole = data.geom("box"), whole or data.geom("box")
        np.testing.assert_allclose(box.xpos[:2], whole.xpos[:2], atol=1e-9)
        np.testing.assert_allclose(box.xmat, whole.xmat, atol=1e-9)
        lower = (2 - boxes) * marks.bins.stack.SIZE[2]
        assert whole.xpos[2] - box.xpos[2] == pytest.approx(lower)


def test_a_knock_moves_every_phone_by_itself(marks):
    """As much as the first camera, but not in the same direction."""
    study, away = marks.Study("sheet_only", "s8_here", phones=3), {}
    for condition in ("layout", "camera"):
        _, data, _ = arranged(marks, study, SEED, condition)
        for name, phone in marks.PHONES.items():
            eye, planned = data.camera(name), marks.aimed(phone)
            axes = eye.xmat.reshape(3, 3) @ np.diag([1, -1, -1])
            pose = marks.blocks.rigid(axes, eye.xpos)
            away[condition, name] = marks.apart(pose, planned)
            moved = 1000 * (pose[:3, 3] - planned[:3, 3])
            assert max(abs(moved)) <= 10 and away[condition, name][1] <= np.sqrt(3)
            if condition == "layout":
                assert away[condition, name] == pytest.approx((0, 0), abs=1e-4)
    front, side = (away["camera", name] for name in marks.PHONES)
    assert min(*front, *side) > 0.1 and abs(front[0] - side[0]) > 0.1
    _, data, _ = arranged(marks, study, SEED + 1)  # and another one next time
    for name, phone in marks.PHONES.items():
        off = np.linalg.norm(data.camera(name).xpos - marks.aimed(phone)[:3, 3])
        assert abs(1000 * off - away["camera", name][0]) > 0.1


@render
def test_the_pictures_of_all_phones_are_photos(marks):
    """Not only the first one is soft and noisy, and every lens fits its phone."""
    study = marks.Study("sheet_only", "s8_here", phones=3, photo=True)
    with study.running():
        look(marks, SEED)
        seen = {"": study.look.views[0].image, **study.look.others}
        for name, phone in marks.PHONES.items():
            photo = marks.as_photo(study.others[name])
            wanted = marks.shapes.same_lens(photo, marks.matrix(phone))
            np.testing.assert_array_equal(study.look.others[name], wanted)
        beyond = marks.shapes.beyond(marks.matrix(marks.PHONES["side"]))
    assert beyond.any() and study.look.views[2].hidden[beyond].all()
    for name, picture in seen.items():  # the table is plain, so its grain is noise
        gray = cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY).astype(float)
        rough = gray - cv2.GaussianBlur(gray, (0, 0), 2)
        assert np.median(abs(rough)) > 0.4, name


@render
@pytest.mark.parametrize(
    ("phone", "beside", "reason"),
    [
        ("front", 0.4, "Reference not read: "),
        ("side", 0.05, "Reference or camera in a wrong place: "),
    ],
)
def test_every_phone_has_to_see_the_sheet_where_it_is(marks, phone, beside, reason):
    """Otherwise nobody knows where that phone is, and it must not vote."""

    def move(model):
        model.camera(phone).pos[1] += beside

    with (
        marks.Study("sheet_only", "s8_here", phones=3).running(),
        pytest.raises(ValueError, match=f"^{reason}.* by the {phone} phone$"),
    ):
        look(marks, SEED, move)


@render
def test_the_table_tells_a_mark_that_only_another_phone_could_not_read(
    marks, monkeypatch
):
    front = marks.PHONES["front"] | {"aim_m": [-0.05, 0.0, 0.0]}  # over the sheet
    monkeypatch.setitem(marks.PHONES, "front", front)
    study = marks.Study("sheet_only", "s8_here", phones=2)
    row = marks.compare(study, SEED, "layout")
    assert row["reason"].startswith("Reference not read: [")
    assert row["reason"].endswith("] by the front phone")
    assert row["unread"] and f"[{row['unread'].replace(' ', ', ')}]" in row["reason"]


@render
def test_only_a_second_camera_notices_a_sheet_beside_its_place(marks):
    """The first one sees two edges of the table, and the sheet was moved along them."""
    reasons = {}
    for phones in (1, 2, 3):
        fault = "moved", 0.010
        study = marks.Study(
            "sheet_only", "s8_here", fault, table="white", phones=phones
        )
        row = marks.compare(study, SEED, "layout")
        reasons[phones] = row["reason"]
        assert row["phones"] == phones
        if phones == 1:
            assert errors(row) == pytest.approx([10] * 4, abs=1)
        else:  # a robot that stops has no answer
            assert row["box_mm"] == row["bins_mm"] == ""
    assert reasons[1] == ""
    for phones in (2, 3):
        assert reasons[phones].startswith("Reference in a wrong place or size: table")
        assert reasons[phones].endswith("mm off by the front phone")


@render
@pytest.mark.parametrize("beside", [0.024, 0.030, 0.038])
@pytest.mark.parametrize(
    ("way", "phones", "level"),
    [
        ("moved", 3, 5),
        ("nearer", 1, 1),  # with three bins, one of them would stand on the sheet
    ],
)
def test_a_sheet_far_from_its_place_is_noticed_as_well(
    marks, monkeypatch, beside, way, phones, level
):
    """The camera may seem to be 30 mm from where it was hung, and a knock can hide 10
    mm more. The edges of the table have to be found that far away. Here nobody asks
    where the camera seems to be."""
    monkeypatch.setitem(marks.SETUP, "camera_off_max_m", 1.0)
    fault, more = (way, beside), {"phones": phones, "level": level, "table": "white"}
    study = marks.Study("sheet_only", "s8_here", fault, **more)
    row = marks.compare(study, SEED, "camera")
    assert row["reason"].startswith("Reference in a wrong place or size: table edge ")
    told = float(row["reason"].partition("table edge ")[2].partition(" mm off")[0])
    assert told == pytest.approx(1000 * beside, abs=2)


@render
@pytest.mark.parametrize(
    ("name", "way"), [("nearer", (-0.01, 0)), ("moved", (0, 0.01))]
)
def test_a_sheet_lies_on_the_side_that_its_fault_names(marks, name, way):
    """The robot stands at x = 0, so a sheet that is nearer has a smaller x."""
    places = []
    for fault in (None, (name, 0.01)):
        study = marks.Study("sheet_only", "s8_here", fault, level=1)
        marks.compare(study, SEED, "camera")
        places.append(study.model.body("reference").pos[:2].copy())
    np.testing.assert_allclose(places[1] - places[0], way, atol=1e-9)


@render
@pytest.mark.parametrize("thing", ["box", "flat", "pen", "thin", "slab"])
def test_three_phones_overlook_nothing_that_lies_in_a_bin(marks, thing):
    """A white pen along the wall is hard to see from one side, and a white slab is
    nothing but a floor from above."""
    study = marks.Study("sheet_only", "s8_here", table="white", phones=3)
    study.thing = thing, 0.9
    row = marks.look_inside(study, SEED, "camera")
    assert (row["reason"], row["bins"], row["as_empty"]) == ("", 3, 0)
    assert (row["thing"], row["bright"], row["not_found"]) == (thing, 0.9, 0)
    assert row["wrong"] == 0


@render
def test_a_picture_that_stops_the_robot_says_so_in_the_table_of_things(
    marks, monkeypatch, capsys
):
    """Its bins are left out of the sum, because the robot goes to none of them."""
    fault = "moved", 0.010
    study = marks.Study("sheet_only", "s8_here", fault, table="white", phones=2)
    study.thing = "box", 0.9
    row = marks.look_inside(study, SEED, "layout")
    assert row["reason"].startswith("Reference in a wrong place or size: table edge")
    # Every bin seems to stand 10 mm from where it is, so none of them counts as found.
    # As something lies in all of them, the robot would go to none.
    assert (row["bins"], row["as_empty"]) == (3, 0)
    assert (row["not_found"], row["wrong"]) == (3, 0)

    find = marks.shapes.find_bins
    monkeypatch.setattr(marks.shapes, "find_bins", lambda *views: find(*views)[1:])
    study = marks.Study("sheet_only", "s8_here", table="white", phones=2)
    study.thing = "box", 0.9
    fine = marks.look_inside(study, SEED, "layout")
    assert (fine["reason"], fine["not_found"]) == ("", 1)
    marks.report_things([row, fine, fine])
    told = capsys.readouterr().out.splitlines()[-1]
    assert told.endswith(": 0 of 6, wrong 0, stops 1, not found 2")


@render
def test_a_place_far_from_every_bin_stands_for_none_of_them(marks, monkeypatch):
    """On the first level there is one bin only, so it is the nearest to any place."""
    find, beside = marks.shapes.find_bins, np.array([0, 0.120, 0])
    monkeypatch.setattr(
        marks.shapes,
        "find_bins",
        lambda *views: [
            marks.replace(one, place=one.place + beside) for one in find(*views)
        ],
    )

    def counts(far):
        beside[1] = far
        study = marks.Study("sheet_only", "s8_here", table="white", level=1)
        study.thing = "box", 0.9
        row = marks.look_inside(study, SEED, "layout")
        assert (row["reason"], row["bins"]) == ("", 1)
        return [row[key] for key in ("as_empty", "not_found", "wrong")]

    # Up to 5 mm the robot would still hit it. What looks full is no goal at all.
    assert [counts(far) for far in (0.006, 0.004)] == [[0, 1, 0], [0, 0, 0]]
    monkeypatch.setattr(marks.shapes, "why_full", lambda *_: "")  # all look empty
    expected = [[0, 1, 1], [0, 1, 1], [1, 0, 0]]
    assert [counts(far) for far in (0.120, 0.006, 0.004)] == expected


@render
@pytest.mark.parametrize("name", ["now", "sheet_only"])
def test_a_bin_with_a_box_that_looks_empty_is_wrong_as_well(marks, name, monkeypatch):
    """No thing was put into it, so it is not one of those that are counted."""
    seed = next(n for n in range(1000, 1100) if len(full_bins(marks, n)) == 1)
    study = marks.Study(name, "s8_here", table="white")
    study.thing = "flat", 0.5
    row = marks.look_inside(study, seed, "layout")
    assert (row["reason"], row["bins"], row["wrong"]) == ("", 2, 0)
    monkeypatch.setattr(marks.shapes, "why_full", lambda *_: "")
    monkeypatch.setattr(marks.bins, "floor_visible", lambda *_: True)
    monkeypatch.setattr(marks.bins, "floor_center", lambda *seen: seen[2])
    row = marks.look_inside(study, seed, "layout")
    assert (row["bins"], row["as_empty"], row["wrong"]) == (2, 2, 1)


@render
def test_a_wrong_place_is_wrong_with_the_marks_of_now_too(marks, monkeypatch):
    """The released program tells places as well, by the marks on the rims."""
    seed = next(n for n in range(1000, 1100) if not full_bins(marks, n))
    layout = marks.bin_layout.draw(seed, "layout")
    spots = {number: np.array(place[:2]) for number, place in layout.bins.items()}
    spots[6] += 0, 0.006  # 5 mm are allowed
    spots[7] += 0, 0.004
    answer = marks.bins.Observation(layout.tower[:2], 0, spots, (6, 7))
    monkeypatch.setattr(marks.bins, "sense", lambda *_: answer)
    study = marks.Study(table="white")
    study.thing = "flat", 0.5
    row = marks.look_inside(study, seed, "layout")
    assert (row["reason"], row["bins"]) == ("", 3)
    assert (row["as_empty"], row["not_found"], row["wrong"]) == (1, "", 1)


def full_bins(marks, seed):
    return marks.bin_layout.draw(seed, "layout").occupied


@pytest.mark.parametrize("turn", [0, 20, 90, 200])
@pytest.mark.parametrize("aside", [0.0, 0.5, 1.0])
def test_a_thing_lies_as_far_aside_as_the_wall_lets_it(marks, turn, aside, monkeypatch):
    """At 1 it touches the wall with its outermost corner, however it is turned."""
    half, wall = np.array([0.030, 0.020]), marks.shapes.INNER
    own = {"size_m": [*(2 * half), 0.010], "turn_deg": turn, "aside": aside}
    monkeypatch.setitem(marks.SETUP["thing"], "own", own | {"round": False})
    for number, way in ((6, 1), (7, -1)):
        spec = marks.mj.MjSpec()
        marks.add_thing(spec, number, "own", 0.9)
        model = spec.compile()
        data = marks.mj.MjData(model)
        marks.mj.mj_forward(model, data)
        thing = data.body(f"thing_{number}")
        corners = np.array([(a, b, 0) for a in (-1, 1) for b in (-1, 1)])
        corners = thing.xpos + corners * [*half, 0] @ thing.xmat.reshape(3, 3).T
        middle, outermost = way * thing.xpos[1], (way * corners[:, 1]).max()
        assert middle == pytest.approx(aside * (wall - (outermost - middle)))
        assert (outermost == pytest.approx(wall)) == (aside == 1)


@render
def test_the_sum_of_the_things_tells_what_was_none_of_them(marks, capsys):
    names = {"marks": "sheet_only", "phones": 1, "table": "white", "thing": "box"}
    names |= {"camera": "s8_here", "level": 1, "bright": 0.9, "bins": 1}
    good = names | {"as_empty": 0, "not_found": 0, "wrong": 0, "reason": ""}
    stops = good | {"as_empty": 1, "not_found": 1, "wrong": 1, "reason": "a doubt"}
    marks.report_things([good, good | {"not_found": 1, "wrong": 2}, stops])
    told = capsys.readouterr().out.splitlines()[-1]
    assert told.endswith(": 0 of 2, wrong 2, stops 1, not found 1")


def test_an_empty_bin_that_nobody_sees_stops_the_robot_as_well(marks, capsys):
    """Such a picture has no reason. But no bin is left to go to, so it is a stop."""
    names = {"marks": "now", "camera": "now", "phones": 1, "table": "white"}
    names |= {"level": 5, "fault": "", "unread": "", "reason": "", "wrong": 0}
    names |= {"box_mm": 1.0, "bins_mm": "", "found": 0}
    marks.report([names | {"empty_bins": count} for count in (2, 1, 0)])
    assert capsys.readouterr().out.splitlines()[-1].split()[-1] == "2"


def test_a_line_names_the_code_that_ran(marks, monkeypatch):
    """Not the one that somebody has committed since the study began."""
    later = {"seed": 8, "code": "later"}
    monkeypatch.setattr(marks.eval30, "evaluate", lambda *_: later)
    row = marks.episode(marks.Study("now"), 8, "camera")
    assert row["code"] == marks.versions()["code"] != "later"


def test_nothing_is_measured_twice(marks, monkeypatch):
    """Two equal lines would count as two pictures."""
    asked = []

    def choose(names, faults, how):
        asked.extend([*names, faults])
        raise ValueError("Enough")

    monkeypatch.setattr(marks, "choose", choose)
    words = "pictures --marks sheet sheet now --camera now now --phones 1 1"
    words += " --table wood wood --level 1 5 1 --fault turned 1 --fault turned 1.0"
    monkeypatch.setattr(sys, "argv", ["compare_marks.py", *words.split()])
    with pytest.raises(SystemExit):
        marks.main()
    once = ["sheet", "now"], ["now"], [1], ["wood"], [1, 5], [("turned", 1.0)]
    assert asked == [*once]


def test_the_sum_leaves_out_what_the_robot_does_not_use(marks, capsys):
    """Errors of a picture that stops it move nothing."""
    names = {"marks": "sheet", "camera": "now", "phones": 1, "table": "wood"}
    names |= {"level": 5, "fault": "", "unread": "", "empty_bins": 3}
    good = names | {"box_mm": 1.0, "bins_mm": "0.500 0.700", "found": 2, "wrong": 0}
    bad = names | {"box_mm": 9.0, "bins_mm": "8.000", "found": 0, "wrong": 1}
    rows = [good | {"reason": ""}, bad | {"reason": "a doubt", "unread": "1"}]
    marks.report(rows)
    *_, line = capsys.readouterr().out.splitlines()
    assert line.split() == [
        *("sheet", "now", "1", "wood", "5", "1.00", "/", "1.00", "0.60", "/", "0.70"),
        *("2/3", "0", "1", "1"),
    ]


@render
def test_the_table_tells_how_far_off_an_answer_is(marks, monkeypatch):
    """An answer with known errors, so the numbers do not depend on the pictures."""
    layout = marks.bin_layout.draw(SEED, "layout")  # nobody touched the camera
    spots = {number: np.array(place[:2]) for number, place in layout.bins.items()}
    spots[6] += 0.001, 0
    spots[7] += 0, -0.002
    pose = marks.hung(marks.CAMERAS["now"])
    pose[:3, 3] += 0.002, 0.003, 0.006
    pose[:3, :3] = cv2.Rodrigues(np.deg2rad([0, 0, 0.5]))[0] @ pose[:3, :3]
    spot = np.add(layout.tower[:2], (0.003, 0.004))
    yaw = layout.tower[2] + np.deg2rad(92)  # the box stands across, and 2 degrees off
    answer = marks.bins.Observation(spot, yaw, spots, (6, 7))
    monkeypatch.setattr(marks.Study, "sense", lambda *args: answer)
    monkeypatch.setattr(marks.Study, "pose_from", lambda *args: pose)
    row = marks.compare(marks.Study("joined"), SEED, "layout")
    assert (row["box_mm"], row["box_deg"], row["bins_mm"]) == (5, 2, "1.000 2.000")
    assert (row["camera_mm"], row["camera_deg"]) == (7, 0.5)
    assert (row["empty_bins"], row["found"], row["wrong"]) == (3, 2, 0)


@render
def test_a_place_beside_all_bins_is_no_empty_bin(marks, monkeypatch):
    """The robot would put a box there, so the table must not praise it."""
    layout = marks.bin_layout.draw(SEED, "camera")
    sixth, seventh, eighth = (np.array(place[:2]) for place in layout.bins.values())
    again, beside = np.array([0, 0.001]), np.array([-0.09, 0])
    places = [seventh, eighth, eighth + again, sixth + beside]
    monkeypatch.setattr(marks, "find_patterns", lambda *args: places)
    row = marks.compare(marks.Study("sheet"), SEED, "camera")
    assert (row["empty_bins"], row["found"], row["wrong"]) == (3, 2, 1)
    assert row["bins_mm"] == "90.000 0.000 0.000 1.000"  # the last bin was seen twice


@render
def test_the_table_names_what_would_stop_the_robot_first(marks):
    """The box is not found either, but the robot looks at the reference before."""
    study = marks.Study("sheet", "now", ("turned", 1), trust=True)
    row = marks.compare(study, FULL, "camera", told=1)
    assert row["box_mm"] == ""
    assert row["reason"].startswith("Reference in a wrong place or size: table edge")


@render
@pytest.mark.parametrize("sharp", [False, True])
@pytest.mark.parametrize("what", ["pictures", "episodes"])
def test_the_command_writes_down_how_it_measured(
    marks, what, sharp, monkeypatch, tmp_path
):
    words = ["compare_marks.py", what, "--marks", "joined", "--table", "white"]
    words += ["--seeds", str(FULL), str(FULL), "--out", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", [*words, *["--sharp"] * sharp])
    marks.main()
    (path,) = tmp_path.glob("*.csv")
    name = "pictures" if what == "pictures" else "joined_now_white"
    assert path.stem == f"{name}_camera{'_sharp' * sharp}_{FULL}_{FULL}"
    with path.open(encoding="utf-8", newline="") as stream:
        (row,) = csv.DictReader(stream)
    assert (row["marks"], row["camera"], row["table"]) == ("joined", "now", "white")
    assert (row["photo"], row["seed"]) == ("0" if sharp else "1", str(FULL))


@render
@pytest.mark.parametrize("what", ["compare", "look_inside"])
def test_the_picture_of_a_phone_that_cannot_read_the_sheet_is_saved_too(
    marks, monkeypatch, tmp_path, what
):
    """It shows why the robot has stopped. The phones after it are there as well."""
    front = next(iter(marks.PHONES))
    turned = marks.PHONES[front] | {"aim_m": [0.12, 0.60, 0.0]}  # beside the sheet
    monkeypatch.setitem(marks.PHONES, front, turned)
    study = marks.Study("sheet_only", "s8_here", table="white", phones=3)
    study.thing = ("flat", 0.5) if what == "look_inside" else None
    path = tmp_path / "all.png"
    row = getattr(marks, what)(study, SEED, "layout", save=lambda: path)
    assert row["reason"].startswith("Reference not read")
    assert row["reason"].endswith(f"by the {front} phone")
    assert len(study.look.views) == 1 and len(study.look.others) == 2
    saved = marks.cv2.cvtColor(marks.cv2.imread(str(path)), marks.cv2.COLOR_BGR2RGB)
    pictures = np.hsplit(saved, 3)
    for picture, other in zip(pictures[1:], study.look.others.values(), strict=True):
        np.testing.assert_array_equal(picture, other)
    np.testing.assert_array_equal(pictures[0], study.look.views[0].image)


def test_no_picture_takes_the_place_of_another(marks, monkeypatch, tmp_path):
    """Neither one of the same seed in another setting, nor the one of an older run."""
    saved, empty = [], dict.fromkeys(("box_mm", "bins_mm", "unread", "reason"), "")
    counts = dict.fromkeys(("empty_bins", "found", "wrong"), 0)

    def compare(study, seed, condition, error, save, told):
        saved.append(save().name)
        fault = " ".join(study.fault_words())
        return {**study.names, "fault": fault, "seed": seed, **empty, **counts}

    monkeypatch.setattr(marks, "compare", compare)
    words = ["compare_marks.py", "pictures", "--marks", "sheet", "--seeds", "8", "8"]
    words += ["--out", str(tmp_path / "tables"), "--save", str(tmp_path / "pictures")]
    for more in (
        "",
        "--sharp",
        "--condition warm",
        "--error smudge 0.5",
        "--told 1",
        "--fault turned 1 --fault turned 2",
        "--table white",
        "--level 1 5",
        "--marks sheet_only --camera s8_here --phones 1 3",
        "",
    ):
        monkeypatch.setattr(sys, "argv", [*words, *more.split()])
        marks.main()
    assert saved == [
        "sheet_now_camera_8.png",
        "sheet_now_camera_sharp_8.png",
        "sheet_now_warm_8.png",
        "sheet_now_camera_smudge_0.5_8.png",
        "sheet_now_camera_told_1_8.png",
        "sheet_now_camera_fault_turned_1_8.png",
        "sheet_now_camera_fault_turned_2_8.png",
        "sheet_now_white_camera_8.png",
        "sheet_now_level1_camera_8.png",
        "sheet_now_camera_8_2.png",
        "sheet_only_s8_here_phones1_camera_8.png",
        "sheet_only_s8_here_phones3_camera_8.png",
        "sheet_now_camera_8_3.png",
    ]


def test_the_name_of_a_table_tells_what_was_changed(marks, monkeypatch, tmp_path):
    """Every set of episodes has a file of its own, and none takes that of another."""
    monkeypatch.setattr(marks.eval30, "fill", lambda stream, rows: stream.write("8"))
    monkeypatch.setattr(marks.eval30, "report", lambda rows: None)
    words = ["compare_marks.py", "episodes", "--seeds", "8", "9", "--out", tmp_path]
    for more in (
        "--marks sheet --fault turned 1 --level 2 --trust",
        "--marks sheet_only --camera s8_here --phones 2 --table white --condition dim",
        "--marks now",
        "--marks now",
    ):
        monkeypatch.setattr(sys, "argv", [*map(str, words), *more.split()])
        marks.main()
    assert {path.stem for path in tmp_path.iterdir()} == {
        "sheet_now_level2_camera_fault_turned_1_trusted_8_9",
        "sheet_only_s8_here_phones2_white_dim_8_9",
        "now_now_camera_8_9",
        "now_now_camera_8_9_2",
    }


def test_a_line_tells_whether_the_checks_could_stop_the_robot(marks, monkeypatch):
    monkeypatch.setattr(marks.eval30, "evaluate", lambda *args: {"seed": args[0]})
    for trust in (False, True):
        row = marks.episode(marks.Study("sheet", trust=trust), 8, "camera")
        assert (row["trusted"], row["seed"], row["level"]) == (trust, 8, 5)


@pytest.mark.parametrize(
    ("words", "why"),
    [
        ("episodes --save pictures", "--save is for pictures and things"),
        ("episodes --told 1", "--told is for pictures"),
        ("things --told 1", "--told is for pictures"),
        ("things --fault turned 1", "things has no --fault and no --error"),
        ("things --error smudge 1", "things has no --fault and no --error"),
        ("pictures --marks sheet --trust", "--trust is for episodes"),
        ("hidden --marks sheet", "--marks is not for hidden"),
        ("hidden --sharp", "--sharp is not for hidden"),
        ("pictures --seeds 9 8", "--seeds needs two numbers, the smaller one first"),
        ("pictures --marks once --condition warm", "its first picture in the usual"),
        ("episodes --condition even", "knows no light from another side"),
        ("pictures --error noise 8", "would take the noise away"),
        ("pictures --marks sheet_only --phones 1 2 --error lens 1", "Only the first"),
        ("episodes --marks sheet --error base 0.01", "moves the marks, not the arm"),
        ("pictures --marks sheet --error base 0.01", "moves the marks, not the arm"),
        ("pictures --error zero 5", "No picture shows the error zero"),
        ("pictures --error height 0.01", "No picture shows the error height"),
        ("pictures --marks sheet --phones 2", "looks at the first picture only"),
    ],
)
def test_an_option_that_would_do_nothing_is_refused(
    marks, words, why, monkeypatch, capsys
):
    monkeypatch.setattr(sys, "argv", ["compare_marks.py", *words.split()])
    with pytest.raises(SystemExit):
        marks.main()
    told = capsys.readouterr()
    assert why in told.err + told.out and "error: " in told.err


@pytest.mark.parametrize("name", ["now", "joined"])
def test_trust_is_refused_where_it_would_do_nothing(
    marks, name, monkeypatch, capsys, tmp_path
):
    """The released sense() has none of the checks that --trust leaves out."""

    def forbidden(*args):
        pytest.fail("It measures, and the table would say that no check was there")

    monkeypatch.setattr(marks, "episode", forbidden)
    words = ["compare_marks.py", "episodes", "--trust", "--marks", "sheet", name]
    monkeypatch.setattr(sys, "argv", [*words, "--out", str(tmp_path)])
    with pytest.raises(SystemExit):
        marks.main()
    assert "not now or joined" in capsys.readouterr().err


@render
def test_one_sheet_is_enough_for_an_episode(marks, monkeypatch):
    """The judge of the released robot decides. The robot goes to the measured place."""
    asked, plan = [], marks.bins.plan

    def record(observation, *args):
        asked.append(observation)
        return plan(observation, *args)

    monkeypatch.setattr(marks.bins, "plan", record)
    study = marks.Study("sheet")
    row = marks.episode(study, SEED, "camera")
    assert (row["marks"], row["camera"], row["outcome"]) == ("sheet", "now", "success")
    assert row["all"] == 1 and row["center_error_mm"] < 3
    (observation,) = asked
    assert observation.empty == tuple(observation.bins) == (1, 2, 3)  # no real numbers
    true = [place[:2] for place in marks.bin_layout.draw(SEED).bins.values()]
    for place in observation.bins.values():
        assert any(place is floor for floor in study.look.floors)
        assert 0 < min(np.linalg.norm(np.subtract(true, place), axis=1)) < 0.001


@pytest.mark.parametrize("what", ["pictures", "things", "episodes"])
@pytest.mark.parametrize("before", [0, 2])
def test_a_run_that_breaks_off_at_once_leaves_no_empty_file(
    marks, monkeypatch, tmp_path, what, before
):
    """It would look like a result. The rows before a later break stay."""
    words = "marks camera table level thing seed bin outcome elapsed_s reason box_mm"
    row = dict.fromkeys(words.split(), "") | {"bins_mm": "", "phones": 1, "bright": 1}
    row |= {"as_empty": 0, "bins": 0, "not_found": 0}
    rows = [row] * before

    def fail(*_):
        if rows:
            return rows.pop()
        raise RuntimeError("no renderer")

    for name in ("compare", "look_inside", "episode"):
        monkeypatch.setattr(marks, name, fail)
    words = ["compare_marks.py", what, "--marks", "sheet_only", "--camera", "s8_here"]
    words += ["--out", str(tmp_path)]
    words += ["--save", str(tmp_path)] if what != "episodes" else []
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(RuntimeError, match="no renderer"):
        marks.main()
    tables = [path.read_text(encoding="utf-8") for path in tmp_path.iterdir()]
    assert [len(text.splitlines()) for text in tables] == [1 + before] * (before > 0)


def test_a_line_names_the_files_that_began_the_run(marks, monkeypatch, tmp_path):
    """Somebody may change one of them while it goes on for an hour."""
    asked = []
    monkeypatch.setattr(marks, "versions", lambda: asked.append("asked") or {})
    monkeypatch.setattr(marks, "hidden_cells", lambda seeds: asked.append("rows") or [])
    words = ["compare_marks.py", "hidden", "--out", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", words)
    marks.main()
    assert asked == ["asked", "rows"]


def test_a_phone_that_sees_more_than_the_first_camera_is_refused(marks, monkeypatch):
    """Its picture gets the lens of that one, so its edges would be lost."""
    first = marks.CAMERAS["s8_here"]["fovy_deg"]
    front = marks.PHONES["front"] | {"fovy_deg": first + 1}
    with marks.lens(marks.CAMERAS["s8_here"]):
        image = np.zeros((marks.blocks.HEIGHT, marks.blocks.WIDTH, 3), np.uint8)
        with pytest.raises(ValueError, match="sees more than the first"):
            marks.shapes.same_lens(image, marks.matrix(front))
    marks.Study("sheet_only", "s8_here", phones=2)  # the present one has the same lens
    monkeypatch.setitem(marks.PHONES, "front", front)
    marks.Study("sheet_only", "s8_here")  # nobody uses it here
    with pytest.raises(ValueError, match="A phone sees more than the first camera"):
        marks.Study("sheet_only", "s8_here", phones=3)


@render
def test_nothing_has_to_be_made_for_the_bins(marks):
    """The plates beside them only held the rim marks. Without them the box may slide
    along there, and everything is found as before."""
    study = marks.Study("bare", "s8_here", table="white", phones=3, photo=True)
    row = marks.compare(study, SEED, "camera")
    assert (row["reason"], row["found"], row["wrong"]) == ("", 3, 0)
    assert max(errors(row)) < 2
    other = marks.Study("sheet_only", "s8_here", table="white", phones=3, photo=True)
    marks.compare(other, SEED, "camera")
    for number in marks.bins.BIN_IDS:
        gone, there = (one.model.geom(f"tab_{number}") for one in (study, other))
        assert gone.rgba[3] == gone.contype[0] == gone.conaffinity[0] == 0
        assert there.rgba[3] == there.contype[0] == 1


@render
@pytest.mark.parametrize("level", [1, 5])
def test_one_sheet_and_three_phones_are_enough_from_the_first_to_the_last_level(
    marks, level
):
    """On the white table of the real robot. Nothing is printed but that sheet."""
    study = marks.Study("sheet_only", "s8_here", table="white", level=level, phones=3)
    study.photo = True
    row = marks.episode(study, SEED, "camera")
    assert (row["outcome"], row["reason"], row["all"]) == ("success", "", 1)
    assert (row["phones"], row["level"], row["table"]) == (3, level, "white")
    assert row["center_error_mm"] < 5 and study.look.sure == 3
    assert len(study.look.floors) == (1 if level == 1 else 3)


@render
def test_only_the_judge_knows_where_the_bins_are(marks, monkeypatch):
    """A robot that sees every floor 45 mm beside its bin does not notice it."""
    find, beside = marks.find_patterns, np.array([0, 0.0045])
    monkeypatch.setattr(
        marks, "find_patterns", lambda *args: [spot + beside for spot in find(*args)]
    )
    study = marks.Study("sheet")
    row = marks.compare(study, SEED, "camera")
    assert (row["reason"], row["found"], row["wrong"]) == ("", 3, 0)
    beside *= 10
    row = marks.compare(study, SEED, "camera")  # the judge allows 5 mm
    assert (row["reason"], row["found"], row["wrong"]) == ("", 0, 3)
    assert errors(row)[1:] == pytest.approx([45] * 3, abs=1)
    row = marks.episode(study, SEED, "camera")
    assert row["outcome"] == "failure" and row["bin"] in marks.bins.BIN_IDS


def test_a_retry_goes_to_the_measured_place_and_to_no_other(marks):
    """The numbers of two pictures have nothing to do with each other, and the true
    place of the bin must not help."""
    study, asked = marks.Study("sheet"), []
    study.model = marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
    sixth, seventh, eighth = map(np.array, marks.bins.TASK["sites_m"])

    def released_plan(observation, target, tower, area, room):
        asked.append(target)
        return target or 1, "moves"

    def plan(target, *places):
        numbered = dict(enumerate(places, 1))
        seen = marks.bins.Observation(None, None, numbered, tuple(numbered))
        return study.plan(seen, target, True, None)

    study.released = {"plan": released_plan, "build": marks.bins.build}
    study.goal = eighth
    study.build(marks.TAG, marks.bins.BIN_IDS, True, False)  # another episode begins
    with pytest.raises(ValueError, match="Unknown destination"):
        plan(8, eighth)  # it has chosen no place yet
    beside = np.add(eighth, (0.045, 0))
    assert plan(None, beside, sixth) == (8, "moves")
    assert plan(8, sixth, seventh, beside + 0.003) == (8, "moves")
    assert asked == [None, 3]
    # On the other side of the true middle it is nearer to the bin, but not to the goal
    for places in ((), (sixth, seventh), (np.subtract(eighth, (0.020, 0)),)):
        with pytest.raises(ValueError, match="Selected bin is occupied or obscured"):
            plan(8, *places)
    assert len(asked) == 2


def stored_tables(folder="docs/demo/marks"):
    """The tables of this folder, by the name of the file."""
    tables = {}
    for path in (ROOT / folder).glob("*.csv"):
        with path.open(encoding="utf-8", newline="") as stream:
            tables[path.stem] = list(csv.DictReader(stream))
    return tables


def test_the_stored_tables_are_one_run_on_the_seeds_of_the_document():
    """One committed version of the study, and no layout twice or left out. What lies in
    the bins was measured again, after a correction of how it is counted."""
    keys = "marks", "camera", "phones", "table", "level", "condition", "fault", "error"
    keys += "photo", "told", "trusted", "thing", "bright"
    tables = stored_tables()
    hidden = tables.pop("hidden_1000_1099")
    assert {row["layouts"] for row in hidden} == {"100"}
    others = [table for name, table in tables.items() if name != "things"]
    rest = [*hidden, *(row for table in others for row in table)]
    for rows in (rest, tables["things"]):
        ((code, _),) = {(row["code"], row["files"]) for row in rows}
        assert "+" not in code  # nothing was changed after that commit
    for name, table in tables.items():
        groups = {}
        for row in table:
            groups.setdefault(tuple(row.get(key) for key in keys), []).append(row)
        for lines in groups.values():
            seeds = [int(line["seed"]) for line in lines]
            rooms = "side_window", "back_window", "even"
            few = lines[0].get("fault") or "thing" in lines[0]
            few = few or lines[0]["condition"] in rooms
            assert seeds == list(range(460, 470 if few else 490)), name
            if "outcome" in lines[0]:  # and the name of the file says so
                assert name.endswith("_460_489")


def test_the_stored_tables_say_what_the_document_promises():
    """Never a full bin or another place as an empty one, with one sheet and three
    phones. A sheet that lies wrong stops the robot or does no harm."""
    tables = stored_tables()
    pictures = [*tables["pictures"], *tables["told"], *tables["faults"]]
    three = [row for row in pictures if row["phones"] == "3"]
    assert {row["level"] for row in three} == set("12345") and len(three) > 400
    for row in pictures:
        if row["reason"]:
            continue  # the robot stops, so nothing follows from what else it tells
        if row["phones"] == "3" or not row["fault"]:
            assert row["wrong"] == "0"
        if row["phones"] == "3" and row["fault"]:
            assert max(map(float, (row["box_mm"], *row["bins_mm"].split()))) < 2.5
    # From above the near and the far edge of the table are in sight, but not its sides.
    lies = [row for row in tables["faults"] if row["marks"] == "sheet_only"]
    for row in lies:
        _, way, far = row["fault"].split()
        seen = way == "nearer" or (way == "moved" and row["phones"] == "3")
        if seen and (way == "nearer" or float(far) > 0.002):
            assert row["reason"], row
    assert sum("nearer" in row["fault"] for row in lies) == 120
    things = [row for row in tables["things"] if row["phones"] == "3"]
    assert len(things) == 100 and not any(int(row["as_empty"]) for row in things)
    # No place without a bin and no full one, whatever the number of phones
    assert {row["wrong"] for row in tables["things"]} == {"0"}
    begins = "sheet_only_s8_here_phones3", "bare_s8_here_phones3"
    one_sheet = [name for name in tables if name.startswith(begins)]
    assert len(one_sheet) == 11  # and two of them without the plates for the old marks
    for name in one_sheet:
        assert all(row["all"] == "1" for row in tables[name]), name


def test_layouts_that_nobody_had_opened_end_as_well():
    """The study was repaired after its first results and then ran on the same layouts.
    These ones were new to its last version. The document tells the same counts."""
    tables = stored_tables("docs/demo/marks/new_seeds")
    rows = [row for table in tables.values() for row in table]
    ((code, _),) = {(row["code"], row["files"]) for row in rows}
    assert "+" not in code  # nothing was changed after that commit
    kept, far = {}, {}
    for table in tables.values():
        assert [int(row["seed"]) for row in table] == list(range(8030, 8060))
        ((marks_, phones, level, *rest),) = {
            (*(row[key] for key in ("marks", "phones", "level", "table", "condition")),)
            for row in table
        }
        assert rest == ["white", "camera"]
        kept[marks_, phones, level] = sum(row["all"] == "1" for row in table)
        errors = [row["center_error_mm"] for row in table if row["center_error_mm"]]
        far[marks_, level] = max(map(float, errors))
    kinds = ("now", "1"), ("sheet_only", "3")
    assert kept == {(*kind, level): 30 for kind in kinds for level in "12345"}
    for level in "12345":  # the bar that was set before the first results
        assert far["sheet_only", level] <= far["now", level] + 0.5


def almost(new, old, least):
    """The same line of a table. Another graphics driver draws the edges a little
    differently, hence the tolerance."""
    new = {key: str(value) for key, value in new.items()}
    assert new.keys() == old.keys()
    near = {"camera_mm", "camera_deg", "box_mm", "box_deg", "bins_mm"}
    for key in old.keys() - near - {"code", "files"}:
        assert new[key] == old[key], key
    for key in near:
        told, before = ([*map(float, line[key].split())] for line in (new, old))
        assert told == pytest.approx(before, abs=0.5), key
    return min(float(old[key]) for key in ("box_mm", "camera_mm")) > least


@render
def test_a_stored_line_comes_out_again(marks):
    """Sheets that lie wrong, so that the errors are far from zero."""
    for wanted, study in (
        (
            {"marks": "joined", "fault": "fault turned 1"},
            marks.Study("joined", "now", ("turned", 1), table="white", photo=True),
        ),
        (
            {"marks": "sheet_only", "phones": "3", "fault": "fault moved 0.002"},
            marks.Study(
                "sheet_only",
                "s8_here",
                ("moved", 0.002),
                table="white",
                phones=3,
                photo=True,
            ),
        ),
    ):
        wanted |= {"seed": "460"}
        rows = stored_tables()["faults"]
        (old,) = (row for row in rows if wanted.items() <= row.items())
        assert almost(marks.compare(study, 460, "camera"), old, least=1.5)
