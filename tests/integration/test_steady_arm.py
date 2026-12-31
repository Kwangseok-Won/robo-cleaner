"""The hook for corrected commands, and the steady arm that needs no learning."""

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

CONFIG = load_config()
SETUP = CONFIG["steady_arm"]
READY = np.array(CONFIG["posture_rad"]["ready"])
CYCLE = CONFIG["control_period_s"]
# The servo of so101.xml: N m per rad, and N m s per rad with the damping of the joint.
KP, DAMPING = 998.22, 2.731 + 0.60
ARM = slice(5)
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def steady():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import eval30  # noqa: F401
        import steady_arm
    return steady_arm


def scene(*error, seed=5):
    """The compiled scene of an episode with these errors, and its start."""
    errors = sys.modules["bin_errors"]
    faults = errors.prepare(seed, *error)
    bins = errors.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False, rebuild=faults.rebuild)
    faults.disturb(model)
    return model, bins.start(model, faults.rested)


def released(model, data, duration, goal, steps):
    """drive_stage() as it was in v0.9.1, before it could correct anything."""
    start = data.ctrl.copy()
    cycles = round(duration / CYCLE)
    for cycle in range(1, cycles + 1):
        u = cycle / cycles
        for step in range(steps):
            if step == 0:
                data.ctrl[:] = start + u * u * (3 - 2 * u) * (goal - start)
            mj.mj_step(model, data)
            yield


def test_without_a_correction_not_one_bit_changes(steady):
    drive_stage = sys.modules["pick_poc"].drive_stage
    model, one = scene("soft", 0.9)
    _, other = scene("soft", 0.9)
    for goal in (READY, READY + 0.1, READY - [0.2, 0.1, 0, 0, 0, 0.5]):
        old = released(model, one, 0.4, goal, 4)
        for _ in zip(old, drive_stage(model, other, 0.4, goal, 4), strict=True):
            for name in ("ctrl", "qpos", "qvel", "actuator_force"):
                assert (getattr(one, name) == getattr(other, name)).all()


def test_a_correction_comes_on_top_of_the_plan_once_per_cycle(steady):
    """Two stages. A constant must not add up, nor reach the jaws or leave the range."""
    drive_stage = sys.modules["pick_poc"].drive_stage
    model, data = scene()
    lean = np.array([0.01, 0, -0.02, 9, 0])  # the wrist cannot go that far
    plans, sent, start = [], [], data.ctrl.copy()
    top = model.actuator_ctrlrange[3, 1]

    def correct(command, speed, acceleration):
        plans.append((command.copy(), speed, acceleration))
        return lean

    for goal in (READY, np.zeros(6)):
        steps = drive_stage(model, data, 0.4, goal, 4, start=start, correct=correct)
        sent.extend(data.ctrl.copy() for _ in steps)
        start = goal
    angles, speeds, bends = (np.array(part) for part in zip(*plans, strict=True))
    assert len(angles) == 40 and len(sent) == 160
    _, other = scene()  # the plan goes on as if there were no correction
    plain = [
        other.ctrl.copy()
        for goal in (READY, np.zeros(6))
        for _ in released(model, other, 0.4, goal, 4)
    ]
    np.testing.assert_allclose(angles, plain[::4], atol=1e-12)
    expected = angles + np.array([0.01, 0, -0.02, 0, 0, 0])
    expected[:, 3] = top
    np.testing.assert_allclose(sent, np.repeat(expected, 4, axis=0), atol=1e-12)
    for inner in (np.arange(1, 19), np.arange(21, 39)):  # not at the kink in between
        slope = (angles[inner + 1] - angles[inner - 1]) / (2 * CYCLE)
        near = 0.01 * np.abs(speeds).max()
        np.testing.assert_allclose(speeds[inner], slope, atol=near)
        bend = (angles[inner + 1] - 2 * angles[inner] + angles[inner - 1]) / CYCLE**2
        np.testing.assert_allclose(bends[inner], bend, atol=1e-6)


