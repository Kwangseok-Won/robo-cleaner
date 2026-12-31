"""Learning: the slopes, the arms that are drawn, the points, and the same run twice."""

import csv
import json
import os
import re
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

SETUP = load_config()["learning"]
RANGES = SETUP["ranges"]
SMALL = {
    "layouts": 2,
    "episodes": 4,
    "shelf": 8,
    "exam": 4,
    "exam_every": 1,
    "turns": 2,
}
SMALL |= {"part": 256, "rounds": 2, "warm_up": 1, "hidden": [8, 8]}
SMALL |= {"hidden_critic": [8, 8]}


render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def school():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import eval30  # noqa: F401
        import learn_correction
    return learn_correction


@pytest.fixture(scope="module")
def plans(school):
    return school.plans_of("steady", 3)


def small_changes(arrays, value):
    """The slopes of a value, found by changing every number a little."""
    for array in arrays:
        slope = np.empty(array.shape)
        for place in np.ndindex(array.shape):
            before, ends = array[place], []
            for step in (1e-6, -1e-6):
                array[place] = before + step
                ends.append(value())
            array[place] = before
            slope[place] = (ends[0] - ends[1]) / 2e-6
        yield slope


def test_the_slopes_are_those_of_the_loss(school):
    """Every parameter, against a small change of it. In 64 bits, to see the numbers."""
    rng = np.random.default_rng(0)
    net = school.fresh((5, 7, 6, 3), rng, 0.5)
    net.layers = [layer.astype(float) for layer in net.layers]
    inputs, push = rng.normal(size=(11, 5)), rng.normal(size=(11, 3))
    found = school.slopes(net, net.run(inputs), push)
    expected = small_changes(net.layers, lambda: (net(inputs) * push).sum())
    for slope, other in zip(found, expected, strict=True):
        np.testing.assert_allclose(slope, other, atol=1e-7)


def test_a_lesson_follows_the_loss_of_ppo(school, monkeypatch):
    """Both losses as they stand in books, against the slopes that learn() hands on.

    They are those of the weights, of the spread and of the critic. The answers come
    from an older network, so the clip range cuts off a part of them.
    """
    monkeypatch.setitem(school.SETUP, "part", 64)
    monkeypatch.setitem(school.SETUP, "rounds", 1)
    rng, axes = np.random.default_rng(3), school.AXES
    net, critic = (school.fresh((3, 6, 6, width), rng, 0.5) for width in (axes, 1))
    for one in (net, critic):  # in 64 bits, to see the numbers
        one.layers = [layer.astype(float) for layer in one.layers]
    spread = np.log([0.3, 0.5, 0.2, 0.4, 0.6])
    older = school.Net([x + 0.03 * rng.normal(size=x.shape) for x in net.layers])
    wider = spread + 0.03 * rng.normal(size=axes)
    inputs, noise = rng.normal(size=(64, 3)), rng.normal(size=(64, axes))
    answer = older(inputs) + np.exp(wider) * noise
    chance = -0.5 * (noise**2).sum(axis=1) - wider.sum()
    kept = {"inputs": inputs.reshape(4, 16, 3), "truth": inputs.reshape(4, 16, 3)}
    kept |= {"answer": answer.reshape(4, 16, axes), "chance": chance.reshape(4, 16)}
    on = np.ones((4, 16), bool)
    on[2:, :5] = False  # five episodes have ended early. Nothing is learned after that
    kept |= {"points": rng.normal(size=(4, 16)), "on": on}
    kept["worth"] = critic(inputs).reshape(4, 16)
    better = school.better_than_expected(kept).ravel()[on.ravel()]
    inputs, answer, chance = (x[on.ravel()] for x in (inputs, answer, chance))
    goal = better + critic(inputs)[:, 0]
    gain, clip = (better - better.mean()) / better.std(), SETUP["clip"]

    def ratio():
        away = (answer - net(inputs)) / np.exp(spread)
        return np.exp(-0.5 * (away**2).sum(axis=1) - spread.sum() - chance)

    def loss():
        near = np.clip(ratio(), 1 - clip, 1 + clip)
        return -np.minimum(ratio() * gain, near * gain).mean()

    def loss_of_the_critic():
        return 0.5 * ((critic(inputs)[:, 0] - goal) ** 2).mean()

    class Tool:
        def step(self, slopes):
            self.slopes = slopes

    tools = {"net": Tool(), "critic": Tool()}
    school.learn(kept, net, critic, spread, tools, rng)
    assert 0.3 < np.mean(np.abs(ratio() - 1) > clip) < 0.7
    parts = [("net", [*net.layers, spread], loss)]
    parts += [("critic", critic.layers, loss_of_the_critic)]
    for name, arrays, value in parts:
        expected = small_changes(arrays, value)
        for slope, other in zip(tools[name].slopes, expected, strict=True):
            np.testing.assert_allclose(slope, other, atol=1e-6, err_msg=name)


