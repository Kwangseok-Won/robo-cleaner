"""docs/pilot.md: an error of the real world changes what it says and nothing else."""

import csv
import json
import os
import sys
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

NAMES = ("noise", "lens", "zero", "base", "soft", "mass", "worn", "height", "smudge")
NAMES += ("play", "late", "push", "together", "uneven")
CONFIG = load_config()
POSTURES = CONFIG["posture_rad"]
ARM = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
SIX = (*ARM, "gripper")
MOVES = {"unfold": 1.5, "prepare": 1.0, "approach": 1.0, "descend": 0.6, "close": 0.4}
MOVES |= {"hold": 0.1, "lift": 0.6, "carry": 1.2, "lower": 0.6, "release": 0.3}
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def modules():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import bin_errors
        import eval30
    return bin_errors, eval30


def first_event():
    """What the controller read from the first photograph, and what it chose."""
    event = json.loads(Path("logs/events.jsonl").read_text().splitlines()[0])
    return [event[key] for key in ("event", "bins", "empty", "bin_id")]


@pytest.fixture(scope="module")
def plain(modules, tmp_path_factory):
    """Seed 1003 without any error: its line of the table and its first event."""
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(tmp_path_factory.mktemp("plain"))
        return modules[1].evaluate(1003, "layout"), first_event()


@render
@pytest.mark.parametrize("name", NAMES)
def test_no_error_gives_the_same_episode(modules, plain, tmp_path, monkeypatch, name):
    errors, table = modules
    assert tuple(errors.ERRORS) == NAMES
    monkeypatch.chdir(tmp_path)
    row = table.evaluate(1003, "layout", (name, 0.0))
    changed = {key for key in row if row[key] != plain[0][key]}
    assert changed == {"episode_id", "error"} and row["error"] == f"{name} 0"


@render
def test_several_errors_reach_the_episode_and_its_line(
    modules, plain, tmp_path, monkeypatch, capsys
):
    """All of them have size 0 here, so the rest of the line must stay. The option may
    also come once for every error."""
    _, table = modules
    monkeypatch.chdir(tmp_path)
    words = ["zero", "0", "play", "0", "push", "0", "noise", "0"]
    seeds = ["--seeds", "1003", "1003"]
    options = ["--error", *words[:4], "--error", *words[4:]]
    monkeypatch.setattr(sys, "argv", ["eval30.py", *seeds, *options])
    table.main()
    path = Path(f"results/eval/layout_1003_1003_{'_'.join(words)}.csv")
    with path.open(encoding="utf-8", newline="") as stream:
        (row,) = csv.DictReader(stream)
    changed = {key for key in row if row[key] != str(plain[0][key])}
    assert changed == {"episode_id", "error"} and row["error"] == " ".join(words)
    assert f"condition layout {row['error']}\n" in capsys.readouterr().out


@render
def test_the_arm_is_another_one_but_nobody_tells_the_controller(
    plain, tmp_path, monkeypatch, capsys
):
    """Play, delay and push act in a whole episode. The photograph does not tell."""
    monkeypatch.chdir(tmp_path)
    bins, _ = run._experiment()
    observe = bins.BinRecord.observe
    models, starts, forces = [], [], []

    def look(self, stage, model, data):
        models.append(model)
        if data.time == 0:
            starts.append([data.joint(f"{name}_play").qpos[0] for name in ARM[1:]])
        if data.xfrc_applied.any():  # it acted in the step that has just ended
            forces.append((stage, data.time, data.xfrc_applied.copy()))
        return observe(self, stage, model, data)

    monkeypatch.setattr(bins.BinRecord, "observe", look)
    error = "play 0.25 late 20 push 10"
    words = ["run.py", "--seed", "1003", "--condition", "layout"]
    words += ["--error", "play", "0.25", "late", "20", "--error", "push", "10"]
    monkeypatch.setattr(sys, "argv", words)
    assert run.cli() == 0
    summary = json.loads(capsys.readouterr().out)
    assert (summary["error"], summary["outcome"]) == (error, "success")
    assert first_event() == plain[1]

    model = models[-1]
    (hanging,) = starts  # the links already lean on one end of the play
    assert (np.abs(np.rad2deg(hanging)) > 0.24).all()
    joints = {model.joint(i).name for i in range(model.njnt)}
    assert joints >= {f"{name}_play" for name in ARM}
    np.testing.assert_allclose(model.actuator_delay, 0.02)

    stages, times, pushes = (np.array(part) for part in zip(*forces, strict=True))
    working = list(MOVES)[2:9]  # approach to lower
    assert set(stages) <= set(working)
    assert len(times) == round(0.1 / model.opt.timestep)
    np.testing.assert_allclose(np.diff(times), model.opt.timestep)
    gripper = model.body("gripper").id
    assert (pushes == pushes[0]).all()
    assert not np.delete(pushes, gripper, axis=1).any()
    assert not pushes[0, gripper, 2:].any()  # neither up nor a twist
    np.testing.assert_allclose(np.linalg.norm(pushes[0, gripper]), 10)


