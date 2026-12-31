"""The learned correction: what it may read, how far it goes, and when it is silent."""

import os
import sys
from itertools import pairwise, product

import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

CONFIG = load_config()
SETUP = CONFIG["learned_arm"]
SIDE = np.array([0.42, 0.1, 0.05, 1.4, 0.3, 0.9])  # beside the tower, jaws open
ABOVE = np.array([0.52, 0.15, 0.1, 1.3, 0.4, 0.9])
SIZE = np.array([SETUP["size_m"]] * 3 + [np.deg2rad(SETUP["size_deg"])] * 2)
CHANGE = np.array([SETUP["change_m"]] * 3 + [np.deg2rad(SETUP["change_deg"])] * 2)
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def learned():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import eval30  # noqa: F401
        import learned_arm
        import pick_batch  # noqa: F401
    return learned_arm


def network(learned, scale=0.3, seed=0):
    """Any network. A scale of 0 gives one that always answers 0."""
    rng = np.random.default_rng(seed)
    sizes = (learned.INPUTS, 64, 64, learned.AXES)
    layers = []
    for a, b in pairwise(sizes):
        layers += [scale * rng.normal(size=(a, b)) / 8, scale * rng.normal(size=b) / 8]
    return learned.Net([layer.astype(np.float32) for layer in layers])


def drive(error, seed, options):
    """A whole episode of the pipeline. Everything the physics had after every step."""
    bins, _ = run._experiment()
    fixture = run._fixture(seed, "layout", error)
    shove, trace = fixture.pop("push", None), []

    def push(moves):
        act = shove(moves) if shove else None

        def record(model, data):
            trace.append(np.concatenate([data.ctrl, data.qpos, data.qvel]))
            if act:
                act(model, data)

        return record

    *_, metrics = bins.run(tower=True, push=push, **fixture, **options)
    return np.array(trace), metrics


@render
@pytest.mark.parametrize("below", ["steady", "released"])
def test_with_an_answer_of_zero_the_other_controller_drives_alone(learned, below):
    """To the last bit of all commands and positions, on an arm that is not perfect."""
    error = ("together", 1.0) if below == "steady" else ("soft", 0.9, "push", 10.0)
    options = run.controller(["steady"]) if below == "steady" else {}
    expected, metrics = drive(error, 1005, options)

    options = run.controller(["steady"]) if below == "steady" else {}
    arm = learned.LearnedArm(options.get("steer"), network(learned, 0))
    found, same = drive(error, 1005, options | {"steer": arm})
    assert len(expected) == 1660 and metrics == same
    np.testing.assert_array_equal(found, expected)


def scene(*error, seed=5):
    errors = sys.modules["bin_errors"]
    faults = errors.prepare(seed, *error)
    bins = errors.bins
    model = bins.build("apriltag", bins.BIN_IDS, True, False, rebuild=faults.rebuild)
    faults.disturb(model)
    return model, bins.start(model)


def test_it_reads_nothing_but_encoders_loads_and_commands(learned):
    """The same readings with other truths behind them give the same correction.

    The second arm stands elsewhere, but its zeros are wrong by just as much. Its boxes,
    gears, speeds and torques are others as well.
    """
    errors = sys.modules["bin_errors"]
    net, answers = network(learned), []
    for true in (False, True):
        model, data = scene("zero", 0.5, "play", 0.5, "soft", 0.9)
        motors = model.jnt_qposadr[model.actuator_trnid[:, 0]]
        rng = np.random.default_rng(1)
        shift = np.zeros(6)
        if true:
            shift[:5] = np.deg2rad([3, -2, 4, 1, -5])
            model.actuator_biasprm[:, 0] += model.actuator_gainprm[:, 0] * shift
        arm = learned.LearnedArm(None, net)
        found = []
        for cycle in range(40):
            stage = "prepare" if cycle < 5 else "approach" if cycle < 20 else "lift"
            command = SIDE + (ABOVE - SIDE) * cycle / 40
            data.ctrl[:] = command - 0.01
            data.qpos[motors] = command - 0.02 * rng.random(6) + shift
            if true:  # nothing below may matter
                others = np.setdiff1d(np.arange(model.nq), motors)
                data.qpos[others] = np.random.default_rng(cycle).random(len(others))
                data.qvel[:] = 3
                data.actuator_force[:] = data.actuator_velocity[:] = 2
                data.time = 9.0
                data.xfrc_applied[:] = 5
            found.append(arm(stage, model, data, command, np.ones(6), np.ones(6)))
            if not true:
                shares = errors.load(model, data)
                assert (np.abs(shares) <= 1).all() and shares.any()
        answers.append(found)
    np.testing.assert_array_equal(answers[0], answers[1])
    assert np.abs(answers[0]).max() > np.deg2rad(0.5)