def test_a_lesson_with_few_answers_teaches_as_well(school, tried, monkeypatch):
    """With less than half a part there was no step at all, and nobody was told."""
    *_, kept = tried
    monkeypatch.setitem(school.SETUP, "part", 3 * kept["on"].size)
    monkeypatch.setitem(school.SETUP, "rounds", 1)
    rng = np.random.default_rng(0)
    widths = kept["inputs"].shape[-1], kept["truth"].shape[-1]
    net, critic = (
        school.fresh((wide, 8, last), rng, 0.5)
        for wide, last in zip(widths, (school.AXES, 1), strict=True)
    )
    steps = dict.fromkeys(("net", "critic"), 0)

    class Tool:
        def __init__(self, name):
            self.name = name

        def step(self, slopes):
            steps[self.name] += 1

    tools = {name: Tool(name) for name in steps}
    spread = np.zeros(school.AXES, np.float32)
    school.learn(kept, net, critic, spread, tools, rng)
    assert steps == {"net": 1, "critic": 1}


@pytest.mark.parametrize(
    ("settings", "why"),
    [
        ({"episodes": 5}, "episodes = 5 is no even number"),
        ({"episodes": 0}, "episodes = 0 is no even number"),
        ({"exam": 6}, "exam = 6 is no multiple of episodes = 4"),
        ({"exam": 0}, "exam = 0 is no multiple of episodes = 4"),
        ({"shelf": 10}, "shelf = 10 is no multiple of episodes = 4"),
        ({"shelf": 4}, "shelf = 4 leaves too few arms beside exam = 4"),
        ({"warm_up": 2}, "learns nothing in the turns of warm_up"),
        ({"steady": {"spread": [0.1, 0]}}, "spread of steady: every axis"),
        ({"ranges": RANGES | {"noise": [0, 9]}}, "Only a photograph would show noise"),
    ],
)
def test_numbers_that_do_not_go_together_are_refused(
    school, plans, tmp_path, monkeypatch, settings, why
):
    monkeypatch.setattr(
        school, "Classroom", lambda *_, **__: pytest.fail("It has begun")
    )
    for below in school.BELOW:
        school.check_setup(below)  # those of the settings file are fine
    for name, value in (SMALL | settings).items():
        monkeypatch.setitem(school.SETUP, name, value)
    monkeypatch.setattr(school, "RANGES", school.SETUP["ranges"])
    with pytest.raises(ValueError, match=why):
        school.train("steady", 1, tmp_path / "runs", plans[:2])
    assert not (tmp_path / "runs").exists()


def test_the_steps_lead_down_to_the_lowest_point(school):
    place = np.array([3.0, -2.0], np.float32)
    tool = school.Adam([place], 0.05)
    for _ in range(400):
        tool.step([2 * (place - [1.0, 0.5])])
    np.testing.assert_allclose(place, [1, 0.5], atol=0.01)


def test_an_answer_that_did_better_than_expected_gets_more_likely(school, monkeypatch):
    """Here it is better to answer more along the first axis and less along the last."""
    for name, value in {"part": 512, "rate": 0.01, "rounds": 4}.items():
        monkeypatch.setitem(school.SETUP, name, value)
    rng = np.random.default_rng(0)
    net = school.fresh((3, 8, 8, school.AXES), rng, 0.01)
    critic = school.fresh((3, 8, 8, 1), rng, 0.1)
    spread = np.full(school.AXES, -1.0, np.float32)
    tools = {"net": school.Adam([*net.layers, spread], 0.01)}
    tools["critic"] = school.Adam(critic.layers, 0.01)
    inputs = rng.normal(size=(4, 512, 3)).astype(np.float32)

    def mean():
        return net(inputs.reshape(-1, 3)).mean(axis=0)

    before, silent = mean(), [layer.copy() for layer in net.layers]
    for only_critic in (True, False):
        noise = rng.normal(size=(4, 512, school.AXES)).astype(np.float32)
        kept = {
            "inputs": inputs,
            "truth": inputs,
            "answer": net(inputs.reshape(-1, 3)).reshape(noise.shape)
            + np.exp(spread) * noise,
            "chance": -0.5 * (noise**2).sum(axis=2) - spread.sum(),
            "on": np.ones((4, 512), bool),
        }
        kept["points"] = kept["answer"][:, :, 0] - kept["answer"][:, :, -1]
        kept["worth"] = critic(inputs.reshape(-1, 3)).reshape(4, 512)
        found = school.learn(
            kept, net, critic, spread, tools, rng, only_critic=only_critic
        )
        assert found["steps"] == 2048
        if only_critic:  # nothing else has moved yet
            for layer, old in zip(net.layers, silent, strict=True):
                np.testing.assert_array_equal(layer, old)
    moved = mean() - before
    assert moved[0] > 0.02 and moved[-1] < -0.02
    assert np.abs(moved[1:-1]).max() < 0.5 * min(moved[0], -moved[-1])
    # As soon as the answers have changed too much, only the critic goes on.
    steps = tools["net"].steps, tools["critic"].steps
    monkeypatch.setitem(school.SETUP, "apart", -1)
    school.learn(kept, net, critic, spread, tools, rng)
    assert (tools["net"].steps, tools["critic"].steps) == (steps[0], steps[1] + 16)


def test_looking_ahead_stops_where_an_episode_ends(school):
    """By hand: two episodes of three cycles, and the second ends after two."""
    fade, trust = SETUP["fade"], SETUP["trust"]
    on = np.array([[True, True], [True, True], [True, False]])
    points = np.array([[1.0, 1.0], [2.0, 2.0], [4.0, 0.0]])
    worth = np.array([[0.5, 0.5], [0.25, 0.25], [0.125, 9.0]])
    gain = school.better_than_expected({"points": points, "worth": worth, "on": on})
    last = 4 - 0.125
    middle = 2 + fade * 0.125 - 0.25 + fade * trust * last
    first = 1 + fade * 0.25 - 0.5
    expected = [first + fade * trust * middle, middle, last]
    np.testing.assert_allclose(gain[:, 0], expected)
    np.testing.assert_allclose(gain[:2, 1], [first + fade * trust * 1.75, 1.75])


