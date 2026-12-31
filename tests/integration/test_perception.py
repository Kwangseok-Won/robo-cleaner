"""U-04: what the robot finds with one phone, one printed mark and nothing else.

Every photograph is drawn anew. The phone hangs and the sheet lies as a person puts them
by eye, so no place is known before.
"""

import ast
import os
import sys
from dataclasses import replace
from functools import cache, lru_cache

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import ArmView
from robo_cleaner.perception import bins as shapes
from robo_cleaner.perception import mark, own_arm, perception

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(ROOT / "scripts")
    import bin_layout
    import multi_bin as bins
    import plain_desk
    from bin_views import illuminate
    from pick_poc import default_workspace

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
AREA = default_workspace()
EDGES = AREA.lower[:2], AREA.upper[:2]
LENS = plain_desk.LENS
NEAR = 0.002  # metres. The box may lie 5 mm beside the middle in the end


@cache
def arm():
    return ArmView()


@lru_cache(maxsize=12)
def draw(seed, change=None, *, by_eye=True, rebuild=None, full=(), quick=False):
    """The scene of a layout, its photograph, what the joints tell, and the layout.

    change(model, data) comes after a person has hung the phone and laid the sheet.
    quick: a smaller part of the lamp, where no test asks about its shadows.
    A photograph is taken once, however many tests look at it. So nobody changes one.
    """
    desk = plain_desk.PlainDesk()
    layout = bin_layout.draw(seed)
    layout = replace(layout, stored={n: layout.bins[n] for n in full})
    model = bins.build(
        "apriltag", bins.BIN_IDS, True, False, full, rebuild=rebuild, plain=desk
    )
    plain_desk.hang_phone(model)
    bin_layout.arrange(model, layout)
    if by_eye:
        plain_desk.by_eye(model, layout, seed)
    data = bins.start(model)
    if change:
        change(model, data)
        mj.mj_forward(model, data)
    with (
        mj.Renderer(model, *desk.size) as renderer,
        pytest.MonkeyPatch.context() as patch,
    ):
        if quick:
            spread = plain_desk.SPREAD[: 2 * plain_desk.DRAWN]
            patch.setattr(plain_desk, "SPREAD", spread)
        photo, joints = desk.photograph(renderer, model, data)
    photo.flags.writeable = False
    return photo, joints, model, layout


def look(photo, joints, tiers=2, lens=LENS):
    return perception.detect(photo, lens, arm().bend(joints), EDGES, tiers)


def places(layout):
    """The true places of the bins, from the left as the robot sees them."""
    return [np.array(layout.bins[number][:2]) for number in (7, 8, 6)]


def heading_of(body):
    return 2 * np.arctan2(body.quat[3], body.quat[0])