def test_a_sensor_that_errs_changes_the_answer(learned):
    """The test above would also pass for an arm that reads nothing at all."""
    net, answers = network(learned), []
    for joint in (None, *range(6)):
        arm = learned.LearnedArm(None, net)
        model, data = scene()
        data.ctrl[:] = SIDE
        data.qpos[:6] = SIDE
        if joint is not None:
            data.qpos[joint] += np.deg2rad(0.5)
        still = np.zeros(6), np.zeros(6)
        answers.append(arm("close", model, data, SIDE, *still))
    for other in answers[1:]:
        assert np.abs(other - answers[0]).max() > 1e-6


def tip_of(learned, arms, joints):
    """Where the tip is, how the jaws close and how far the tool leans, for one arm."""
    arms.place(np.append(joints, SIDE[5])[None])
    _, _, down = arms.turns[0, arms.site].reshape(3, 3)
    return arms.tip[0].copy(), arms.closing[0].copy(), down


@pytest.mark.parametrize("axis", range(5))
def test_every_answer_moves_the_tip_along_one_axis_and_no_farther(learned, axis):
    """Even an answer that is far too large. The rest of the tool stays as planned."""
    arms = learned.Arms(1)
    correction = learned.Correction(1)
    begin, closing, _ = tip_of(learned, arms, SIDE[:5])
    flat = closing[:2] / np.linalg.norm(closing[:2])
    answer = np.zeros((1, 5))
    answer[0, axis] = 100.0
    shares = np.zeros((1, 6))
    paths = []
    for cycle in range(12):
        correction.look("close", SIDE[None], SIDE[None], SIDE[None], shares)
        if cycle == 11:
            answer[0, axis] = -100.0
        extra = correction.turn(answer)[0]
        end, turned, _ = tip_of(learned, arms, SIDE[:5] + extra)
        way = end - begin
        heading = np.arctan2(turned[1], turned[0]) - np.arctan2(closing[1], closing[0])
        lean = extra[1:4].sum()  # the three joints that bend the arm
        moved = [flat @ way[:2], flat[0] * way[1] - flat[1] * way[0], way[2]]
        paths.append([*moved, heading, lean])
    steps = np.diff([np.zeros(5), *paths], axis=0)
    share = np.abs(np.array(paths)) / SIZE
    assert share[10, axis] == pytest.approx(1, abs=0.03)  # all the way, and there
    assert (np.abs(steps) <= 1.03 * CHANGE + 0.02 * SIZE).all()
    assert share[4:11, [k for k in range(5) if k != axis]].max() < 0.06
    assert np.sign(steps[0, axis]) == -np.sign(steps[11, axis])
    assert abs(steps[0, axis]) == pytest.approx(CHANGE[axis], rel=0.03)


def test_at_the_end_of_its_range_a_joint_sends_the_tip_farther_away(learned):
    """What the documents say about all limits together, on the plans of three layouts.

    High above the tower and the bins the plan has the wrist at the end of its range.
    drive_stage() cuts only what this joint cannot do. The others still make their part.
    """
    corners = np.array(list(product((-1, 1), repeat=5))) * SIZE
    arms, one = learned.Arms(len(corners)), learned.Correction(1)
    low, high = np.array(arms.model.actuator_ctrlrange[:5]).T
    far = {"free": 0.0, "sent": 0.0}
    for seed in (500, 501, 504):
        for stage, _, goal in sys.modules["pick_batch"].planned(seed).moves:
            if stage not in learned.ACTING:
                continue
            one.arms.place(goal[None])
            extra = np.linalg.solve(one.arms.frame()[0], corners.T).T
            postures = np.repeat(goal[None], len(corners), axis=0)
            arms.place(postures)
            planned = arms.tip.copy()
            for kind, ends in (("free", (-9, 9)), ("sent", (low, high))):
                postures[:, :5] = np.clip(goal[:5] + extra, *ends)
                arms.place(postures)
                way = np.linalg.norm(arms.tip - planned, axis=1).max()
                far[kind] = max(far[kind], 1000 * way)
    assert 14 < far["free"] <= 16.1
    assert 30 < far["sent"] <= 37.3


def test_an_axis_that_may_not_move_does_not_spoil_the_others(learned, monkeypatch):
    """0 as a limit, for a network that shifts the tip but does not turn the tool."""
    size, change = SIZE.copy(), CHANGE.copy()
    size[3:] = change[3:] = 0
    monkeypatch.setattr(learned, "SIZE", size)
    monkeypatch.setattr(learned, "CHANGE", change)
    correction = learned.Correction(1)
    for _ in range(3):
        inputs = correction.look("close", *[SIDE[None]] * 3, np.zeros((1, 6)))
        assert np.isfinite(inputs).all()
        correction.turn(np.ones((1, 5)))
    np.testing.assert_allclose(correction.offset[0], 3 * change)