@pytest.mark.parametrize(
    ("low", "high", "ends"),
    [
        (0.0, 0.5, {0.5: 1.0}),
        (-0.002, 0.002, {-0.002: 0.5, 0.002: 0.5}),
        (0.1, 0.5, {0.5: 1.0}),  # the smallest one is not as large as it gets
        (-0.5, 0.0, {-0.5: 1.0}),
        (0.0, 0.0, {}),
    ],
)
def test_the_largest_error_is_the_one_farthest_from_nothing(school, low, high, ends):
    rng = np.random.default_rng(0)
    found = np.array([school.some_size(rng, low, high) for _ in range(4000)])
    for size, share in ends.items():
        expected = share * SETUP["largest"]
        assert (found == size).mean() == pytest.approx(expected, abs=0.03)
    absent = SETUP["absent"] if ends else 1.0
    assert (found == 0).mean() == pytest.approx(absent, abs=0.03)
    assert low <= found[found != 0].min(initial=high) and found.max() <= max(high, 0)


def test_the_critic_always_sees_numbers(school, plans, monkeypatch):
    """Even where nobody has some kind of error, or a push begins in this very step.

    0 / 0 would go into the weights with the first lesson, and none of them recovers.
    """
    for name in ("softer", "play", "late", "worn", "mass", "height", "push"):
        monkeypatch.setitem(school.RANGES, name, [0.0, 0.0])
    monkeypatch.setitem(school.SETUP, "critic_ahead_s", 0.0)
    room = school.Classroom("steady", 4)
    room.shelf([[school.draw(4000 + k, 1, plans) for k in range(4)]])
    room.take([0, 1, 2, 3], range(4))
    room.episodes.pushed[1] = room.episodes.steps, room.episodes.steps + 20
    seen = []

    def answer(inputs):
        seen.extend((inputs, room.teacher.look()))
        return np.zeros((4, school.AXES))

    room.cycle(answer)
    assert len(seen) == 2 and all(np.isfinite(values).all() for values in seen)


def test_weights_that_are_no_numbers_end_the_run(school, plans, tmp_path, monkeypatch):
    """choose() would put them in the place of the good ones."""
    for name, value in SMALL.items():
        monkeypatch.setitem(school.SETUP, name, value)

    def spoil(kept, net, critic, *_, **options):
        critic.layers[0][0, 0] = np.nan
        return {"known": 0.0, "apart": 0.0, "steps": 1}

    monkeypatch.setattr(school, "learn", spoil)
    with pytest.raises(ValueError, match="Lesson 1 gave weights that are no numbers"):
        school.train("steady", 1, tmp_path, plans[:2])
    assert not list(tmp_path.iterdir())  # and the name is free again


@pytest.mark.parametrize("hidden", [[8], [8, 8, 8], [8, 8, 5]])
def test_a_network_with_any_number_of_layers_comes_back(school, tmp_path, hidden):
    """The last one would lose a layer without a word, because its sizes still fit."""
    rng = np.random.default_rng(0)
    net = school.fresh((school.INPUTS, *hidden, school.AXES), rng, 1.0)
    path = tmp_path / "steady_1_001.npz"
    school.store(path, net, "steady", spread=np.zeros(5))
    inputs = rng.normal(size=(3, school.INPUTS)).astype(np.float32)
    np.testing.assert_array_equal(school.read(path, "steady")(inputs), net(inputs))


def test_every_episode_has_another_arm_from_the_ranges(school, plans):
    """Errors are missing in half of them, and as large as they get in a quarter."""
    jobs = [school.draw(number, 1, plans) for number in range(4000, 4400)]
    again = school.draw(4007, 1, plans)
    assert again.error == jobs[7].error and again.layout == jobs[7].layout
    assert school.draw(4007, 2, plans).error != jobs[7].error
    sizes = [school.bin_errors.sizes(job.error) for job in jobs]
    for name in sizes[0]:
        found = np.array([size[name] for size in sizes])
        if name == "soft":
            found = -np.log(1 - found)
            name = "softer"
        low, high = RANGES[name]
        assert low - 1e-9 <= found.min() and found.max() <= high + 1e-9
        assert (low == 0 or np.isclose(found, low).mean() > 0.08) and found.std() > 0
        largest = np.isclose(found, low) & (low != 0) | np.isclose(found, high)
        assert abs((found == 0).mean() - SETUP["absent"]) < 0.08
        assert abs(largest.mean() - SETUP["largest"]) < 0.08
    places = {"base", "camera_m", "camera_deg"}
    assert {*sizes[0]} == {*RANGES} - {"softer"} - places | {"soft"}
    bases, spots, turns = [], [], []
    for job in jobs:
        (plan,) = [p for p in plans if p.moves is job.moves]
        ways = {
            np.round(np.subtract(place[:2], plan.layout.bins[name][:2]), 12).tobytes()
            for name, place in job.layout.bins.items()
        }
        assert len(ways) == 1
        base = np.subtract(job.layout.bins[6][:2], plan.layout.bins[6][:2])
        tower = np.subtract(job.layout.tower, plan.layout.tower)
        bases.append(np.linalg.norm(base))
        spots.append(np.linalg.norm(tower[:2] - base))
        turns.append(np.rad2deg(tower[2]))
    for found, name in ((bases, "base"), (spots, "camera_m"), (turns, "camera_deg")):
        low, high = RANGES[name]
        assert max(found) == pytest.approx(high) and min(found) == pytest.approx(low)
        assert len(set(np.round(found, 9))) > 80  # and many sizes in between