@pytest.mark.parametrize(
    "broken",
    [
        [0, 0, np.nan, 0, 0],
        [0, np.inf, 0, 0, 0],
        [0.01] * 4,
        [0.01] * 6,
        [[0.01] * 5],
        0.01,
        None,
        [None] * 5,
        ["0.01"] * 5,
        [0.01 + 1j] * 5,
        [[0.01], [0.01, 0.01]],
        np.linalg.LinAlgError("Singular matrix"),
    ],
)
def test_anything_but_five_numbers_never_reaches_the_arm(steady, broken):
    """np.clip() lets NaN pass, and one number would count for all five joints. NumPy
    drops the imaginary part of a number. The last one has no answer at all."""
    drive_stage = sys.modules["pick_poc"].drive_stage
    model, data = scene()
    answers = [np.full(5, 0.01)] * 3 + [broken]

    def correct(*plan):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    start, steps = data.ctrl.copy(), 0
    with pytest.raises(sys.modules["bin_guard"].MotionError, match="Unsafe correction"):
        for _ in drive_stage(model, data, 0.4, READY, 4, correct=correct):
            steps += 1
            sent = data.ctrl.copy()
    assert steps == 12 and data.time == pytest.approx(3 * CYCLE)
    np.testing.assert_array_equal(data.ctrl, sent)  # still those of the third cycle
    plan = start + 0.15**2 * (3 - 2 * 0.15) * (READY - start)
    plan[ARM] += 0.01
    np.testing.assert_allclose(sent, plan, atol=1e-12)


def test_a_correction_gets_a_copy_of_the_plan(steady):
    """Whatever it does to that, the plan is sent, and the jaws stay as planned."""
    drive_stage = sys.modules["pick_poc"].drive_stage
    model, data = scene()
    plain = scene()[1]

    def spoil(command, speed, acceleration):
        for values in (command, speed, acceleration):
            values[:] = 0
        return np.zeros(5)

    ways = zip(
        drive_stage(model, plain, 0.4, READY, 4),
        drive_stage(model, data, 0.4, READY, 4, correct=spoil),
        strict=True,
    )
    for _ in ways:
        np.testing.assert_array_equal(data.ctrl, plain.ctrl)
    assert data.ctrl[5] == READY[5] != 0


def test_a_correction_that_comes_too_late_is_not_sent(steady):
    """The watch looks before every step, but this one takes longer than it allows."""
    drive_stage, guards = (sys.modules[name] for name in ("pick_poc", "bin_guard"))
    drive_stage, now = drive_stage.drive_stage, [0.0]
    guard = guards.MotionGuard(CONFIG["safety"]["stop_after_s"], clock=lambda: now[0])
    model, data = scene()
    delays = [0.0, CONFIG["safety"]["stop_after_s"] - 0.1, 2.1]

    def correct(*plan):
        now[0] += delays.pop(0)
        return np.zeros(5)

    steps = 0
    with pytest.raises(guards.MotionError, match="command_timeout"):
        for _ in drive_stage(
            model, data, 0.4, READY, 4, before_step=guard.check, correct=correct
        ):
            guard.progress()
            steps += 1
            sent = data.ctrl.copy()
    assert steps == 8 and not delays
    np.testing.assert_array_equal(data.ctrl, sent)


@render
def test_a_broken_controller_ends_the_episode(steady, tmp_path, monkeypatch):
    """In the whole pipeline: a failure with its stage, and not an error."""
    monkeypatch.chdir(tmp_path)
    whole, cycles = steady.SteadyArm.correct, []

    def correct(self, stage, *seen):
        cycles.append(stage)
        broken = cycles.count("descend") == 10
        return whole(self, stage, *seen) * (np.nan if broken else 1)

    monkeypatch.setattr(steady.SteadyArm, "correct", correct)
    row = sys.modules["eval30"].evaluate(1003, "layout", (), ("steady",))
    found = [row[name] for name in ("outcome", "reason", "stage", "R-05", "all")]
    assert found == ["failure", "Unsafe correction", "descend", 1, 0]
    assert row["elapsed_s"] == pytest.approx((len(cycles) - 1) * CYCLE)


LOW = ["height", "-0.002", "play", "0.25"]


@render
def test_after_an_empty_hand_the_jaws_pass_above_the_tower_again(steady):
    """This arm is too low, and its gears are loose. Without the rise the jaws would
    turn the upper box over on their way back.
    """
    bins, errors = run._experiment()[0], sys.modules["bin_errors"]
    plans = []

    def miss(moves):
        plans.append(moves)
        opened = next(goal for stage, _, goal in moves if stage == "descend")
        shut = "close", "hold"
        return [
            (stage, seconds, opened if stage in shut and len(plans) == 1 else goal)
            for stage, seconds, goal in moves
        ]

    fixture = run._fixture(1003, "layout", errors.read(LOW))
    options = run.controller(["steady"])
    *_, metrics = bins.run(tower=True, change_moves=miss, **fixture, **options)
    assert len(plans) == 2 and metrics["max_error_mm"] < 5