def build(errors, *error, seed=5):
    """The compiled scene of an episode with these errors."""
    bins = errors.bins
    faults = errors.prepare(seed, *error)
    model = bins.build("apriltag", bins.BIN_IDS, True, False, rebuild=faults.rebuild)
    faults.disturb(model)
    return model


@pytest.mark.parametrize("size", [0.25, 0.5])
def test_the_gears_have_the_play_that_was_asked_for(modules, size):
    """Measured like on a real arm: hold the motors and turn every link to both ends.

    A new joint counts in the unit of the scene, which is not that of so101.xml. Mixing
    them up left 0.02 degrees instead of 1, and the episodes looked plausible.
    """
    errors, _ = modules
    model = build(errors, "play", size)
    model.opt.gravity[:] = 0
    links = model.jnt_bodyid[[model.joint(name).id for name in ARM]]
    ends = []
    for torque in (0.02, -0.02):
        data = errors.bins.start(model)
        for name in ARM:
            data.joint(f"{name}_play").qfrc_applied[:] = torque
        mj.mj_step(model, data, 400)
        mj.mj_forward(model, data)
        turns = data.xmat.reshape(-1, 3, 3)
        below = turns[model.body_parentid[links]].transpose(0, 2, 1)
        motors = np.array([data.joint(name).qpos[0] for name in ARM])
        ends.append((motors, below @ turns[links]))
    (held, one), (still, other) = ends
    np.testing.assert_allclose(held, still, atol=1e-4)
    traces = np.trace(one.transpose(0, 2, 1) @ other, axis1=1, axis2=2)
    play = np.rad2deg(np.arccos((traces - 1) / 2))
    assert (play > 2 * size).all() and (play < 2 * size * 1.03).all(), play
    # The other values of the class "backlash" in so101.xml.
    gears = model.joint("elbow_flex_play")
    assert (gears.damping, gears.armature, gears.frictionloss) == (0.01, 0.01, 0)


def test_play_leaves_the_start_postures_and_the_names_alone(modules):
    errors, _ = modules
    loose, tight = build(errors, "play", 0.5), build(errors)
    assert (loose.nq, loose.nu) == (tight.nq + len(ARM), tight.nu)
    for key, posture in POSTURES.items():
        states = []
        for model in (loose, tight):
            data = mj.MjData(model)
            mj.mj_resetDataKeyframe(model, data, model.key(key).id)
            mj.mj_forward(model, data)
            assert [data.joint(name).qpos[0] for name in SIX] == posture
            assert data.ctrl.tolist() == posture
            states.append(data)
        assert not any(states[0].joint(f"{name}_play").qpos[0] for name in ARM)
        for field in ("xpos", "xquat"):  # of the arm, the boxes and the bins
            np.testing.assert_allclose(*(getattr(d, field) for d in states), atol=1e-12)
    driven = [loose.joint(i).name for i in loose.actuator_trnid[:, 0]]
    assert driven == [loose.actuator(i).name for i in range(loose.nu)] == list(SIX)


def follow(errors, model):
    """The joint angles during a second of rest and a move that takes a second."""
    drive_stage = sys.modules["pick_poc"].drive_stage
    data = errors.bins.start(model)
    angles = []
    for goal in (data.ctrl.copy(), np.array(POSTURES["ready"])):
        for _ in drive_stage(model, data, 1.0, goal, 4):
            mj.mj_forward(model, data)  # like trial(). No time passes in it
            angles.append(data.qpos[:6].copy())
    return np.array(angles)


