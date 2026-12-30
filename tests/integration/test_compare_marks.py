"""docs/fewer_marks.md: a study of the released robot, which a bad reference stops."""

import csv
import os
import sys
from itertools import groupby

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
    """Give the boxes that already stand in the bins another colour, for compare()."""

    def boxes(brightness):
        arrange = marks.bin_layout.arrange

        def arrange_and_paint(model, layout):
            arrange(model, layout)
            for number in layout.occupied:
                model.geom(f"stored_{number}").rgba[:3] = brightness

        monkeypatch.setattr(marks.bin_layout, "arrange", arrange_and_paint)

    return boxes


def errors(row):
    """Of the box and of every empty bin in a line of the table, in mm."""
    return [float(row["box_mm"]), *map(float, row["bins_mm"].split())]


def look(marks, seed, change=None, condition="camera", tower=True):
    """What the program that is active now makes of one layout: picture, observation."""
    bins, layout = marks.bins, marks.bin_layout.draw(seed, condition)
    model = bins.build(marks.TAG, bins.BIN_IDS, True, False, layout.occupied)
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
    "joined": ({1, 2, 3, 4, 5, 6, 7, 8}, 3),
    "sheet": ({1, 2, 3, 4}, 3),
    "large": ({9}, 3),
    "diagonal": ({1, 3}, 3),
    "sheet_only": ({1, 2, 3, 4}, 0),
    "once": (set(), 3),
}


@render
@pytest.mark.parametrize("name", SHOWN)
def test_the_picture_shows_only_the_marks_of_its_set(marks, name):
    """Otherwise the study would praise a set for marks that should be away."""
    with marks.Study(name, trust=True).running() as study:
        picture, seen = look(marks, SEED)
        read = marks.blocks.find_markers(picture, marks.WORDS)
        gray = cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY)
        pose = study.pose_from(picture)
        floors = marks.find_patterns(gray, pose)
        middle = np.array([[*marks.SETUP["reference_m"], marks.pick.DESK]])
        ((x, y),) = np.rint(marks.blocks.in_picture(pose, middle)).astype(int)
    assert (read.keys(), len(floors)) == SHOWN[name]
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

    for name in ("number", "calibrate"):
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
        marks.bins: ("build", "sense"),
        marks.blocks: ("WIDTH", "HEIGHT", "FOVY", "K"),
        marks.bin_capture: ("WIDTH", "HEIGHT", "K"),
        marks.bin_errors: ("WIDTH", "HEIGHT", "K", "prepare"),
        marks.pick: ("WIDTH", "HEIGHT", "load_spec"),
    }
    own = {(m.__name__, n): getattr(m, n) for m in names for n in names[m]}
    own |= {("settings", "desk_xy_m"): marks.pick.TASK["desk_xy_m"]}
    finger = "smudge_px", "smudge_blur_px"
    return own | {("settings", n): marks.bin_errors.SETUP[n] for n in finger}


@pytest.mark.parametrize("name", ["sheet", "joined"])
def test_after_a_run_that_broke_off_everything_is_as_released(marks, name):
    before, matrix = released(marks), marks.blocks.K.copy()
    study = marks.Study(name, "near")
    with pytest.raises(RuntimeError, match="broke off"), study.running():
        inside = released(marks)
        marks.bins.build(marks.TAG, marks.bins.BIN_IDS, True, False)
        assert marks.pick.load_spec is before["pick_place", "load_spec"]
        raise RuntimeError("broke off")
    exchanged = {name for name in before if inside[name] is not before[name]}
    kept = {("pick_place", "load_spec")}
    if name == "sheet":  # only the released sense() has to be told where the marks are
        kept.add(("settings", "desk_xy_m"))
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