def follow(steady, model, data, arm, *stages):
    """Drive some stages like trial(), with the corrections of this arm."""
    drive_stage = sys.modules["pick_poc"].drive_stage
    planned = data.ctrl.copy()
    for stage, duration, goal in stages:

        def correct(*plan, stage=stage):
            return arm(stage, model, data, *plan)

        for _ in drive_stage(
            model, data, duration, goal, 4, start=planned, correct=correct
        ):
            mj.mj_forward(model, data)
        planned = goal


def knows(arm, soft=True):
    """An arm that has already measured its servos, all five of them alike."""
    arm.give, arm.lag, arm.swing = np.full((3, 5), [[0.02], [0.05], [0.001]])
    arm.done, arm.soft = True, soft
    return arm


SIDE = READY + np.deg2rad([8, 2, -5, 0, 5, -20])  # like prepare, away from the boxes
ABOVE = SIDE + np.deg2rad([20, -3, 3, 0, 20, 0])  # like approach
LOOK = ("unfold", 1.5, READY), ("prepare", 1.0, SIDE), ("approach", CYCLE, ABOVE)
HIDDEN = ("zero", 0.5, "play", 0.5)  # what no encoder shows


def test_every_part_adds_what_it_promises_and_never_at_once(steady):
    """With known servos. The torque comes from the potential energy of the arm."""
    arm = steady.SteadyArm()
    data = mj.MjData(arm.model)

    def energy(angles):
        data.qpos[:] = angles
        mj.mj_forward(arm.model, data)
        return 9.81 * arm.model.body_mass.sum() * data.subtree_com[0, 2]

    tiny = 1e-4 * np.eye(6)[ARM]
    weight = [(energy(SIDE + d) - energy(SIDE - d)) / 2e-4 for d in tiny]
    np.testing.assert_allclose(arm.weight(SIDE), weight, atol=1e-6)
    assert max(weight[1:3]) < -0.3 and np.abs(weight)[[0, 3, 4]].max() < 0.02

    speed, bend = np.array([1.0, -2, 3, 0, 1, 9]), np.array([5.0, 0, -4, 2, 0, 9])
    side = np.array([0, -1, -1, *(np.array(weight[3:]) / SETUP["lean_load_nm"])])
    full = {
        "sag": 0.02 * np.array(weight),
        "lag": 0.05 * speed[ARM] + 0.001 * bend[ARM],
        "lean": np.deg2rad(SETUP["lean_deg"]) * side,
        "rise": np.zeros(5),  # only on the way to the box
        "landing": np.zeros(5),  # only at the bin
        "grip": np.zeros(5),  # a part of the plan
    }
    whole = round(SETUP["blend_s"] / CYCLE)
    share = np.minimum(np.arange(1, whole + 6) / whole, 1)
    for parts in (*((part,) for part in steady.PARTS), steady.PARTS):
        arm = knows(steady.SteadyArm(parts))
        plan = np.zeros(5), np.zeros(5), SIDE, speed, bend
        given = [arm.correct("carry", *plan) for _ in share]
        expected = np.outer(share, sum(full[part] for part in parts))
        np.testing.assert_allclose(given, expected, atol=1e-6)


def expected(model, late):
    """Give and lag of every servo, from what the simulation knows and nobody else."""
    stiffness = model.actuator_gainprm[ARM, 0]
    # A command stands still for a cycle, so the servo catches up a part of it.
    left = np.exp(-CYCLE * stiffness / DAMPING)
    return 1 / stiffness, CYCLE * left / (1 - left) + late / 1000


@pytest.mark.parametrize(
    ("soft", "late", "hidden"),
    [(0.9, 0, ()), (0.982, 0, ()), (0.9, 20, HIDDEN), (0.982, 20, HIDDEN)],
)
@pytest.mark.parametrize("uneven", [0, 0.4])
def test_the_arm_measures_how_soft_and_how_late_every_servo_is(
    steady, soft, late, hidden, uneven
):
    model, data = scene("soft", soft, "late", late, "uneven", uneven, *hidden)
    give, lag = expected(model, late)
    if uneven:
        assert np.ptp(give) / give.mean() > 0.4
    arm = steady.SteadyArm()
    follow(steady, model, data, arm, *LOOK)
    assert arm.soft
    # Only the two joints that carry weight can show their give.
    np.testing.assert_allclose(arm.give[1:3], give[1:3], rtol=0.07)
    np.testing.assert_allclose(arm.lag[1:], lag[1:], rtol=0.03, atol=0.004)
    np.testing.assert_allclose(
        arm.lag[0], lag[0], rtol=0.15, atol=0.004
    )  # turned little