def test_no_layout_of_an_evaluation_is_used_to_learn(school, plans, monkeypatch):
    assert SETUP["first_layout"] == 4000 and SETUP["last_layout"] == 6999
    guide = (ROOT / "docs/robust_control.md").read_text(encoding="utf-8")
    # The next ones served to compare the controllers.
    assert re.search(r"시드 7000\W7399", guide)
    monkeypatch.setattr(school, "LAST", plans[1].seed)
    assert len(school.plans_of("steady", 2)) == 2
    with pytest.raises(
        ValueError, match="layouts = 3 is too many: only 2 of the seeds"
    ):
        school.plans_of("steady", 3)
    assert all(plan.layout.condition == "layout" for plan in plans)
    assert min(plan.seed for plan in plans) == 4000
    first, last = SETUP["choose_seeds"]
    assert 1000 <= first <= last < 4000


def test_it_learns_on_the_plans_that_the_arm_will_follow(school, plans):
    """On top of the classical correction the jaws come down with more room."""
    released = school.plans_of("released", 1)
    for below, plan in (("steady", plans[0]), ("released", *released)):
        room = school.batch.run.controller(["learned", below]).get("room")
        expected = school.batch.planned(plan.seed, room)
        for (*_, goal), (*_, other) in zip(plan.moves, expected.moves, strict=True):
            np.testing.assert_array_equal(goal, other)


@render
def test_it_learns_with_what_it_will_get_at_the_arm(school, tmp_path, monkeypatch):
    """One photographed episode with all errors, at the arm and in the classroom.

    The inputs are the same in every cycle. So nothing gets into them here that the arm
    could not know. In this layout all bins are empty, because the classroom leaves out
    what lies in a full one. It begins one cycle later, so at the arm one answer is 0.
    """
    monkeypatch.chdir(tmp_path)
    net = school.read(school.WEIGHTS / "steady.npz", "steady")

    def listen(seen, silent=0):
        def answer(inputs):
            seen.append(inputs[0])
            return net(inputs) * (len(seen) > silent)

        return answer

    run, bins, at_the_arm, here = school.batch.run, school.batch.bins, [], []
    error = school.bin_errors.read(["together", "1"])
    options = run.controller(["learned", "steady"])
    options["steer"].net = listen(at_the_arm, silent=1)
    bins.run(tower=True, **run._fixture(1024, "layout", error), **options)

    job = school.batch.photographed(1024, error, options["room"])
    room, answer = school.Classroom("steady", 1), listen(here)
    room.unfold([job])
    while not room.episodes.over:
        room.cycle(answer)
    assert len(here) == 264 and room.episodes.active.all()
    np.testing.assert_allclose(here, at_the_arm[1:], atol=1e-5)


@render
def test_an_arm_from_the_shelf_brings_its_own_memory(school, tmp_path, monkeypatch):
    """Learning and choosing take every arm from the shelf, and long after others.

    So this time another arm unfolds later. The inputs still have to be those of the
    photographed episode. Its number draws no push here, so the arm gets none either.
    """
    monkeypatch.chdir(tmp_path)
    net, at_the_arm, here = school.read(school.WEIGHTS / "steady.npz", "steady"), [], []

    def listen(seen, silent=0):
        def answer(inputs):
            seen.append(inputs[0])
            return net(inputs) * (len(seen) > silent)

        return answer

    words = "soft 0.9 play 0.25 zero 0.2 height -0.001 base 0.002 worn 0.25 late 20"
    run, error = school.batch.run, school.bin_errors.read(words.split())
    options = run.controller(["learned", "steady"])
    options["steer"].net = listen(at_the_arm, silent=1)
    fixture = run._fixture(1024, "layout", error)
    school.batch.bins.run(tower=True, **fixture, **options)

    jobs = [
        school.batch.photographed(seed, error, options["room"])
        for seed in (1003, 1024, 1014)
    ]
    room = school.Classroom("steady", 1)
    room.shelf([[job] for job in jobs])
    room.take([1], [1024])
    zeros = (room.episodes.shift / room.episodes.gain)[:, school.ARM]
    np.testing.assert_array_equal(room.teacher.zeros, zeros)
    while not room.episodes.over:
        room.cycle(listen(here))
    np.testing.assert_allclose(here, at_the_arm[1:], atol=1e-5)