def classical(learned):
    """The classical correction in the place of the network on top of v0.9.1.

    So it moves the tip from the approach on only, and no farther than a network may.
    """
    rival, wanted = sys.modules["steady_arm"].SteadyArm(), []

    def answer(_):
        there = hand.correction.frame @ wanted[-1]
        return (there - hand.correction.offset) / CHANGE

    hand = learned.LearnedArm(None, answer)

    def steer(*cycle):
        wanted.append(rival(*cycle))
        return hand(*cycle)

    return steer


@render
@pytest.mark.parametrize("seed", [1003, 1005])
def test_the_limit_alone_loses_the_softest_arm(learned, monkeypatch, seed):
    """The network on v0.9.1 kept none of these arms. That does not tell what it knows.

    The classical correction saves them all. If it may go no farther than the network,
    it loses them as well. With 16 mm instead of 8 it saves them again.
    """
    bins, _ = run._experiment()
    fixture = {"tower": True} | run._fixture(seed, "layout", ("soft", 0.982))
    with pytest.raises(bins.MotionError, match="Incomplete lift"):
        bins.run(**fixture, steer=classical(learned))
    monkeypatch.setattr(learned, "SIZE", SIZE * [2, 2, 2, 1, 1])
    *_, metrics = bins.run(**fixture, steer=classical(learned))
    assert metrics["max_error_mm"] < 5


def test_it_only_acts_from_the_approach_on_and_lets_go_at_the_end(learned):
    correction = learned.Correction(1)
    readings = SIDE[None], SIDE[None], SIDE[None], np.zeros((1, 6))
    for stage in ("unfold", "prepare"):
        assert correction.look(stage, *readings) is None
        assert not correction.turn(None).any()
    for stage in learned.ACTING:
        inputs = correction.look(stage, *readings)
        assert inputs.shape == (1, learned.INPUTS) and np.isfinite(inputs).all()
        assert correction.turn(np.ones((1, 5))).any()
    before = correction.offset.copy()
    np.testing.assert_allclose(before, SIZE[None])  # as far as it may go
    least = round((SIZE / CHANGE).max())
    ways = []
    while correction.offset.any() and len(ways) < 20:  # no jump at the end
        assert correction.look("settle", *readings) is None
        last = correction.offset.copy()
        correction.turn(None)
        ways.append(np.abs(correction.offset - last)[0])
    assert len(ways) in (least, least + 1)  # one more for what rounding leaves
    assert (np.array(ways) <= CHANGE + 1e-12).all()
    assert not correction.turn(None).any()


def test_with_an_empty_hand_it_goes_back_as_it_came(learned):
    """Every posture of the plan gets the offset that it had on the way to the box.

    It gets there gently, because the open jaws are still around the box at first.
    """
    model, data = scene()
    data.ctrl[:] = data.qpos[:6] = SIDE
    still, down = (np.zeros(6), np.zeros(6)), ABOVE + np.array([0, 0.1, 0.1, 0, 0, 0])
    answers = {"approach": [0.05, 0, 0.1, 0, 0.1], "descend": [0, 0.1, -0.1, 0.1, 0]}
    answers["close"] = [0, 0, 0, 0, 0]
    answers["hold"] = [1.0, 0, 0, 0, 0]  # 2 mm in every cycle
    seen = []
    arm = learned.LearnedArm(None, lambda _: np.array([answers[seen[-1]]]))

    def drive(stage, start, goal, cycles):
        offsets = []
        for k in range(1, cycles + 1):
            seen.append(stage)
            command = start + k / cycles * (goal - start)
            arm(stage, model, data, command, *still)
            offsets.append(arm.correction.offset[0].copy())
            command += 1  # drive_stage() changes this array as well
        return np.array(offsets)

    shut = down - [0, 0, 0, 0, 0, 0.5]
    drive("prepare", SIDE, SIDE, 3)
    way = [drive("approach", SIDE, ABOVE, 20), drive("descend", ABOVE, down, 10)]
    way.append(drive("close", down, shut, 5))
    held = drive("hold", shut, shut, 3)[-1]
    back = drive("retry", shut, down, 40)  # the jaws open
    np.testing.assert_allclose(back, [held] * 40)  # so the last cycle counts, as it is
    back = [drive("retry", down, ABOVE, 10), drive("retry", ABOVE, SIDE, 20)]
    steps = np.abs(np.diff([held, *np.concatenate(back)], axis=0))
    assert (steps <= CHANGE / 10 + 1e-12).all() and steps[0, 0] > 0
    there = np.concatenate(way[:2])[:-1][::-1]
    # Along the closing jaws there are 6 mm to make up. All others follow at once.
    others = np.concatenate(back)[:-1, 1:]
    np.testing.assert_allclose(others, there[:, 1:], atol=1e-9)
    assert np.concatenate(back)[-1, 0] < held[0] - 0.005
    # The second attempt has a way of its own.
    first = drive("prepare", SIDE, SIDE, 9)
    assert not first[-1].any() and len(arm.way) == 9