def test_a_joint_that_has_not_moved_yet_is_taken_for_one_like_the_others(steady):
    """The shoulder turns in prepare for the first time, not while the arm unfolds."""
    model, data = scene("soft", 0.982, "uneven", 0.4)
    _, lag = expected(model, 0)
    arm = steady.SteadyArm()
    follow(steady, model, data, arm, *LOOK[:1], ("prepare", CYCLE, SIDE))
    first = arm.lag.copy()
    np.testing.assert_allclose(first[1:], lag[1:], rtol=0.1)
    assert min(lag[1:]) < first[0] < max(lag[1:])
    follow(steady, model, data, arm, *LOOK[1:])
    assert abs(arm.lag[0] - lag[0]) < 0.1 * lag[0] < abs(first[0] - lag[0])


@pytest.mark.parametrize("error", [("soft", 0.982), ("soft", 0.9, "late", 20)])
def test_a_joint_that_has_hardly_turned_follows_the_others(steady, error):
    """With one degree in prepare the shoulder alone would come out 30 to 100 ms off."""
    model, data = scene(*error, *HIDDEN)
    _, lag = expected(model, 20 if "late" in error else 0)
    near = SIDE.copy()
    near[0] = READY[0] + np.deg2rad(1)
    arm = steady.SteadyArm()
    follow(steady, model, data, arm, LOOK[0], ("prepare", 1.0, near), LOOK[2])
    np.testing.assert_allclose(arm.lag, lag, atol=0.008)


@pytest.mark.parametrize(("soft", "shoulder"), [(0.982, 1 / 0.018), (0, 0.018)])
def test_the_joints_that_carry_weight_tell_whether_the_arm_is_soft(
    steady, soft, shoulder
):
    """The shoulder carries none, so its own give is little more than a guess."""
    model, data = scene("soft", soft)
    model.actuator_gainprm[0, 0] *= shoulder
    model.actuator_biasprm[0, :2] *= shoulder
    arm = steady.SteadyArm()
    follow(steady, model, data, arm, *LOOK)
    assert arm.soft == (soft > 0)


def test_a_stiff_arm_is_not_taken_for_a_soft_one(steady):
    for error in ((), ("late", 20), HIDDEN, ("soft", 0.7)):
        model, data = scene(*error)
        arm = steady.SteadyArm()
        follow(steady, model, data, arm, *LOOK)
        assert not arm.soft
        assert (arm.give >= 0).all() and arm.give.max() < 2 * SETUP["soft_rad_nm"]


def test_wrong_masses_in_its_own_model_hardly_matter(steady):
    """All of them 20 % too light: the give comes out larger, give * weight does not."""
    raised = []
    for share in (1, 0.8):
        model, data = scene("soft", 0.982)
        arm = steady.SteadyArm()
        arm.model.body_mass[:] *= share
        follow(steady, model, data, arm, *LOOK[:1], ("prepare", CYCLE, SIDE))
        raised.append((arm.give, arm.give * arm.weight(SIDE)))
    (right, sag), (wrong, same) = raised
    assert (wrong[1:3] > 1.2 * right[1:3]).all()
    np.testing.assert_allclose(same[1:3], sag[1:3], rtol=0.03)


@pytest.mark.parametrize(("soft", "missing"), [(0.9, 1.0), (0.982, 6.0)])
def test_the_correction_brings_the_arm_to_its_plan(steady, soft, missing):
    """After prepare the released controller hangs too low, by this many millimetres."""
    tip = sys.modules["pick_poc"].TIP
    stages = ("unfold", 1.5, READY), ("prepare", 1.0, SIDE)
    heights = []
    for parts, size in (((), 0), ((), soft), (("sag", "lag"), soft)):
        model, data = scene("soft", size)
        follow(steady, model, data, steady.SteadyArm(parts), *stages)
        heights.append(1000 * data.site(tip).xpos[2])
    stiff, released, corrected = heights
    assert released < stiff - missing
    assert corrected == pytest.approx(stiff, abs=0.6)