def test_half_of_the_episodes_get_a_push(school, plans):
    """While the arm works, from any side, and a quarter of them as hard as it gets."""
    room = school.Classroom("released", 4)
    room.shelf([[school.draw(4000 + k, 1, plans) for k in range(4)]])
    forces, steps = [], []
    for first in (*range(0, 400, 4), 0):
        room.take([0, 1, 2, 3], range(first, first + 4))
        forces.append(room.episodes.force.copy())
        steps.append(room.episodes.pushed.copy())
    np.testing.assert_array_equal(forces[0], forces[-1])  # the same numbers again
    forces, steps = np.concatenate(forces[:-1]), np.concatenate(steps[:-1])
    size, most = np.linalg.norm(forces, axis=1), RANGES["push"][1]
    assert abs((size == 0).mean() - SETUP["absent"]) < 0.08
    assert abs(np.isclose(size, most).mean() - SETUP["largest"]) < 0.08
    assert size.max() < most + 1e-9 and len(set(size.round(6))) > 60
    begin, end = steps[size > 0].T
    assert (end - begin == 20).all() and begin.min() >= 500 and end.max() <= 1400
    assert (np.ptp(forces, axis=0)[:2] > 1.8 * most).all() and not forces[:, 2].any()


@pytest.fixture(scope="module")
def tried(school, plans):
    """Four arms on which a new network has tried things out, with all that was kept."""
    room = school.Classroom("steady", 4)
    room.shelf([[school.draw(4000 + k, 1, plans) for k in range(4)]])
    rng = np.random.default_rng(0)
    net = school.fresh((school.INPUTS, 8, 8, school.AXES), rng, 0.01)
    who, pushes = [0, 1, 2, 3], [4001, 4002, 4003, 4004]
    room.take(who, pushes)
    posture = np.repeat([[0.4, 0.1, 0.1, 1.4, 0.3, 0.9]], 4, axis=0)
    readings = posture, posture, posture, np.zeros((4, 6))
    room.correction.look(room.episodes.stage, *readings)
    width = school.INPUTS + room.teacher.look().shape[1]
    critic = school.fresh((width, 8, 8, 1), rng, 0.1)
    room.take(who, pushes)
    room.episodes.force[2] = [400, 0, 0]  # nobody could hold on to the box
    room.episodes.pushed[2] = 900, 920
    before = school.lost(room.episodes)
    spread = np.array([-4, -4.5, -5, -3, -3.5], np.float32)
    kept = school.practise(room, net, critic, spread, rng)
    return room.episodes, net, spread, before, kept


def test_an_episode_loses_points_for_coming_near_a_limit(school, tried):
    """All points of an episode together, from what the judge saw in it."""
    episodes, _, _, before, kept = tried
    effort = (np.clip(kept["answer"], -1, 1) ** 2).sum(axis=2) * SETUP["effort"]
    total = (kept["points"] + effort).sum(axis=0)
    ends = school.lost(episodes) - before
    np.testing.assert_allclose(
        total, SETUP["bonus"] * episodes.active - ends, atol=1e-9
    )
    assert episodes.active.tolist() == [True, True, False, True]
    assert kept["on"].sum(axis=0)[2] < len(kept["on"]) == 264


def test_a_lesson_begins_with_the_chances_that_the_answers_had(school, tried):
    """Before the network has learned anything, no answer is more or less likely."""
    _, net, spread, _, kept = tried
    noise = (kept["answer"] - net(kept["inputs"])) / np.exp(spread)
    chance = -0.5 * (noise**2).sum(axis=2) - spread.sum()
    np.testing.assert_allclose(kept["chance"], chance, atol=0.01)
    # The two halves try the opposite of each other.
    np.testing.assert_allclose(noise[0, :2], -noise[0, 2:], atol=1e-3)
    assert noise.std() == pytest.approx(1, abs=0.05)
    # The critic sees the same and more: what is wrong with every arm.
    np.testing.assert_array_equal(kept["truth"][:, :, : school.INPUTS], kept["inputs"])
    assert np.ptp(kept["truth"][0, :, school.INPUTS :], axis=0).max() > 0.5


def test_letting_the_box_go_is_never_better_than_trying(school):
    """A lost grip comes near to no limit. It still has to cost as much as any fault."""

    class Seen:
        worst = np.zeros((7, 5))
        missing = np.array([1, 0, 1, 1, 0.4, 0, 0])
        active = np.array([True, True, False, False, False, False, False])

    limits = school.batch
    Seen.worst[0, limits.TURN] = 0.5  # so far
    Seen.worst[1, [limits.TURN, limits.SIDE, limits.LIFT]] = 0.8, 0.5, 0.2
    Seen.worst[2, limits.TURN] = 0.1  # lost its grip in the lift
    Seen.worst[3, limits.TURN] = 1.3  # hit the box
    Seen.worst[4, limits.LIFT] = 2.3  # did not lift it far enough
    Seen.worst[5, limits.MIDDLE] = 1.7  # lay it down beside the middle
    Seen.worst[6] = 1  # as bad as it gets
    late, early = SETUP["failed"], SETUP["failed"] + SETUP["unlifted"]
    low = SETUP["failed"] + 0.4 * SETUP["unlifted"]
    expected = [0.25, 0.93, early, early, low, late, 5]
    np.testing.assert_allclose(school.lost(Seen), expected)
    assert SETUP["bonus"] - 0.93 > -late > -low > -early


@pytest.fixture(scope="module")
def trained(school, plans, tmp_path_factory):
    """Three short runs, two of them with the same seed, with notes on the way."""
    folder, arms, rates = tmp_path_factory.mktemp("runs"), [], []
    learn, take = school.learn, school.Classroom.take

    def noted(kept, net, critic, spread, tools, *more, **options):
        rates.append(tools["net"].rate)
        return learn(kept, net, critic, spread, tools, *more, **options)

    def watched(room, who, numbers):
        arms.append([int(arm) for arm in who])
        take(room, who, numbers)

    with pytest.MonkeyPatch.context() as patch:
        for name, value in SMALL.items():
            patch.setitem(school.SETUP, name, value)
        patch.setattr(school, "learn", noted)
        patch.setattr(school.Classroom, "take", watched)
        nets = [
            school.train("steady", seed, folder / str(k), plans[:2])
            for k, seed in enumerate((1, 1, 2))
        ]
    return folder, nets, arms, rates