@pytest.mark.parametrize(("size", "steps"), [(20, 4), (12, 3), (70, 14), (100, 20)])
def test_a_late_servo_does_the_same_only_later(modules, size, steps):
    """The physics counts in steps of 5 ms, so 12 ms become 15. In the numbers of the
    computer 0.07 / 0.005 is a little more than 14, but still 14 steps and not 15."""
    errors, _ = modules
    plain, late = (follow(errors, build(errors, *e)) for e in ((), ("late", size)))
    # Without a memory of the time before, the servos would go to 0 rad at first. With
    # commands that come 100 ms late, that is 19 degrees away from the posture.
    np.testing.assert_array_equal(late[:200], plain[:200])
    np.testing.assert_allclose(late[200 + steps :], plain[200:-steps], atol=1e-9)
    assert np.abs(late - plain).max() > np.deg2rad(1)


def test_the_seed_draws_the_direction_and_the_moment_of_a_push(modules):
    """From the start of approach at 2.5 s to the end of lower at 7.0 s, for 0.1 s."""
    errors, _ = modules
    model = mj.MjModel.from_xml_string(
        '<mujoco><option timestep="0.005"/><worldbody><body name="gripper"><joint/>'
        '<geom size="0.01"/></body></worldbody></mujoco>'
    )
    data = mj.MjData(model)
    times = np.arange(480, 1440) * 0.005

    def forces(seed, size, *others):
        plan = errors.prepare(seed, *others, "push", size).push
        push = plan((stage, seconds, None) for stage, seconds in MOVES.items())
        seen = []
        for data.time in times:
            push(model, data)
            seen.append(data.body("gripper").xfrc_applied.copy())
        return np.array(seen)

    begins, ways = [], []
    for seed in range(1000, 1100):
        seen = forces(seed, 5)
        steps = np.flatnonzero(seen.any(axis=1))
        assert len(steps) == 20 and np.ptp(steps) == 19
        assert (seen[steps] == seen[steps[0]]).all() and not seen[:, 2:].any()
        begins.append(times[steps[0]])
        ways.append(np.arctan2(*seen[steps[0], 1::-1]))
    assert 2.5 - 1e-9 < min(begins) < 2.7 and 6.7 < max(begins) < 6.9 + 1e-9
    assert np.histogram(ways, bins=4, range=(-np.pi, np.pi))[0].min() > 10
    np.testing.assert_allclose(forces(1099, 10), 2 * seen)
    np.testing.assert_array_equal(forces(1099, 5, "zero", 1, "late", 20), seen)


@pytest.mark.parametrize(("seconds", "steps"), [(0.1, 20), (0.005, 1), (0.002, 1)])
def test_a_push_acts_for_at_least_one_step(modules, monkeypatch, seconds, steps):
    """Without one it would stand in the table and nobody would have felt it."""
    errors, _ = modules
    monkeypatch.setitem(errors.SETUP, "push_s", seconds)
    plan = errors.prepare(1003, "push", 10).push
    first, last = plan((*move, None) for move in MOVES.items()).steps(0.005)
    assert last - first == steps


def wrong_zeros(model):
    """In degrees, the way in which the servos make use of them."""
    shift, gain = model.actuator_biasprm[:, 0], model.actuator_gainprm[:, 0]
    return np.rad2deg(shift / gain)


def test_the_older_draws_stay_and_do_not_depend_on_other_errors(modules):
    """docs/demo/day14/ was made with these draws. New errors must not move them."""
    errors, _ = modules
    zeros = [0.976928, -0.221975, 0.780483, 0.155797, 0.349647, 0]
    shift = [-0.000712704, -0.002914113, 0]
    one = {"zero": 0.5, "base": 0.003, "soft": 0.9, "mass": 0.5, "worn": 0.5}
    one |= {"height": -0.001, "play": 0.25, "late": 20}
    together = [part for pair in one.items() for part in pair]
    marker = build(errors).geom("marker_1").pos
    for error in (("zero", 0.5), ("zero", 0.5, "soft", 0.9), together):
        # A soft servo is as wrong about its zero as a stiff one.
        np.testing.assert_allclose(wrong_zeros(build(errors, *error)), zeros, atol=1e-6)
    for error in (("base", 0.003), together):
        moved = build(errors, *error).geom("marker_1").pos - marker
        np.testing.assert_allclose(moved, shift, atol=1e-9)