def test_the_lean_lifts_the_tip_by_what_half_the_play_costs(steady):
    """The constant lies between an arm without play and one with +-0.5 degrees."""
    tip = sys.modules["pick_poc"].TIP
    stages = ("unfold", 1.5, READY), ("prepare", 1.0, SIDE)
    heights = {}
    for name, parts, error in (
        ("plain", (), ()),
        ("lifted", ("lean",), ()),
        ("loose", (), ("play", 0.5)),
        ("held", ("lean",), ("play", 0.5)),
    ):
        model, data = scene(*error)
        follow(steady, model, data, steady.SteadyArm(parts), *stages)
        heights[name] = 1000 * data.site(tip).xpos[2]
    assert heights["loose"] < heights["plain"] - 2.5
    assert 1 < heights["lifted"] - heights["plain"] < 2.2
    assert -1.7 < heights["held"] - heights["plain"] < -0.7


def test_it_knows_the_encoders_and_its_commands_only(steady):
    """The same readings with other truths behind them give the same correction."""
    model, data = scene("zero", 0.5, "play", 0.5)
    arm = steady.SteadyArm()
    follow(steady, model, data, arm, ("unfold", 1.5, READY))
    knows(arm)
    plan = SIDE, np.ones(6), np.ones(6)

    def answer():
        arm.share = arm.placed = 0.5
        return arm("lower", model, data, *plan)

    first = answer()
    assert (np.abs(first) > 0).any()
    data.qpos[model.joint("box_free").qposadr[0] :][:14] += 0.1
    data.joint("elbow_flex_play").qpos[:] *= -1
    data.qvel[:] = 3
    data.actuator_force[:] = 1
    data.actuator_velocity[:] = 1
    mj.mj_forward(model, data)
    np.testing.assert_array_equal(answer(), first)
    data.joint("elbow_flex").qpos[:] += 0.1  # once it knows, it goes by its plan
    np.testing.assert_array_equal(answer(), first)


def pose(model, data, angles):
    """The tip, the way it points and the heading of the jaws, on the arm alone."""
    data.qpos[:] = angles
    mj.mj_kinematics(model, data)
    site = data.site(sys.modules["pick_poc"].TIP)
    return site.xpos.copy(), site.xmat.reshape(3, 3).copy()


def test_the_open_jaws_come_in_higher_and_go_down_to_the_planned_place(steady):
    """Straight up, with the same heading. The tool may lean for that, but not much."""
    poc = sys.modules["pick_poc"]
    arm = knows(steady.SteadyArm(("rise",)))
    model, data = arm.model, mj.MjData(arm.model)
    spot, heading = [0.2, -0.08, 0.488], 0.3
    above = poc.waypoint(model, spot, heading, 0.9, workspace=poc.default_workspace())
    begin, axes = pose(model, data, above)
    along = axes.T @ [np.cos(heading), np.sin(heading), 0]  # as the jaws see it

    still = np.zeros(5), np.zeros(5), above, np.zeros(6), np.zeros(6)
    shift = [arm.correct("prepare", *still) for _ in range(30)]
    shift += [arm.correct("approach", *still) for _ in range(5)]
    end, turned = pose(model, data, above + np.append(shift[-1], 0))
    raised = [0, 0, 1000 * SETUP["rise_m"]]
    np.testing.assert_allclose(1000 * (end - begin), raised, atol=0.1)
    x, y, _ = turned @ along
    assert np.arctan2(y, x) == pytest.approx(heading, abs=np.deg2rad(0.1))
    tilt = np.rad2deg(np.arccos((np.trace(turned.T @ axes) - 1) / 2))
    assert 0.5 < tilt < 2

    down = [arm.correct("descend", *still) for _ in range(30)]  # all of it: 0.6 s
    assert (np.diff(np.linalg.norm(down, axis=1)) <= 1e-12).all() and not down[-1].any()
    steps = np.diff([np.zeros(5), *shift, *down], axis=0)
    assert np.abs(steps).max() < np.deg2rad(0.1)  # neither at once nor in one step back
    for stage in ("close", "hold", "lift", "carry", "lower", "release"):
        assert not arm.correct(stage, *still).any()