def test_the_same_seed_gives_the_same_network(school, trained):
    folder, nets, *_ = trained
    one, other, third = (
        np.concatenate([layer.ravel() for layer in net.layers]) for net in nets
    )
    np.testing.assert_array_equal(one, other)
    assert np.abs(third - one).max() > 0.01
    rows = [
        list(csv.DictReader((folder / name / "steady_1.csv").open())) for name in "01"
    ]
    for row in (*rows[0], *rows[1]):
        del row["seconds"]
    assert rows[0] == rows[1] and [row["turn"] for row in rows[0]] == ["1", "2"]
    assert rows[0][-1]["exam"] in "01234"
    names = {path.name for path in (folder / "0").iterdir()}
    assert names == {"steady_1.csv", "steady_1_001.npz", "steady_1_002.npz"}
    with np.load(folder / "0/steady_1_002.npz") as stored:
        assert (stored["run"], stored["turn"]) == (1, 2)
        assert str(stored["settings"]) == school.settings("steady")


def test_two_runs_never_mix(school, trained, plans, monkeypatch):
    """The networks of a longer run would stay, and choose() would try them too."""
    monkeypatch.setattr(
        school, "Classroom", lambda *_, **__: pytest.fail("It has begun")
    )
    folder = trained[0] / "0"
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    for left in ("steady_1.csv", "steady_1_002.npz"):
        for name in before.keys() - {left}:
            (folder / name).unlink()
        with pytest.raises(ValueError, match=rf"{left} is from an earlier run"):
            school.train("steady", 1, folder, plans[:2])
        assert [path.name for path in folder.iterdir()] == [left]
        for name, content in before.items():
            (folder / name).write_bytes(content)
    # The names of run 10 and of the other controller begin alike, or end so.
    other = trained[0] / "2"
    for name in ("steady_10.csv", "steady_10_001.npz", "released_1.csv"):
        (other / name).touch()
    with pytest.raises(pytest.fail.Exception, match="It has begun"):
        school.train("steady", 1, other, plans[:2])

    def meanwhile(*_, **__):
        """Another program starts the same run while this one still unfolds its arms."""
        school.train("steady", 1, other, plans[:2])

    monkeypatch.setattr(school, "Classroom", meanwhile)
    with pytest.raises(ValueError, match=r"steady_1\.csv is from an earlier run"):
        school.train("steady", 1, other, plans[:2])
    assert not (other / "steady_1.csv").exists()  # nothing has come of either of them


def test_the_arms_of_the_exam_serve_for_nothing_else(trained):
    """They are the first four on the shelf. The last lesson is the smallest one."""
    *_, arms, rates = trained
    exam = [0, 1, 2, 3]
    lessons = [who for who in arms if who != exam]
    assert len(arms) - len(lessons) == 9  # before, between and after two turns
    assert {arm for who in lessons for arm in who} == {4, 5, 6, 7}
    rate = SETUP["steady"]["rate"]
    np.testing.assert_allclose(rates, 3 * [rate, rate / 2])


@render
def test_the_network_that_keeps_most_is_chosen(school, tmp_path, monkeypatch, capsys):
    """One of them does nothing, the other lets the arm go down onto the box."""
    settings = {"choose_seeds": [1003, 1004], "choose_errors": ["", "height -0.002"]}
    for name, value in settings.items():
        monkeypatch.setitem(school.SETUP, name, value)
    monkeypatch.setattr(school, "WEIGHTS", tmp_path / "weights")
    with pytest.raises(ValueError, match="No networks for steady"):
        school.choose("steady", tmp_path)
    rng = np.random.default_rng(0)
    for number, down in ((1, 0), (2, -5)):
        net = school.fresh((school.INPUTS, 64, 64, school.AXES), rng, 0)
        net.layers[-1][2] = down
        school.store(tmp_path / f"steady_1_00{number}.npz", net, "steady")
    best = school.choose("steady", tmp_path)
    assert best.stem == "steady_1_001"
    chosen = (tmp_path / "weights" / "steady.npz").read_bytes()
    assert chosen == best.read_bytes()
    with (tmp_path / "choice_steady.csv").open() as stream:
        rows = {row["network"]: row for row in csv.DictReader(stream)}
    assert [rows[name]["sum"] for name in ("none", "steady_1_001")] == ["4", "4"]
    assert int(rows["steady_1_002"]["sum"]) == 0
    assert "Chose steady_1_001: 4, without 4" in capsys.readouterr().out