@pytest.mark.parametrize(
    ("error", "words"),
    [
        ((), ""),
        (("late", 20.0), "late 20"),
        (("late", 20.00001), "late 20.00001"),  # one step of the physics later
        (("height", -0.002, "soft", 0.982), "height -0.002 soft 0.982"),
        (("base", 1e-05), "base 0.00001"),
        (("push", 1234567.0), "push 1234567"),
        (("together", 1), "together 1"),
        (("zero", 0.1 + 0.2), "zero 0.30000000000000004"),
    ],
)
def test_the_words_in_a_table_lead_back_to_the_same_error(modules, error, words):
    errors, _ = modules
    assert errors.label(error) == words
    assert errors.read(words.split()) == error


def test_the_order_of_the_errors_does_not_matter(modules):
    errors, _ = modules
    sizes = {name: 0.3 for name in NAMES if name != "together"}
    sizes |= {"base": 0.003, "height": -0.001}
    models = [
        build(errors, *(part for pair in pairs for part in pair))
        for pairs in (sizes.items(), reversed(sizes.items()))
    ]
    for field in dir(models[0]):
        value = getattr(models[0], field)
        if isinstance(value, np.ndarray):
            other = getattr(models[1], field)
            np.testing.assert_array_equal(value, other, err_msg=field)

    # First the lens, then the chip behind it.
    board = np.indices((480, 640)).sum(axis=0) // 20 % 2 * 200 + 20
    board = np.repeat(board[..., None], 3, axis=2).astype(np.uint8)
    bent = errors.prepare(5, "lens", 1).spoil(board)
    noisy = errors.prepare(5, "noise", 10).spoil(bent)
    for error in (("noise", 10, "lens", 1), ("lens", 1, "noise", 10)):
        np.testing.assert_array_equal(errors.prepare(5, *error).spoil(board), noisy)


def test_together_is_a_share_of_every_error_in_its_list(modules):
    errors, _ = modules
    parts = CONFIG["evaluation"]["together"]
    assert {"zero", "soft", "play", "late", "push"} < parts.keys() < set(NAMES)
    assert all(parts.values())
    assert errors.sizes(("together", 1)) == parts
    half = {name: size / 2 for name, size in parts.items()}
    assert errors.sizes(("noise", 4, "together", 0.5)) == {"noise": 4} | half
    listed = [part for pair in parts.items() for part in pair]
    np.testing.assert_array_equal(
        wrong_zeros(build(errors, "together", 1)), wrong_zeros(build(errors, *listed))
    )


def test_an_encoder_has_the_wrong_zero_and_misses_the_play(modules):
    """It gives the angle that the servo itself compares with its command."""
    errors, _ = modules
    model = build(errors, "zero", 0.5, "play", 0.5, "soft", 0.5)
    data = errors.bins.start(model)
    mj.mj_step(model, data, 400)
    mj.mj_forward(model, data)
    seen = np.rad2deg(errors.encoder(model, data))
    step = 360 / 4096
    np.testing.assert_allclose(seen / step, np.rint(seen / step), atol=1e-9)
    kp, kv = model.actuator_gainprm[:, 0], -model.actuator_biasprm[:, 2]
    felt = (data.actuator_force + kv * data.actuator_velocity) / kp
    felt = np.rad2deg(data.ctrl - felt)
    assert np.abs(seen - felt).max() <= step / 2 + 1e-9

    # For the servos the arm is where they were told to hold it. It is not.
    assert np.abs(seen - np.rad2deg(data.ctrl)).max() < 0.15
    motors = np.rad2deg([data.joint(name).qpos[0] for name in SIX])
    np.testing.assert_allclose(motors - felt, wrong_zeros(model), atol=1e-9)
    play = np.rad2deg([data.joint(f"{name}_play").qpos[0] for name in ARM])
    assert (np.abs(play[1:]) > 0.45).all()  # gravity does not turn the upright axis

    plain = build(errors)
    data = errors.bins.start(plain)
    away = np.rad2deg(errors.encoder(plain, data) - data.qpos[:6])
    assert np.abs(away).max() <= step / 2 + 1e-9