@pytest.mark.parametrize("side", [-1, 1])
def test_a_soft_arm_brings_the_box_to_the_middle_of_the_bin(steady, side):
    """It undoes the offset of the planner, and what the box makes it give way."""
    poc = sys.modules["pick_poc"]
    arm = steady.SteadyArm(("landing",))
    model, data = arm.model, mj.MjData(arm.model)
    spot, area = [0.075, side * 0.165, 0.43], poc.default_workspace()
    above = poc.waypoint(model, spot, 0.1, 0.34, workspace=area)
    begin, axes = pose(model, data, above)

    # Hang the box on the tip and look where the joints let it go.
    pull = np.zeros(model.nv)
    data.qpos[:] = above
    mj.mj_forward(model, data)
    weight = [0, 0, -9.81 * CONFIG["pick_place"]["box_mass_kg"]]
    body = model.site_bodyid[data.site(poc.TIP).id]
    mj.mj_applyFT(model, data, weight, [0, 0, 0], begin, body, pull)
    hanging, _ = pose(model, data, above + np.append(0.02 * pull[ARM], 0))
    sideways = 1000 * (hanging - begin)[:2]
    assert np.linalg.norm(sideways) > 0.7

    still = np.zeros(5), np.zeros(5), above, np.zeros(6), np.zeros(6)
    for soft in (True, False):
        knows(arm, soft).placed = 0.0
        for stage in ("carry", "lower"):
            shift = [arm.correct(stage, *still) for _ in range(30)]
            if stage == "carry":  # not before the box is over its bin
                assert not np.any(shift)
        steps = np.diff(np.linalg.norm(shift, axis=1), prepend=0)
        assert steps.max() < np.deg2rad(0.1)  # no jump with a box in the jaws
        end, turned = pose(model, data, above + np.append(shift[-1], 0))
        back = [0, -side * 3.5, 0] - np.append(sideways, 0) if soft else np.zeros(3)
        np.testing.assert_allclose(1000 * (end - begin), back, atol=0.1)
        np.testing.assert_allclose(turned, axes, atol=2e-3)


def test_the_jaws_come_down_with_more_room_and_close_around_the_middle(steady):
    """Without the option the plan stays as it was: 2 mm aside until the lift."""
    top_box, pick = sys.modules["top_box"], sys.modules["pick_place"]
    area = sys.modules["pick_poc"].default_workspace()
    arm = pick.arm_model(pick.READY)
    data = mj.MjData(arm)
    spot, yaw = np.array([0.19, -0.08]), np.pi / 2 + 0.1
    observed = spot, yaw, np.array([0.07, -0.17])
    across = np.array([np.cos(yaw - np.pi / 2), np.sin(yaw - np.pi / 2)])
    for room, open_at, closed_at in ((None, 2, 2), (0.004, 4, 0)):
        options = {} if room is None else {"room": room}
        moves = {
            stage: goal
            for stage, _, goal in top_box.plan("bin", 0, observed, area, **options)
        }
        for stage, aside in (
            ("approach", open_at),
            ("descend", open_at),
            ("close", closed_at),
            ("hold", closed_at),
            ("lift", 0),
        ):
            tip, _ = pose(arm, data, moves[stage])
            away = 1000 * (tip[:2] - spot)
            np.testing.assert_allclose(away, -aside * across, atol=1e-3)


@render
def test_the_first_plan_and_a_second_one_get_the_wider_grip(steady, monkeypatch):
    """The option travels from the runner to the plan, also after an empty hand."""
    bins = sys.modules["multi_bin"]
    arm = steady.pick.arm_model(READY)
    data, seen = mj.MjData(arm), []

    def trial(model, _, moves, *rest, replan, steer, **options):
        middle = model.joint("box_free").qpos0[:2]
        for plan in (moves, replan(1)[1]):
            goals = {stage: goal for stage, _, goal in plan}
            for stage in ("descend", "close"):
                tip, _ = pose(arm, data, goals[stage])
                seen.append(1000 * np.linalg.norm(tip[:2] - middle))
        seen.append(steer)
        raise bins.MotionError("seen enough")

    monkeypatch.setattr(bins, "trial", trial)
    for control, asides in (((), [2, 2, 2, 2]), (("steady",), [4, 0, 4, 0])):
        with pytest.raises(bins.MotionError, match="seen enough"):
            bins.run(tower=True, **run.controller(control))
        *found, steer = seen
        np.testing.assert_allclose(found, asides, atol=0.6)  # the camera errs a bit
        assert isinstance(steer, steady.SteadyArm) if control else steer is None
        seen.clear()