def test_the_network_in_use_stays_until_the_new_one_is_there(
    school, tmp_path, monkeypatch
):
    """The disk may be full in the middle of the copy."""
    monkeypatch.setattr(school, "WEIGHTS", tmp_path / "weights")
    monkeypatch.setattr(school, "examined", lambda below, light: ())
    net = school.fresh((school.INPUTS, 8, school.AXES), np.random.default_rng(0), 1)
    school.store(tmp_path / "steady_1_001.npz", net, "steady")
    copy = school.shutil.copy

    def full(source, target):
        target.write_bytes(source.read_bytes()[:100])
        raise OSError("No space left on device")

    used = tmp_path / "weights/steady.npz"
    used.parent.mkdir()
    used.write_bytes(b"the network in use")
    monkeypatch.setattr(school.shutil, "copy", full)
    with pytest.raises(OSError, match="No space left"):
        school.choose("steady", tmp_path)
    assert used.read_bytes() == b"the network in use"
    assert [*used.parent.iterdir()] == [used]
    monkeypatch.setattr(school.shutil, "copy", copy)
    school.choose("steady", tmp_path)
    assert used.read_bytes() == (tmp_path / "steady_1_001.npz").read_bytes()
    assert [*used.parent.iterdir()] == [used]


@pytest.mark.parametrize("light", [False, True])
def test_only_the_stored_weights_were_taught_with_boxes_that_fall_too_fast(
    school, plans, tmp_path, monkeypatch, light
):
    """Every command hands --light on to its simulations. Without it a box that weighs
    more has more inertia as well."""
    rooms = []

    class Seen(school.batch.Episodes):
        def begin(self, jobs):
            super().begin(jobs)
            rooms.append((self.light, self.model["dof_M0"][:, self.fall].copy()))
            raise ValueError("Enough")

    monkeypatch.setattr(school.batch, "Episodes", Seen)
    monkeypatch.setattr(school, "plans_of", lambda below, count: plans)
    heavy = school.batch.Job(1, ("mass", 0.2), plans[0].layout, plans[0].moves)
    monkeypatch.setattr(school, "draw", lambda *_: heavy)
    monkeypatch.setattr(school.batch, "photographed", lambda *_: heavy)
    path = tmp_path / "steady_1_001.npz"
    net = school.fresh((school.INPUTS, 8, school.AXES), np.random.default_rng(0), 1)
    school.store(path, net, "steady")
    for what in ("train", "choose", "explain"):
        words = ["learn_correction.py", what, "steady", *["--light"] * light]
        words += ["--out", str(tmp_path)] if what == "choose" else []
        words += ["--out", str(tmp_path / "new")] if what == "train" else []
        monkeypatch.setattr(sys, "argv", words)
        with pytest.raises(SystemExit):
            school.main()
    assert [kind for kind, _ in rooms] == [light] * 3
    scene = school.batch.bins.build("apriltag", school.batch.bins.BIN_IDS, True, False)
    joint = scene.joint("box_free").dofadr[0]
    usual = scene.dof_M0[joint : joint + 6]
    for _, inertia in rooms:
        np.testing.assert_allclose(inertia[0], usual * (1 if light else 1.2))


def test_the_very_last_state_counts_where_networks_are_compared(
    school, plans, monkeypatch
):
    """There the contacts would be missing, see test_pick_batch.py."""
    look, looks = school.batch.Episodes.look_back, []

    def lose_one(episodes):
        looks.append(episodes.over)
        look(episodes)
        episodes._fail(np.arange(episodes.count) == 1, "Lost grip", "settle")

    monkeypatch.setattr(school.batch.Episodes, "look_back", lose_one)
    room = school.Classroom("steady", 2)
    jobs = [school.batch.Job(k, (), plans[k].layout, plans[k].moves) for k in (0, 1)]
    room.shelf([jobs])
    kept, points = school.finish(room, None)
    assert looks == [True] and kept == 1
    assert points > school.SETUP["failed"] / 2


@render
def test_a_reaction_and_a_path_can_be_told_apart(school, tmp_path, monkeypatch, capsys):
    """A network that lets a soft arm go down onto the box, but not a healthy one."""
    settings = {"choose_seeds": [1003, 1004]}
    settings["choose_errors"] = ["soft 0.9", "", "soft 0.9"]
    for name, value in settings.items():
        monkeypatch.setitem(school.SETUP, name, value)
    monkeypatch.setattr(school, "WEIGHTS", tmp_path)
    net = school.fresh(
        (school.INPUTS, 64, 64, school.AXES), np.random.default_rng(0), 0
    )
    for layer in net.layers:
        layer[:] = 0
    first, shift, second, _, last, offset = net.layers
    lean, up = 19, 2  # the input that tells how far the servos let the tool lean
    first[lean, 0], shift[0], second[0, 0] = -40, 40 * np.arcsinh(-0.6), 5
    last[0, up], offset[up] = -1, -1  # nothing below 0.3 degrees, or else down
    school.store(tmp_path / "steady.npz", net, "steady")
    path = school.explain("steady")
    table = capsys.readouterr().out.splitlines()
    kept = [line.split()[-4:] for line in table[1:4]]
    # There is no path before the arm without errors had its turn.
    assert kept[0] == ["2", "0", "-", "2"]
    assert kept[1:] == [["2", "2", "2", "2"], ["2", "0", "2", "2"]]
    assert np.abs([*path.values()]).max() < 2e-4
    assert [line.split()[0] for line in table[6:]] == [*school.ACTING]