@pytest.mark.parametrize("seed", range(1100, 1104))
def test_the_robot_finds_everything_where_it_is(seed):
    """R3 and R4: nobody has measured where the phone hangs and where the sheet lies."""
    photo, joints, model, layout = draw(seed, full=(6,))
    desk = look(photo, joints)
    assert len(desk.bins) == 3 and desk.empty == (1, 2)  # R8: 6 is the right one
    for one, true in zip(desk.bins, places(layout), strict=True):
        assert np.linalg.norm(one.place[:2] - true) < NEAR
    assert "floor look different" in desk.bins[2].why
    x, y, turn = layout.tower
    assert np.linalg.norm(desk.box[:2] - (x, y)) < NEAR
    # The longer side of the box lies across, and it looks the same from both ends
    assert abs(np.sin(desk.box[2] - turn - np.pi / 2)) < np.sin(np.deg2rad(1.5))
    sheet = model.body("sheet")
    assert np.linalg.norm(desk.sheet[:2] - sheet.pos[:2]) < NEAR
    assert abs(desk.sheet[2] - heading_of(sheet)) < np.deg2rad(0.5)
    pose = plain_desk.phone_pose(model)
    assert np.linalg.norm(desk.camera[:3, 3] - pose[:3, 3]) < 0.004


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_the_phone_may_be_turned(turn):
    """R2: the same photograph, with another side of it at the top."""
    photo, joints, _, layout = draw(1100)
    turned = np.rot90(photo, turn // 90).copy()
    height, width = turned.shape[:2]
    lens = replace(LENS, width=width, height=height)
    desk = look(turned, joints, lens=lens)
    for one, true in zip(desk.bins, places(layout), strict=True):
        assert np.linalg.norm(one.place[:2] - true) < NEAR


def test_a_larger_photograph_tells_the_same():
    """The numbers of pixels hold for one size of a metre, whatever the phone gives."""
    photo, joints, _, layout = draw(1100)
    large, lens = perception.resized(photo, LENS, 2)
    desk = look(large, joints, lens=lens)
    for one, true in zip(desk.bins, places(layout), strict=True):
        assert np.linalg.norm(one.place[:2] - true) < NEAR


def all_in_place(desk, layout):
    assert len(desk.bins) == 3
    for one, true in zip(desk.bins, places(layout), strict=True):
        assert np.linalg.norm(one.place[:2] - true) < NEAR
    assert np.linalg.norm(desk.box[:2] - layout.tower[:2]) < NEAR


@pytest.mark.parametrize(
    ("light", "wood"),
    [("warm", False), ("cold", True), ("dim", False), ("dim", True)],
)
def test_other_light_changes_nothing(light, wood):
    """R1 to R7: a warm or a cold lamp, and a quarter of the light."""

    def change(model, _):
        if wood:
            model.geom("desk").rgba[:3] = 0.75, 0.60, 0.45
        illuminate(model, light)

    photo, joints, _, layout = draw(1101, change, full=(8,))
    desk = look(photo, joints)
    all_in_place(desk, layout)
    assert desk.empty == (1, 3)


def test_a_phone_waits_longer_in_little_light():
    """The photograph gets as bright as usual, and more noisy."""
    usual, _, _, _ = draw(1101)
    dim, _, _, _ = draw(1101, lambda model, _: illuminate(model, "dim"))
    bright, dark = (np.percentile(photo.max(axis=2), 75) for photo in (usual, dim))
    assert dark == pytest.approx(bright, rel=0.1)

    def grain(photo):
        return np.abs(np.diff(photo[..., 1].astype(int), axis=1)).mean()

    assert grain(dim) > 1.5 * grain(usual)


@cache
def lamp_at(ahead, aside):
    """So far from the middle of the desk, in metres."""

    def move(model, _):
        middle = model.light_pos[:, :2].mean(axis=0)
        desk = model.geom("desk").pos[:2]
        model.light_pos[:, :2] += np.add(desk, (ahead, aside)) - middle

    return move


LAMPS = [(0.0, 0.0), (1.0, 0.0), (0.0, -1.2), (-0.6, 0.6), (0.5, 0.5)]


@pytest.mark.parametrize("lamp", LAMPS)
def test_a_lamp_may_hang_anywhere_above(lamp):
    """R6: the walls of the bins, the arm and the phone throw their shadows."""
    photo, joints, _, layout = draw(1102, lamp_at(*lamp), full=(7,))
    desk = look(photo, joints)
    all_in_place(desk, layout)
    assert desk.empty == (2, 3)


def test_the_shadows_would_look_like_a_thing_without_the_rule(monkeypatch):
    """R6: so the test above has shadows to look at."""
    monkeypatch.setattr(shapes, "shadow", lambda *_: [])
    seen = [look(*draw(1102, lamp_at(*lamp), full=(7,))[:2]).empty for lamp in LAMPS]
    assert any(empty != (2, 3) for empty in seen)


@pytest.mark.parametrize(
    ("side", "lamp", "bright"),
    [
        ((1, 0), (1.0, 0.0), 0.45),
        ((-1, 0), (1.0, 0.0), 0.45),
        ((0, 1), (0.0, -1.2), 0.45),
        ((0, -1), (0.0, -1.2), 0.15),
    ],
)
def test_a_stick_along_a_wall_is_no_shadow(side, lamp, bright):
    """R6: one that is 8 mm thick, at the wall that is in the shade and at the one
    across from it. In deep shade a grey one looks like the shade, a black one does not.
    """
    away = np.array(side) * (shapes.INNER - 0.009)
    turn = np.pi / 2 if side[0] else 0.0
    stick = put_into(8, (0.090, 0.008, 0.008), [*[bright] * 3, 1], turn, away)
    photo, joints, _, _ = draw(1102, lamp_at(*lamp), rebuild=stick)
    desk = look(photo, joints)
    assert desk.empty == (1, 3) and "floor look different" in desk.bins[1].why


def test_the_phone_may_see_a_far_bin_from_the_side():
    """R6: hung by eye it is 4 cm beside its place. The near walls of that bin hide 8 %
    of its floor, more than in nearly every other layout."""
    photo, joints, _, layout = draw(1238)
    desk = look(photo, joints)
    all_in_place(desk, layout)
    assert desk.empty == (1, 2, 3)


def test_a_bin_between_two_headings_that_are_tried_is_found():
    """R4: it is turned by 2 degrees. The first look with a wrong heading fails there,
    and the right one has to get its turn all the same."""
    photo, joints, _, layout = draw(1169, quick=True)
    all_in_place(look(photo, joints), layout)


def test_a_straight_bin_counts_whichever_headings_led_to_it(monkeypatch):
    """R4: noise may lead the first search astray. The second one is for bins that stand
    askew, and it finds the straight ones on its way."""
    photo, joints, _, layout = draw(1101)
    real, askew = shapes.find, perception.SETUP["bins"]["search_askew"]["turn_deg"]

    def find(view, desk, headings, step):
        return real(view, desk, headings, step) if headings == askew else []

    monkeypatch.setattr(shapes, "find", find)
    all_in_place(look(photo, joints), layout)


@pytest.mark.parametrize("ink", [(0.95, 0.95, 0.95), (0.1, 0.3, 0.8), (0.1, 0.1, 0.1)])
def test_the_arm_may_be_printed_in_another_colour(ink, monkeypatch):
    """R3: it is found by its outline and by its black motors. An arm that is as black
    as they are has only its outline, and the settings have to say so."""

    def paint(model, _):
        for material in range(model.nmat):
            if "so101" in mj.mj_id2name(model, mj.mjtObj.mjOBJ_MATERIAL, material):
                model.mat_rgba[material, :3] = ink

    photo, joints, _, layout = draw(1100, paint, quick=True)
    if max(ink) < 0.3:
        refused(photo, joints, "arm is not where the joints tell|printed mark is")
        monkeypatch.setitem(own_arm.ARM, "printed_black", True)
    all_in_place(look(photo, joints), layout)


@pytest.mark.parametrize(
    ("share", "words"),
    [
        (0.97, "mark is (2.[5-9]|3.[0-5]) % too small"),
        (1.03, "(2.[5-9]|3.[0-5]) % too large"),
    ],
)
def test_a_mark_that_was_printed_in_another_size_is_told(share, words):
    """R3: beside the arm, which has its own size. Every distance would be wrong."""

    def grow(model, _):
        model.geom("sheet_mark").size[:2] *= share

    photo, joints, _, _ = draw(1100, grow, quick=True)
    refused(photo, joints, words)


def test_before_there_is_a_robot_the_sheet_is_the_measure():
    """Without an arm the sheet lies where it should, by the words of the settings."""

    def hide_arm(model, _):
        for body in ("base", *(j for j in arm_bodies(model) if j != "base")):
            model.geom_rgba[model.geom_bodyid == model.body(body).id, 3] = 0

    photo, _, model, layout = draw(1100, hide_arm, quick=True)
    desk = perception.detect(photo, LENS, None, EDGES, 2)
    assert desk.sheet.tolist() == [*mark.MARK["place_m"], 0]
    sheet = model.body("sheet")
    turn, there = heading_of(sheet), sheet.pos[:2]
    for one, true in zip(desk.bins, places(layout), strict=True):
        from_sheet = shapes.turned((true - there)[None], -turn)[0]
        assert np.linalg.norm(one.place[:2] - mark.MARK["place_m"] - from_sheet) < NEAR


def arm_bodies(model):
    """The names of all parts of the arm. The base is their first parent."""
    base, names = model.body("base").id, []
    for number in range(model.nbody):
        body = number
        while body not in (0, base):
            body = model.body_parentid[body]
        if body == base:
            names.append(model.body(number).name)
    return names


def refused(photo, joints, words, **more):
    with pytest.raises(ValueError, match=words):
        look(photo, joints, **more)


def test_the_mark_has_to_be_there_once():
    """R1"""
    photo, joints, _, _ = draw(
        1100, lambda model, _: hide(model, "sheet_mark"), quick=True
    )
    refused(photo, joints, "No printed mark")

    photo, joints, _, _ = draw(1100)
    corners = mark.find(photo)
    left, top = np.floor(corners.min(axis=0)).astype(int) - 25
    right, low = np.ceil(corners.max(axis=0)).astype(int) + 25
    piece = photo[top:low, left:right].copy()
    twice = photo.copy()
    twice[: low - top, -(right - left) :] = piece
    refused(twice, joints, "Two printed marks")

    lost = photo.copy()  # a finger on one corner
    x, y = corners[0].astype(int)
    lost[y - 40 : y + 40, x - 40 : x + 40] = 200
    refused(lost, joints, "No printed mark|bent or covered")

    cut = photo[: int(corners[:, 1].max()) - 5]
    lens = replace(LENS, height=len(cut))
    refused(cut, joints, "No printed mark|cut off", lens=lens)


def hide(model, geom):
    model.geom(geom).rgba[3] = 0


@pytest.mark.parametrize(
    ("above", "tilt", "words"),
    [(0.72, 0, "hangs 7[12].* mm above"), (0.60, -12, "tilted by 12")],
)
def test_a_phone_that_hangs_wrong_is_told(above, tilt, words):
    """R2"""

    def hang(model, _):
        for thing in (model.camera("top"), model.body("phone")):
            thing.pos[2], thing.quat[:] = shapes.DESK + above, tilted(tilt)

    photo, joints, _, _ = draw(1100, hang, by_eye=False, quick=True)
    refused(photo, joints, words)


def tilted(degrees):
    half, turn = np.deg2rad(plain_desk.PHONE["turn_deg"]) / 2, np.empty(4)
    level = np.array([np.cos(half), 0, 0, np.sin(half)])
    mj.mju_mulQuat(
        turn,
        level,
        [np.cos(np.deg2rad(degrees) / 2), np.sin(np.deg2rad(degrees) / 2), 0, 0],
    )
    return turn


@pytest.mark.parametrize(
    "way", [(0.045, 0, 0), (0, -0.045, 0), (0, 0, 13), (0, 0, -13)]
)
def test_the_sheet_may_lie_beside_its_place(way):
    """R3: as far as the robot looks for it."""

    def lay(model, _):
        x, y, turn = way
        sheet, half = model.body("sheet"), np.deg2rad(turn) / 2
        sheet.pos[:2] = np.add(mark.MARK["place_m"], (x, y))
        sheet.quat[:] = np.cos(half), 0, 0, np.sin(half)

    photo, joints, model, layout = draw(1100, lay, by_eye=False, quick=True)
    desk = look(photo, joints)
    assert np.linalg.norm(desk.sheet[:2] - model.body("sheet").pos[:2]) < NEAR
    for one, true in zip(desk.bins, places(layout), strict=True):
        assert np.linalg.norm(one.place[:2] - true) < NEAR


@pytest.mark.parametrize("joint", ["shoulder_pan", "shoulder_lift", "wrist_roll"])
def test_an_arm_that_is_not_where_the_joints_tell_stops_the_robot(joint):
    """R3: somebody has moved the arm by hand, or a servo has lost its zero."""

    def bend(_, data):
        data.joint(joint).qpos[0] += np.deg2rad(25)

    photo, _, _, _ = draw(1100, bend, quick=True)
    standby = bins.pick.CONFIG["posture_rad"]["standby"]
    refused(photo, standby, "The arm is not where the joints tell")


def test_a_bin_that_stands_askew_stops_the_robot():
    """R5"""

    def turn(model, _):
        half = np.deg2rad(20) / 2
        model.body("bin7").quat[:] = np.cos(half), 0, 0, np.sin(half)

    photo, joints, _, _ = draw(1100, turn, quick=True)
    refused(photo, joints, "A bin is not aligned")


def put_into(number, size, rgba, turn=0.0, aside=(0.0, 0.0)):
    """A thing that somebody left in a bin, for draw(rebuild=...)."""

    def rebuild(spec):
        half = np.array(size) / 2
        body = spec.body("bin" if number == 6 else f"bin{number}")
        body.add_geom(
            name="thing",
            type=mj.mjtGeom.mjGEOM_BOX,
            size=half,
            pos=[*aside, shapes.FLOOR + half[2]],
            quat=[np.cos(turn / 2), 0, 0, np.sin(turn / 2)],
            rgba=rgba,
        )

    return rebuild


@pytest.mark.parametrize(
    ("size", "rgba"),
    [
        ((0.090, 0.008, 0.008), [0.1, 0.1, 0.1, 1]),  # a black pen
        ((0.090, 0.008, 0.008), [0.8, 0.1, 0.1, 1]),  # a red one
        ((0.040, 0.030, 0.002), [0.2, 0.5, 0.2, 1]),  # a flat green card
        ((0.050, 0.050, 0.050), [0.82, 0.82, 0.85, 1]),  # a box as white as the bin
    ],
)
def test_a_thing_in_a_bin_is_seen(size, rgba):
    """R6"""
    photo, joints, _, _ = draw(
        1100, rebuild=put_into(8, size, rgba, 0.4, (0.01, -0.01)), quick=True
    )
    desk = look(photo, joints)
    assert desk.empty == (1, 3) and desk.bins[1].why


def test_the_box_has_to_be_there_once():
    """R7"""
    photo, joints, _, _ = draw(
        1100, lambda model, _: (hide(model, "box"), hide(model, "support")), quick=True
    )
    refused(photo, joints, "0 boxes look like the one to pick")

    def second(spec):
        body = spec.worldbody.add_body(pos=[0.30, -0.16, shapes.DESK + 0.04])
        body.add_geom(
            type=mj.mjtGeom.mjGEOM_BOX, size=[0.02, 0.03, 0.04], rgba=[0.1, 0.8, 0.9, 1]
        )

    photo, joints, _, _ = draw(1100, rebuild=second, quick=True)
    refused(photo, joints, "2 boxes look like the one to pick")


def test_a_box_of_another_height_is_not_the_told_one():
    """R7: a tower of two looks larger from above than a single box."""
    photo, joints, _, _ = draw(1100)
    refused(photo, joints, "0 boxes look like the one to pick", tiers=1)


@pytest.mark.parametrize("wrong", ["type", "shape"])
def test_a_photograph_has_to_fit_its_lens(wrong):
    photo = np.zeros((LENS.height, LENS.width, 3), np.uint8)
    photo = photo.astype(float) if wrong == "type" else photo[1:]
    with pytest.raises(ValueError, match="does not fit its lens"):
        perception.detect(photo, LENS, None, EDGES)


def test_the_module_knows_no_simulator_and_no_place():
    """R9: its files import nothing that could tell where something stands."""
    allowed = {"cv2", "numpy", "dataclasses", "functools", "itertools", "robo_cleaner"}
    for file in (ROOT / "src/robo_cleaner/perception").glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module]
                assert not node.module.startswith("robo_cleaner.io"), file.name
            assert {name.split(".")[0] for name in names} <= allowed, file.name