FAULTS = {  # of a reference: what the robot says instead of a wrong grasp
    ("joined", "corner", 0.02): "Missing marker IDs",
    ("joined", "smudge", 8): "Missing marker IDs",
    ("joined", "turned", 180): "Rim marker is not aligned",
    ("sheet", "corner", 0.02): "Reference not read",
    ("sheet", "smudge", 8): "Reference not read",
    ("sheet", "turned", 1): "Reference turned or of a wrong size",
    ("sheet", "turned", 180): "Reference or camera in a wrong place",
    ("sheet", "shrunk", 0.03): "Reference turned or of a wrong size",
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
        assert look(marks, SEED, condition="layout")[1].empty == (6, 7, 8)
        with pytest.raises(ValueError, match=r"^Camera moved: table edge"):
            look(marks, SEED, condition="camera")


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


@pytest.mark.parametrize(("reference", "limit"), [("sheet", 1), ("large", 2)])
def test_one_wrong_corner_is_noticed_or_does_no_harm(marks, reference, limit):
    """No rendering: the corners follow from a camera pose, and the table is drawn."""
    blocks, bins, pick = marks.blocks, marks.bins, marks.pick
    area, corners = marks.default_workspace(), marks.measured(reference)
    camera, noise = marks.CAMERAS["now"], np.random.default_rng(0)
    true = marks.hung(camera)
    (left, right), (near, far) = zip(area.lower, area.upper, strict=True)
    table = [(left, near), (right, near), (right, far), (left, far)]
    white = np.full((blocks.HEIGHT, blocks.WIDTH, 3), (90, 100, 120), np.uint8)
    pixels = blocks.in_picture(true, np.array([(*xy, area.top) for xy in table]))
    cv2.fillConvexPoly(white, np.rint(pixels).astype(np.int32), (255, 213, 161))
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
            if marks.doubt(pose, found, corners, camera, white):
                noticed += 1
                continue
            told = blocks.on_plane(pose, blocks.in_picture(true, places), height)
            error = np.linalg.norm((told - places)[:, :2], axis=1).max()
            assert 1000 * error < limit, (pixels_off, way)
    assert noticed >= 4 * 12  # from two pixels on


@render
def test_only_the_tower_is_picked_and_only_an_empty_bin_is_used(marks):
    """Without mark 5 the colour and the height of the outline have to tell it."""

    def grey(model):
        model.geom("box").rgba[:3] = 0.5

    def away(model):  # somebody took the tower, but the boxes in the bins look the same
        for name in ("box", "support"):
            model.geom(name).rgba[3] = 0

    for name in ("sheet", "sheet_only"):  # with a pattern on every floor and without
        with marks.Study(name).running() as study:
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
        marks.leave_one_box(model)
        start = model.joint("stored_6_free").qposadr[0]
        for pose in (model.qpos0, *model.key_qpos):
            pose[start : start + 3] = 0.22, -0.2, marks.pick.DESK + 0.02

    with (
        marks.Study("sheet").running(),
        pytest.raises(ValueError, match="2 boxes look like the one to pick"),
    ):
        look(marks, FULL, add_another, tower=False)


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
@pytest.mark.parametrize(("name", "taken"), [("sheet", 0), ("sheet_only", 3)])
def test_a_white_box_hides_in_a_bin_without_a_pattern(marks, name, taken, paint):
    """The reason to keep the checkerboards in the bins. The table counts it."""
    paint(0.95)
    row = marks.compare(marks.Study(name), FULL, "camera")
    assert (row["full_as_empty"], row["found"], row["empty_bins"]) == (taken, 0, 0)


@render
@pytest.mark.parametrize("table", ["white", "grey"])
def test_the_box_without_a_mark_needs_a_wooden_table(marks, table):
    """The study knows the table by its wooden colour. Marks need no colour."""
    for name in ("now", "joined"):
        row = marks.compare(marks.Study(name, table=table), SEED, "camera")
        assert (row["reason"], row["found"]) == ("", 3)
    with (
        marks.Study("sheet", table=table).running(),
        pytest.raises(ValueError, match="0 boxes look like the one to pick"),
    ):
        look(marks, SEED)


@render
@pytest.mark.parametrize(
    ("seed", "tiers"), [(FULL, (1, 1)), (FULL, (1, 2)), (FULL, (2, 1)), (STEEP, (2, 1))]
)
def test_a_wrong_number_of_tiers_is_noticed_without_mark_5(marks, seed, tiers):
    """A single box looks like those in the bins. The wood around it tells it."""
    row = marks.compare(marks.Study("sheet"), seed, "camera", tiers=tiers)
    if tiers[0] == tiers[1]:
        assert row["reason"] == "" and row["box_mm"] < 1
    else:
        assert row["reason"] == "0 boxes look like the one to pick"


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
    assert (row["empty_bins"], row["found"], row["full_as_empty"]) == (3, 2, 0)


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
    true = marks.bin_layout.draw(SEED).bins
    for number, place in observation.bins.items():
        assert any(place is floor for floor in study.look.floors)
        assert 0 < np.linalg.norm(place - true[number][:2]) < 0.001


def stored_tables():
    """docs/demo/marks, by the name of the file."""
    tables = {}
    for path in (ROOT / "docs/demo/marks").glob("*.csv"):
        with path.open(encoding="utf-8", newline="") as stream:
            tables[path.stem] = list(csv.DictReader(stream))
    return tables


def test_the_stored_tables_are_one_run_on_the_seeds_of_the_document():
    """One committed version of the study, and no layout twice or left out."""
    keys = "marks", "camera", "table", "fault", "condition", "error", "photo"
    keys += "tiers", "told", "trusted"
    tables = stored_tables()
    hidden = tables.pop("hidden_1000_1099")
    assert {row["layouts"] for row in hidden} == {"100"}
    rows = [row for table in tables.values() for row in table]
    ((code, _),) = {(row["code"], row["files"]) for row in (*hidden, *rows)}
    assert "+" not in code  # nothing was changed after that commit
    for name, table in tables.items():
        for _, own in groupby(table, lambda row: [row.get(key) for key in keys]):
            lines = list(own)
            seeds = [int(line["seed"]) for line in lines]
            first, last = seeds[0], seeds[-1]
            assert first in (400, 430) and seeds == list(range(first, last + 1)), name
            assert len(seeds) == (10 if lines[0]["fault"] else 30), name
            if "outcome" in lines[0]:  # and the name of the file says so
                assert name.endswith(f"_{first}_{last}")
    pictures = [row for row in rows if "full_as_empty" in row]
    assert len(pictures) > 2000 and not any(int(r["full_as_empty"]) for r in pictures)


@render
def test_a_stored_line_comes_out_again(marks):
    """A sheet that lies 1 degree turned, so that its errors are far from zero.

    Another graphics driver draws the edges a little differently, hence the tolerance.
    """
    wanted = {"marks": "sheet", "camera": "now", "fault": "turned 1", "seed": "400"}
    (old,) = (row for row in stored_tables()["faults"] if wanted.items() <= row.items())
    study = marks.Study("sheet", "now", ("turned", 1), trust=True, photo=True)
    row = marks.compare(study, 400, "camera")
    new = {key: str(value) for key, value in row.items()}
    assert new.keys() == old.keys()
    near = {"camera_mm", "camera_deg", "box_mm", "box_deg", "bins_mm"}
    for key in old.keys() - near - {"code", "files", "reason"}:
        assert new[key] == old[key], key
    assert new["reason"].split(":")[0] == old["reason"].split(":")[0]
    for key in near:
        told, before = ([*map(float, line[key].split())] for line in (new, old))
        assert told == pytest.approx(before, abs=0.5) and min(told) > 0.5, key