def test_the_load_register_shows_the_torque_of_a_resting_servo(modules):
    """As a share of the full 2.94 N m, with its sign, and in steps of a thousandth.

    A wrong zero and play do not matter, because a servo answers to its own encoder.
    """
    errors, _ = modules
    model = build(errors, "soft", 0.982, "zero", 0.5, "play", 0.5)
    data = errors.bins.start(model)
    data.ctrl[:] = POSTURES["ready"]  # the arm reaches out, so it has to carry itself
    mj.mj_step(model, data, 800)
    mj.mj_forward(model, data)
    assert np.abs(data.actuator_velocity).max() < 1e-3  # the damping is below 0.001
    share, torque = errors.load(model, data), data.actuator_force / 2.94
    np.testing.assert_allclose(1000 * share, np.rint(1000 * share), atol=1e-9)
    step = model.actuator_gainprm[:, 0] * 2 * np.pi / 4096 / 2.94  # of the encoder
    assert (np.abs(share - torque) < step / 2 + 0.0015).all()
    # The two joints that carry the arm work ten times harder than that.
    assert (torque[1:3] < -0.1).all() and step[:5].max() < 0.01


HIDDEN = [("play", 0.5), ("zero", 0.5, "late", 20), ("zero", 0.5, "mass", 1)]


@pytest.mark.parametrize("error", [*HIDDEN, ("together", 1)])
def test_the_first_readings_do_not_give_a_hidden_error_away(modules, error):
    """An arm that goes to its wrong zeros at the start would show every one of them."""
    errors, _ = modules
    assert errors.prepare(5, *error).rested
    model = build(errors, *error)
    data = errors.bins.start(model, rested=True)
    first, load = errors.encoder(model, data), data.actuator_force.copy()
    assert not data.qvel.any() and data.time == 0
    for name in ("box_free", "support_free"):  # the tower waits where it was put
        place = model.joint(name).qposadr[0]
        put = model.key("standby").qpos[place : place + 7]
        np.testing.assert_array_equal(data.joint(name).qpos, put)
    for _ in range(100):
        mj.mj_step(model, data)
        assert np.rad2deg(np.abs(errors.encoder(model, data) - first)).max() < 0.1
        np.testing.assert_allclose(data.actuator_force, load, atol=0.02)
    # What remains is how far the servos give way to the weight that they feel.
    kp = model.actuator_gainprm[:, 0]
    np.testing.assert_allclose(data.ctrl - first, load / kp, atol=np.deg2rad(0.05))


def test_a_single_older_error_starts_as_it_did_in_the_stored_tables(modules):
    errors, _ = modules
    assert errors.prepare(5, "zero", 0.5, "soft", 0.9).rested
    for error in ((), ("zero", 0.5), ("zero", 0.5, "push", 0), ("together", 0)):
        assert not errors.prepare(5, *error).rested
    model = build(errors, "zero", 0.5)
    data = errors.bins.start(model)
    assert [data.joint(name).qpos[0] for name in SIX] == POSTURES["standby"]


def test_the_report_tells_in_which_stages_the_arm_failed(modules, capsys):
    _, table = modules
    kept = dict.fromkeys((*table.CHECKS, "all"), 1)
    row = {"condition": "layout", "error": "play 0.5", "code": "x", "elapsed_s": 8.3}
    row |= {"outcome": "failure", "reason": "Upper box turned", "center_error_mm": 1.0}
    ends = ("lift", "approach", "approach")
    rows = [row | kept | {"seed": 2, "stage": stage, "all": 0} for stage in ends]
    table.report([*rows, row | kept | {"seed": 1, "stage": "", "outcome": "success"}])
    printed = capsys.readouterr().out.splitlines()
    assert printed[-2:] == ["  FAIL 2 x in approach", "  FAIL 1 x in lift"]


def disturbed(errors, name, size, seed=5):
    """The compiled scene before and after, as the fields that may differ."""
    bins = errors.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False)
    fields = (
        "actuator_gainprm",
        "actuator_biasprm",
        "geom_pos",
        "geom_friction",
        "body_mass",
        "body_inertia",
        "body_pos",
    )
    before = {field: getattr(model, field).copy() for field in fields}
    errors.prepare(seed, name, size)[0](model)
    changed = {f for f in fields if (getattr(model, f) != before[f]).any()}
    return model, before, changed