def test_a_path_leaves_an_axis_alone_that_may_not_move(school, monkeypatch):
    """0 / 0 would send every arm on a path of NaN, and explain() would count none."""
    change = np.array([0.002, 0.002, 0.002, 0.0, 0.0])
    monkeypatch.setattr(school, "CHANGE", change)

    place = np.array([[0.001, 0, 0, 0, 0], [0, 0, 0.002, 0, 0]])
    room = SimpleNamespace(
        correction=SimpleNamespace(offset=place), episodes=SimpleNamespace(cycle=7)
    )
    answer = school.along({7: np.array([0.003, 0, 0, 0, 0])}, room)(None)
    np.testing.assert_allclose(answer, [[1, 0, 0, 0, 0], [1.5, 0, -1, 0, 0]])


@pytest.mark.parametrize(
    ("words", "why"),
    [
        (["choose", "steady", "--seed", "2"], "--seed is only for train"),
        (["explain", "steady", "--seed", "2"], "--seed is only for train"),
        (["explain", "steady", "--out", "runs"], "explain reads the network in"),
    ],
)
def test_an_option_that_would_do_nothing_is_refused(
    school, monkeypatch, capsys, words, why
):
    """Otherwise it looks as if run 2 had been chosen, but it was another one."""
    for name in ("choose", "explain"):
        monkeypatch.setattr(school, name, lambda *_: pytest.fail("It has begun"))
    monkeypatch.setattr(sys, "argv", ["learn_correction.py", *words])
    with pytest.raises(SystemExit) as stop:
        school.main()
    assert stop.value.code == 2 and why in capsys.readouterr().err


def test_the_options_of_a_run_reach_it(school, tmp_path, monkeypatch):
    runs = []
    for name in ("train", "choose"):
        monkeypatch.setattr(
            school, name, lambda *words, **more: runs.append((*words, *more.values()))
        )
    for words in (
        ["train", "steady"],
        ["train", "released", "--seed", "0", "--out", str(tmp_path), "--light"],
        ["choose", "steady", "--out", str(tmp_path)],
    ):
        monkeypatch.setattr(sys, "argv", ["learn_correction.py", *words])
        school.main()
    assert runs == [
        ("steady", 1, school.OUT, False),
        ("released", 0, tmp_path, True),
        ("steady", tmp_path, False),
    ]


def test_the_curves_show_what_the_correction_adds(tmp_path, monkeypatch):
    """Every run has its own arms, so only the difference to no correction counts."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from draw_learning import CHOSEN, HEIGHT, MARGIN, TOP, WIDTH, draw, read

    turns = {"steady_1": [(4, 9), (12, 2)], "steady_2": [(3, 3), (5, 8)]}
    for name, exams in turns.items():
        rows = ["turn,steps,exam,gained,lost", "1,500000,,,"]
        for k, (gained, lost) in enumerate(exams, 2):
            rows.append(f"{k},{k * 1000000},{100 + gained - lost},{gained},{lost}")
        (tmp_path / f"{name}.csv").write_text("\n".join(rows) + "\n")
    assert read(tmp_path / "steady_1.csv") == [(2, 2, -5), (3, 3, 10)]
    field = {"name": "On top", "alone": "Alone", "chosen": "steady_1.csv", "turn": 3}
    field["runs"] = [f"{name}.csv" for name in turns]
    words = {"chosen": "chosen", "others": "others", "steps": "steps", "step": 10}
    figure = {"title": "Title", "note": "Note", "range": [-10, 10], "words": words}
    path = tmp_path / "figure.json"
    path.write_text(json.dumps(figure | {"fields": [field]}))
    drawing = draw(path)
    ends = [
        line for line in drawing.splitlines() if CHOSEN in line and "circle" in line
    ]
    assert len(ends) == 1 and f'cy="{TOP:.1f}"' in ends[0]  # 10 is the upper end
    assert (
        f"{TOP + HEIGHT * 3 / 4:.1f}" in drawing
    )  # and -5 a quarter from the lower one
    assert ">+10</text>" in drawing and ">\N{MINUS SIGN}10</text>" in drawing
    assert "steady_1: +10" in drawing and "steady_2: -3" in drawing
    # Every word stands in the picture, also when there is one field and not two.
    placed = [float(x) for x in re.findall(r'<text x="([\d.]+)"', drawing)]
    assert len(placed) > 10 and max(placed) < WIDTH - MARGIN + 1
    (tmp_path / "steady_2.csv").write_text("turn,steps,exam,gained,lost\n1,5,,,\n")
    with pytest.raises(ValueError, match="has no exam"):
        draw(path)


def test_the_stored_weights_tables_and_picture_belong_together(school, monkeypatch):
    """The best line of every table is the network of the picture. Its weights load."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from draw_learning import draw

    path = school.WEIGHTS / "figure.json"
    fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
    for below, field in zip(("steady", "released"), fields, strict=True):
        with (school.WEIGHTS / f"choice_{below}.csv").open(encoding="utf-8") as stream:
            alone, *rows = csv.DictReader(stream)
        assert alone["network"] == "none" and len(rows) == 30
        best = max(rows, key=lambda row: (int(row["sum"]), -float(row["points lost"])))
        run = field["chosen"].removesuffix(".csv")
        assert best["network"] == f"{run}_{field['turn']:03}"
        with np.load(school.WEIGHTS / f"{below}.npz") as stored:
            assert field["chosen"] == f"{below}_{stored['run']}.csv"
            assert field["turn"] == stored["turn"]
            assert str(stored["settings"]) == school.settings(below)
    stored = (ROOT / "docs/img/learning.svg").read_text(encoding="utf-8")
    assert draw(path) == stored