@render
@pytest.mark.parametrize(
    ("words", "below"),
    [("play 0.5", "released"), ("height -0.002", "released"), ("", "")],
)
def test_one_missed_grasp_does_not_turn_the_box_over(learned, words, below):
    """The hand is empty once. On the way back the jaws pass over the tower again.

    The network used to let go of its offset at once: with the jaws around the box, and
    without the height that a loose or low arm needs above the tower.
    """
    bins, errors = run._experiment()[0], sys.modules["bin_errors"]
    plans = []

    def miss(moves):
        plans.append(moves)
        if len(plans) == 2:
            return moves
        return [
            (s, t, np.append(q[:5], 0.7) if s != "unfold" else q) for s, t, q in moves
        ]

    fixture = run._fixture(1003, "layout", errors.read(words.split()))
    options = run.controller(["learned", *below.split()])
    *_, metrics = bins.run(tower=True, change_moves=miss, **fixture, **options)
    assert len(plans) == 2 and metrics["max_error_mm"] < 5


def test_a_new_episode_remembers_nothing(learned):
    model, data = scene()
    data.ctrl[:] = data.qpos[:6] = SIDE
    still = SIDE, np.zeros(6), np.zeros(6)
    net = network(learned)
    first = learned.LearnedArm(None, net)("close", model, data, *still)
    used = learned.LearnedArm(None, net)
    for _ in range(5):
        last = used("close", model, data, *still)
    assert (last != first).any()
    used.correction.begin()
    np.testing.assert_array_equal(used("close", model, data, *still), first)


def test_a_network_of_another_size_is_refused(learned, tmp_path):
    layers = {f"layer_{k}": layer for k, layer in enumerate(network(learned).layers)}
    good = {"settings": learned.settings("released"), **layers}
    np.savez(tmp_path / "good.npz", **good)
    inputs = np.ones((1, learned.INPUTS), np.float32)
    answer = learned.read(tmp_path / "good.npz", "released")(inputs)
    np.testing.assert_array_equal(answer, network(learned)(inputs))
    np.savez(tmp_path / "bad.npz", **good | {"layer_0": layers["layer_0"][:-1]})
    with pytest.raises(ValueError, match="belongs to another network"):
        learned.read(tmp_path / "bad.npz", "released")


def test_a_network_from_another_controller_is_refused(learned, tmp_path, monkeypatch):
    """Both networks have the same size, so a wrong name would not show otherwise."""
    monkeypatch.setattr(learned, "WEIGHTS", tmp_path)
    for below, other in (learned.BELOW, learned.BELOW[::-1]):
        layers = {f"layer_{k}": one for k, one in enumerate(network(learned).layers)}
        path = tmp_path / f"{below}.npz"
        np.savez(path, settings=learned.settings(other), **layers)
        with pytest.raises(ValueError, match=f"npz was not learned on {below}$"):
            learned.options((below,))
        np.savez(path, settings=learned.settings(below), **layers)
        assert learned.options((below,))["steer"].net.layers[-1].shape == (5,)


@pytest.mark.parametrize(
    ("table", "name", "value", "refused"),
    [
        ("learned_arm", "size_m", 0.016, ["steady", "released"]),
        ("learned_arm", "change_deg", 0.5, ["steady", "released"]),
        ("learned_arm", "unit_m", 0.002, ["steady", "released"]),
        ("learned_arm", "height_m", [0.07, 0.04], ["steady", "released"]),
        ("steady_arm", "lean_deg", 0.2, ["steady"]),
        ("steady_arm", "room_m", 0.0035, ["steady"]),
        ("steady_arm", "a new line", 1.0, ["steady"]),
    ],
)
def test_the_stored_weights_are_refused_with_other_settings(
    learned, monkeypatch, table, name, value, refused
):
    """They were learned with one scale of the inputs and on top of one rival.

    v0.9.1 has no part of the rival, so the weights on top of v0.9.1 stay good then.
    """
    for below in learned.BELOW:
        assert len(learned.read(learned.WEIGHTS / f"{below}.npz", below).layers) == 6
    monkeypatch.setitem(learned.pick.CONFIG[table], name, value)
    for below in learned.BELOW:
        if below not in refused:
            run.controller(["learned", below])
            continue
        reason = rf"{below}\.npz was learned with other values of {name} in \[{table}\]"
        with pytest.raises(ValueError, match=reason):
            run.controller(["learned", below])


def test_a_wrong_place_to_stand_on_is_refused(learned):
    for parts in (["magic"], ["steady", "released"]):
        with pytest.raises(ValueError, match="one of: steady, released"):
            run.controller(["learned", *parts])