def test_a_wrong_joint_zero_moves_the_arm_joints_only(modules):
    errors, _ = modules
    model, before, changed = disturbed(errors, "zero", 0.5)
    assert changed == {"actuator_biasprm"}
    offsets = np.rad2deg(
        (model.actuator_biasprm - before["actuator_biasprm"])[:, 0]
        / model.actuator_gainprm[:, 0]
    )
    assert (offsets[:5] != 0).all() and np.abs(offsets).max() < 2 and offsets[5] == 0
    twice, start, _ = disturbed(errors, "zero", 1.0)
    np.testing.assert_allclose(
        twice.actuator_biasprm[:, 0] - start["actuator_biasprm"][:, 0],
        2 * (model.actuator_biasprm[:, 0] - before["actuator_biasprm"][:, 0]),
    )


def test_uneven_servos_differ_from_each_other_and_keep_their_zeros(modules):
    errors, _ = modules
    others = "zero", 0.5, "soft", 0.9
    even, uneven, more = (
        build(errors, *others, "uneven", size) for size in (0, 0.2, 0.4)
    )
    share, larger = (
        model.actuator_gainprm[:, 0] / even.actuator_gainprm[:, 0] - 1
        for model in (uneven, more)
    )
    assert share[5] == 0 and np.unique(share).size == 6
    assert 0.1 < np.abs(share).max() <= 0.2
    np.testing.assert_allclose(larger, 2 * share, atol=1e-12)
    stiffness = uneven.actuator_gainprm[:, 0]
    np.testing.assert_allclose(uneven.actuator_biasprm[:, 1], -stiffness)
    np.testing.assert_allclose(wrong_zeros(uneven), wrong_zeros(even))


def test_a_misplaced_arm_shifts_all_desk_markers_together(modules):
    errors, _ = modules
    model, before, changed = disturbed(errors, "base", 0.003)
    assert changed == {"geom_pos"}
    shift = model.geom_pos - before["geom_pos"]
    moved = np.flatnonzero(shift.any(axis=1))
    tags = errors.bins.pick.DESK_TAGS
    assert {model.geom(g).name for g in moved} == {f"marker_{n}" for n in tags}
    np.testing.assert_allclose(np.linalg.norm(shift[moved], axis=1), 0.003)
    assert np.ptp(shift[moved], axis=0).max() < 1e-12


@pytest.mark.parametrize("size", [-0.002, 0.002])
def test_an_arm_at_a_wrong_height_only_moves_its_base(modules, size):
    errors, _ = modules
    model, before, changed = disturbed(errors, "height", size)
    assert changed == {"body_pos"}
    shift = model.body_pos - before["body_pos"]
    (moved,) = np.flatnonzero(shift.any(axis=1))
    assert model.body(moved).name == "base"
    np.testing.assert_allclose(shift[moved], [0, 0, size])


def test_a_heavier_box_is_the_same_as_one_built_that_heavy(modules, monkeypatch):
    """MuJoCo derives how hard a contact pushes back from the mass it compiles."""
    errors, _ = modules
    bins = errors.bins
    model, _, changed = disturbed(errors, "mass", 1.0)
    assert changed == {"body_mass", "body_inertia"}
    build = mj.MjSpec.compile

    def heavier(spec):
        spec.geom("box").mass *= 2
        return build(spec)

    monkeypatch.setattr(mj.MjSpec, "compile", heavier)
    expected = bins.build("apriltag", bins.BIN_IDS, True, False)
    for name in dir(expected):
        value = getattr(expected, name)
        if isinstance(value, np.ndarray) and value.dtype.kind in "fiu":
            np.testing.assert_allclose(
                getattr(model, name), value, rtol=1e-12, err_msg=name
            )


@pytest.mark.parametrize(
    ("name", "size", "field", "factor"),
    [
        ("soft", 0.9, "actuator_gainprm", 0.1),
        ("mass", 0.5, "body_mass", 1.5),
        ("worn", 0.5, "geom_friction", 0.5),
    ],
)
def test_the_size_is_a_share_of_the_true_value(modules, name, size, field, factor):
    errors, _ = modules
    model, before, _ = disturbed(errors, name, size)
    now, then = getattr(model, field), before[field]
    differs = (now != then).any(axis=tuple(range(1, now.ndim)))
    assert differs.any() and not differs.all()
    np.testing.assert_allclose(
        now[differs][then[differs] != 0], factor * then[differs][then[differs] != 0]
    )