@render
def test_an_empty_hand_goes_back_and_tries_again(steady):
    """The way back is planned as well, and the plan is not what was commanded."""
    bins, errors = sys.modules["multi_bin"], sys.modules["bin_errors"]
    plans = []

    def miss_once(moves):
        plans.append(moves)
        if len(plans) == 2:
            return moves
        return [  # the jaws stay as open as they came down
            (stage, seconds, np.append(goal[ARM], 0.7) if stage != "unfold" else goal)
            for stage, seconds, goal in moves
        ]

    soft = errors.prepare(5, "soft", 0.982).disturb
    options = {"arrange": soft, "change_moves": miss_once, **steady.options()}
    _, _, metrics = bins.run(tower=True, **options)
    assert len(plans) == 2 and metrics["max_error_mm"] < 3
    # 17.0 s like v0.9.1, and 0.4 s for the way from the middle of the box to its side.
    assert metrics["time_s"] == 17.4


def test_every_part_can_be_left_out(steady):
    assert steady.options()["steer"].parts == steady.PARTS
    assert steady.options()["room"] == SETUP["room_m"]
    options = steady.options(["sag", "lag"])
    assert (options["steer"].parts, options["room"]) == (["sag", "lag"], None)
    again = steady.options()["steer"]
    assert again is not steady.options()["steer"]  # a new one for every episode


WRONG = [
    (("magic",), "Unknown controller: magic"),
    (("steady", "magic"), "Unknown part of the steady arm: magic"),
]


@pytest.mark.parametrize(("control", "reason"), WRONG)
def test_a_wrong_controller_is_refused_before_writing(
    steady, tmp_path, monkeypatch, capsys, control, reason
):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=reason):
        run.main(0, control=control)
    Path("older.csv").write_text("the only copy", encoding="utf-8")
    words = ["eval30.py", "--out", "older.csv", "--control", *control]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        sys.modules["eval30"].main()
    assert stop.value.code == 2 and reason in capsys.readouterr().err
    assert Path("older.csv").read_text(encoding="utf-8") == "the only copy"
    assert len(list(tmp_path.iterdir())) == 1


def test_two_controllers_are_refused_and_none_of_them_is_dropped(
    steady, tmp_path, monkeypatch, capsys
):
    """The same option twice counts as one list, here as in run.py."""
    monkeypatch.chdir(tmp_path)
    words = ["--control", "steady", "--control", "learned"]
    for main, seeds in (
        (sys.modules["eval30"].main, ["--seeds", "1003", "1003"]),
        (run.cli, ["--seed", "1003"]),
    ):
        monkeypatch.setattr(sys, "argv", ["some.py", *seeds, *words])
        with pytest.raises(SystemExit) as stop:
            main()
        assert stop.value.code == 2
        assert "Unknown part of the steady arm: learned" in capsys.readouterr().err


@render
@pytest.mark.parametrize("error", ["soft 0.982", "height -0.002 play 0.25"])
def test_it_moves_the_box_where_the_released_controller_cannot(
    steady, tmp_path, monkeypatch, capsys, error
):
    """At 1/55 of the stiffness, or too low and loose, v0.9.1 turns the box over."""
    monkeypatch.chdir(tmp_path)
    table = sys.modules["eval30"]
    rows = {}
    for control in ((), ("steady",)):
        words = ["--seeds", "1003", "1003", "--error", *error.split()]
        words += ["--control", *control] if control else []
        monkeypatch.setattr(sys, "argv", ["eval30.py", *words])
        table.main()
        name = "_".join(("layout_1003_1003", *error.split(), *control))
        with Path(f"results/eval/{name}.csv").open(encoding="utf-8") as stream:
            (rows[control],) = csv.DictReader(stream)
    plain, corrected = rows[()], rows[("steady",)]
    assert (plain["outcome"], corrected["outcome"]) == ("failure", "success")
    assert float(corrected["center_error_mm"]) < 3
    assert corrected["control"] == "steady"
    assert "control steady" in capsys.readouterr().out

    # The lines of v0.9.1 have the columns of the stored tables and no other.
    stored = ROOT / "docs/demo/day14/none.csv"
    with stored.open(encoding="utf-8") as stream:
        assert list(plain) == next(csv.reader(stream))
    folder = Path("results/runs") / corrected["episode_id"]
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert summary["control"] == "steady"