def test_noise_and_lens_spoil_only_the_photograph(modules):
    errors, _ = modules
    grey = np.full((480, 640, 3), 128, np.uint8)
    noisy = errors.prepare(5, "noise", 10)[1]
    first, second = noisy(grey), noisy(grey)
    assert abs(first.std() - 10) < 0.5 and (first != second).any()

    dots = grey.copy()
    dots[238:242, 318:322] = dots[20:24, 20:24] = 255
    bent = errors.prepare(5, "lens", 1)[1](dots)
    assert (bent[239:241, 319:321] > 200).all()  # the middle stays
    assert (bent[20:24, 20:24] != dots[20:24, 20:24]).any()  # the corner moves
    assert errors.prepare(5, "zero", 1)[1] is None


def test_a_smudge_softens_one_place_of_every_photograph(modules):
    errors, _ = modules
    rows, columns = np.indices((480, 640)) // 5 % 2
    board = np.repeat((255 * (rows ^ columns))[..., None], 3, axis=2).astype(np.uint8)
    x, y, radius = errors.SETUP["smudge_px"]
    spoil = errors.prepare(5, "smudge", 1)[1]
    seen = spoil(board)
    np.testing.assert_array_equal(seen, spoil(board))
    near = np.s_[y - 10 : y + 10, x - 10 : x + 10]
    assert np.ptp(seen[near].astype(int)) < 0.7 * np.ptp(board[near].astype(int))
    far = np.hypot(*(np.indices((480, 640)) - np.array([y, x])[:, None, None]))
    outside = far > 1.5 * radius
    np.testing.assert_array_equal(seen[outside], board[outside])
    np.testing.assert_array_equal(errors.prepare(5, "smudge", 0)[1](board), board)


WRONG = [
    (("magic", "1"), "Unknown error: magic"),
    (("zero", "-1"), "Size of zero is not from 0 to inf: -1"),
    (("zero", "inf"), "Size of zero is not from 0 to inf: inf"),
    (("zero", "nan"), "Size of zero is not from 0 to inf: nan"),
    (("height", "-inf"), "Size of height is not from -inf to inf: -inf"),
    (("lens", "1.2"), "Size of lens is not from 0 to 1: 1.2"),
    (("soft", "1.2"), "Size of soft is not from 0 to 1: 1.2"),
    (("worn", "1.2"), "Size of worn is not from 0 to 1: 1.2"),
    (("smudge", "2"), "Size of smudge is not from 0 to 1: 2"),
    (("uneven", "1.2"), "Size of uneven is not from 0 to 1: 1.2"),
    (("play", "-0.5"), "Size of play is not from 0 to inf: -0.5"),
    (("late", "nan"), "Size of late is not from 0 to inf: nan"),
    (("zero", "0.5", "magic", "1"), "Unknown error: magic"),
    (("zero", "0.5", "play"), "Every error needs a name and a size"),
    (("push", "5", "zero", "1", "push", "5"), "The same error twice: push"),
    (("together", "1", "play", "0.5"), "The same error twice: play"),
    (("zero", "0.5", "soft", "1"), "soft 1 leaves no servo whose zero could be wrong"),
    (("together", "2"), "Size of soft is not from 0 to 1"),
]
# argparse takes this one for an option when more errors may follow.
OPTION = {(("height", "-inf"), WRONG[4][1]): "unrecognized arguments: -inf"}


@pytest.mark.parametrize(("error", "reason"), WRONG)
def test_a_wrong_error_is_refused_before_writing(tmp_path, monkeypatch, error, reason):
    monkeypatch.chdir(tmp_path)
    sizes = [float(part) if i % 2 else part for i, part in enumerate(error)]
    with pytest.raises(ValueError, match=reason):
        run.main(0, error=tuple(sizes))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        *((error, OPTION.get((error, reason), reason)) for error, reason in WRONG),
        (("zero", "much"), "could not convert"),
        (("zero", "play", "0.5"), "could not convert"),
    ],
)
def test_a_wrong_error_leaves_an_older_table_alone(
    modules, tmp_path, monkeypatch, capsys, error, reason
):
    _, table = modules
    monkeypatch.chdir(tmp_path)
    Path("older.csv").write_text("the only copy", encoding="utf-8")
    words = ["eval30.py", "--out", "older.csv", "--error", *error]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        table.main()
    assert stop.value.code == 2 and reason in capsys.readouterr().err
    assert Path("older.csv").read_text(encoding="utf-8") == "the only copy"
    assert len(list(tmp_path.iterdir())) == 1
