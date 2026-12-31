"""The bench for many episodes at once has to say the same as the one that counts."""

import os
import sys

import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

CONFIG = load_config()
STACK = CONFIG["stack_boxes"]
SOFT = ("soft", 0.982, "play", 0.25, "late", 20.0, "zero", 0.3, "uneven", 0.2)
MANY = (("together", 1.0), SOFT, ("height", 0.002), ())
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture(scope="module")
def batch():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import eval30  # noqa: F401
        import pick_batch
    return pick_batch


def some(batch, count, *errors, room=None, first=1000):
    """Episodes that follow each other, with these errors in turn."""
    jobs, seed = [], first
    while len(jobs) < count:
        job = batch.planned(seed, room)
        if job is not None:
            jobs.append(job._replace(error=errors[len(jobs) % len(errors)]))
        seed += 1
    return jobs


def steps_until(jobs, stage):
    """How many steps of the physics there are until the end of a stage."""
    moves = jobs[0].moves
    last = [name for name, *_ in moves].index(stage)
    return round(sum(seconds for _, seconds, _ in moves[: last + 1]) / 0.005)


# v0.9.1 and the rival, on arms that make them fail in several stages, and on good ones.
FRESH = [
    ((), "", (1003, 1005)),
    (("steady",), "together 1", (1003, 1008, 1023)),
    ((), "soft 0.982", (1004,)),
    ((), "zero 0.5", (1001, 1002, 1004)),
    ((), "base 0.004 mass 1", (1004, 1007)),
    ((), "mass 3", (1001, 1002, 1003)),
]


@render
@pytest.mark.parametrize(("control", "words", "seeds"), FRESH)
def test_it_agrees_with_the_bench(batch, tmp_path, monkeypatch, control, words, seeds):
    """The real pipeline drives, photographs and judges. Then the same all at once."""
    monkeypatch.chdir(tmp_path)
    table = sys.modules["eval30"]
    error = batch.bin_errors.read(words.split())
    rows = {seed: table.evaluate(seed, "layout", error, control) for seed in seeds}
    room = CONFIG["steady_arm"]["room_m"] if control else None
    found = {seed: batch.photographed(seed, error, room) for seed in seeds}
    for seed, job in found.items():
        assert (job is None) == (rows[seed]["outcome"] == "stop")
    jobs = [job for job in found.values() if job is not None]
    episodes = batch.for_jobs(jobs)
    batch.simulate(episodes, jobs, batch.SteadyArms(episodes) if control else None)
    for i, job in enumerate(jobs):
        row = rows[job.seed]
        assert (row["outcome"] == "success") == episodes.active[i], (row, i)
        assert row["stage"] == episodes.where[i]
        assert row["reason"].startswith(episodes.reason[i])
        if episodes.active[i]:
            centre = 5 * episodes.worst[i, batch.MIDDLE]
            assert row["center_error_mm"] == pytest.approx(centre, abs=0.4)


@render
def test_it_starts_and_pushes_like_the_bench(batch, monkeypatch):
    """An arm that has settled with all its errors, and the force in every step."""
    error, bench, here = ("together", 1.0), [], []
    job = batch.photographed(1005, error, CONFIG["steady_arm"]["room_m"])
    episodes = batch.for_jobs([job])
    joints = [episodes.scene.joint(k).name for k in range(episodes.scene.njnt)]
    fixture = batch.run._fixture(1005, "layout", error)
    shove = fixture.pop("push")

    def push(moves):
        act = shove(moves)

        def record(model, data):
            act(model, data)
            force = data.body("gripper").xfrc_applied[:3]
            places = [data.joint(name).qpos for name in joints]
            bench.append(np.concatenate([force, *places]))

        return record

    options = batch.run.controller(["steady"])
    batch.bins.run(tower=True, push=push, **fixture, **options)
    step = episodes.engine.step

    def watched(who, times=1):
        force = episodes.data["xfrc_applied"][0, episodes.gripper, :3]
        here.append(np.concatenate([force, episodes.data["qpos"][0]]))
        step(who, times)

    rival = batch.SteadyArms(episodes)
    episodes.begin([job])
    monkeypatch.setattr(episodes.engine, "step", watched)
    rival.begin()
    while not episodes.over:
        episodes.advance(rival())
    assert episodes.active[0] and episodes.missing[0] == 0  # it was lifted
    # The bench sets the force after a step for the next one, the batch before a step.
    bench, here = np.array(bench)[:-1], np.array(here)[1:]
    np.testing.assert_array_equal(here[:, :3], bench[:, :3])
    assert np.any(bench[:, :3], axis=1).sum() == 20
    # The box in a full bin is missing here. That alone changes the last digits.
    assert np.abs(here - bench)[:380].max() < 1e-8  # until the arm is unfolded
    assert np.abs(here - bench).max() < 0.01


def test_every_value_that_an_episode_changes_reaches_its_simulation(batch):
    """All errors at once. A field that is forgotten would leave a healthier arm."""
    sizes = {name: 0.3 for name in batch.bin_errors.ERRORS if name != "together"}
    sizes |= {"base": 0.003, "height": -0.001, "late": 20}
    error = tuple(part for pair in sizes.items() for part in pair)
    (job,) = some(batch, 1, error)
    episodes = batch.Episodes(1, play=True, late=40)
    scene = episodes.scene
    names = [
        name for name in dir(scene) if isinstance(getattr(scene, name), np.ndarray)
    ]
    before = {name: getattr(scene, name).copy() for name in names}
    episodes.begin([job])
    changed = {n for n in names if (getattr(scene, n) != before[n]).any()}
    assert changed <= {*batch.OWN, *batch.OTHERS}
    assert changed >= set(batch.OWN) - {"body_quat"}
    for name in batch.OWN:
        np.testing.assert_array_equal(episodes.model[name][0], getattr(scene, name))


@pytest.mark.parametrize("light", [False, True])
def test_a_heavy_box_falls_as_fast_as_a_light_one(batch, light):
    """MuJoCo has the inertia of a free box in dof_M0, not in its mass. The lessons left
    it out, so there a box four times as heavy falls four times as fast.
    """
    jobs = [
        job._replace(error=("mass", m))
        for m in (0.0, 1.0, 3.0)
        for job in some(batch, 1, ())
    ]
    episodes = batch.Episodes(3, light=light)
    episodes.begin(jobs)
    height = episodes.data["qpos"][:, episodes.box.start + 2]
    height += 0.3  # nothing is near
    before = height.copy()
    episodes.engine.step(np.arange(3), 20)
    fall = before - height
    np.testing.assert_allclose(fall / fall[0], [1, 2, 4] if light else 1, atol=1e-9)


def test_only_full_bins_are_a_reason_to_have_no_plan(batch, monkeypatch):
    """With other settings no layout may have one. Whoever looks for the next seed with
    a plan would search for ever.
    """
    full = next(seed for seed in range(1000, 1050) if batch.planned(seed) is None)
    layout = batch.bin_layout.draw(full)
    assert set(layout.occupied) == set(batch.bins.BIN_IDS)

    def refuse(*_):
        raise ValueError("No reachable empty bin")

    monkeypatch.setattr(batch.bin_motion, "plan", refuse)
    assert batch.planned(full) is None
    with pytest.raises(ValueError, match="No reachable empty bin"):
        batch.planned(1000)


def test_an_arm_may_begin_without_a_rest(batch, monkeypatch):
    """A rest that is shorter than a step of the physics is none."""
    jobs = some(batch, 2, ("zero", 0.3, "play", 0.25), ())
    episodes = batch.for_jobs(jobs)
    ends = []
    for rest in (0.0, 0.002, 1.0):
        monkeypatch.setitem(batch.bin_errors.SETUP, "rest_s", rest)
        episodes.begin(jobs)
        ends.append(episodes.data["qpos"].copy())
    np.testing.assert_array_equal(ends[0], ends[1])
    moved = np.abs(ends[0] - ends[2]).max(axis=1)
    assert moved[0] > 1e-4 and moved[1] == 0  # only the arm with errors rests


@render
def test_the_time_of_an_episode_ends_here_as_well(batch, tmp_path, monkeypatch):
    """No plan comes near to 120 s, but the setting may change."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(batch.bins.pick.CONFIG, "episode_limit_s", 1.0)
    monkeypatch.setattr(batch, "LIMIT", 1.0)
    row = sys.modules["eval30"].evaluate(1000, "layout", (), ())
    jobs = some(batch, 1, ())
    episodes = batch.for_jobs(jobs)
    batch.simulate(episodes, jobs)
    ends = episodes.reason[0], episodes.where[0], episodes.ended[0]
    assert ends == ("Episode timeout", "unfold", pytest.approx(1.0))
    assert ends == (row["reason"], row["stage"], pytest.approx(row["elapsed_s"]))


def test_an_episode_does_not_depend_on_its_neighbours(batch):
    """Alone, in company and in another order, to the last bit."""
    jobs = some(batch, 4, *MANY, room=0.004)
    ends = []
    for order in ([0, 1, 2, 3], [3, 1, 0, 2]):
        episodes = batch.Episodes(4, play=True, late=20)
        batch.simulate(episodes, [jobs[i] for i in order], batch.SteadyArms(episodes))
        back = np.argsort(order)
        ends.append([episodes.data["qpos"][back], episodes.worst[back]])
        assert episodes.active[back].tolist() == [True] * 4
    for one, other in zip(*ends, strict=True):
        np.testing.assert_array_equal(one, other)


def corrections(batch, jobs, until="settle"):
    """Those of all arms at once and those of one arm after the other, in every cycle.

    Returns how far apart they were, how large, and both controllers.
    """
    steady = sys.modules["steady_arm"]
    episodes = batch.for_jobs(jobs)
    together = batch.SteadyArms(episodes)
    alone = [steady.SteadyArm() for _ in jobs]
    apart, largest = [], []

    def both():
        angles = episodes.encoder()[:, :5]
        lacking = episodes.sent[:, :5] - angles
        plans = zip(angles, lacking, *episodes.plan(), strict=True)
        expected = [
            arm.correct(episodes.stage, *plan)
            for arm, plan in zip(alone, plans, strict=True)
        ]
        extra = together()
        apart.append(np.abs(extra - expected).max())
        largest.append(np.abs(extra).max())
        return extra

    both.begin = together.begin
    batch.simulate(episodes, jobs, both, until)
    return apart, largest, together, alone


def test_the_batched_rival_is_the_one_that_drives_the_arm(batch):
    """The same readings, one episode at a time and all together."""
    jobs = some(batch, 4, *MANY, room=0.004)
    apart, largest, together, alone = corrections(batch, jobs)
    assert len(apart) == 415 and max(apart) < 1e-12 and max(largest) > 0.1
    assert together.soft.tolist() == [arm.soft for arm in alone] == [1, 1, 0, 0]


@pytest.mark.parametrize("name", ["blend_s", "lean_load_nm", "common_readings"])
def test_a_setting_of_zero_breaks_neither_of_them(batch, monkeypatch, name):
    """All of it at once, no dead zone, every joint on its own. Nobody divides by 0."""
    monkeypatch.setitem(batch.STEADY, name, 0.0)
    jobs = some(batch, 2, ("together", 1.0), room=0.004)
    apart, largest, *_ = corrections(batch, jobs, "approach")
    assert np.isfinite(largest).all() and max(apart) < 1e-9 and max(largest) > 0.01


def test_an_arm_that_never_moved_stops_no_other_one(batch):
    """Its readings say nothing, so the equations of its joints have no single answer.
    The rival of the bench takes the smallest one, and so does this."""
    jobs = some(batch, 3, ("zero", 5.0, "late", 20.0), ("soft", 0.9), room=0.004)
    apart, largest, *_ = corrections(batch, jobs, "approach")
    assert len(largest) == 175 and np.isfinite(largest).all() and max(apart) < 1e-9
    causes = np.zeros((2, 6, 3))
    causes[1] = np.arange(18).reshape(6, 3) ** 2
    found = batch._least(causes, np.ones((2, 6)))
    np.testing.assert_array_equal(found[0], 0)
    np.testing.assert_allclose(
        causes[1] @ found[1], causes[1] @ np.linalg.lstsq(causes[1], np.ones(6))[0]
    )


def test_a_broken_correction_is_not_sent_here_either(batch):
    """MuJoCo would drop all commands of that arm, and another fault would be named."""
    jobs = some(batch, 3, ())
    episodes, calls = batch.for_jobs(jobs), []

    def correct():
        calls.append(episodes.stage)
        extra = np.zeros((3, 5))
        if calls.count("descend") == 10:
            extra[1, 2] = np.nan
        return extra

    correct.begin = lambda: None
    batch.simulate(episodes, jobs, correct, "close")
    assert episodes.active.tolist() == [True, False, True]
    assert (episodes.reason[1], episodes.where[1]) == ("Unsafe correction", "descend")
    assert np.isfinite(episodes.data["ctrl"]).all()
    episodes.begin(jobs)
    for wrong in (np.zeros(3), np.zeros((3, 1)), np.zeros((1, 5)), np.zeros((3, 6))):
        with pytest.raises(ValueError, match="Expected five numbers for every arm"):
            episodes.advance(wrong)


def test_a_moment_from_the_shelf_goes_on_as_if_nothing_had_happened(batch):
    """To the last bit, in another place, and with a push of its own."""
    jobs = some(batch, 2, SOFT, ("together", 1.0), room=0.004)
    episodes = batch.for_jobs(jobs)
    rival = batch.SteadyArms(episodes)
    shelf = batch.Shelf(episodes, rival)

    def go_on(until=None):
        while not episodes.over and episodes.cycle != until:
            episodes.advance(rival())
        return episodes.data["qpos"].copy()

    episodes.begin(jobs)
    rival.begin()
    go_on(until=126)  # one cycle after the rival has measured the arm
    shelf.put()
    assert shelf.close() == 2
    first = go_on()
    shelf.take([1, 0])
    assert (episodes.cycle, episodes.steps, episodes.last) == (126, 504, "approach")
    np.testing.assert_array_equal(go_on(), first[::-1])
    shelf.take([0, 0])
    push = batch.bin_errors.Push(np.array([300.0, 0, 0]), 4.7)
    episodes.shove(1, push)
    last = go_on()
    np.testing.assert_array_equal(last[0], first[0])
    assert episodes.active.tolist() == [True, False] and episodes.where[1] == "lift"


# A stage, what is moved or turned, by how much of its limit, and what the judge says.
EDGES = [
    ("close", "aside", "Not a vertical lift", batch_limit := STACK["center_max_m"]),
    ("approach", "turn", "Upper box turned", np.deg2rad(STACK["alignment_max_deg"])),
    ("carry", "tilt", "Upper box turned", np.deg2rad(STACK["alignment_max_deg"])),
    ("carry", "below", "Disturbed lower box", STACK["support_shift_max_m"]),
    ("lift", "lean", "Disturbed lower box", np.deg2rad(STACK["alignment_max_deg"])),
    ("settle", "centre", "Off centre", batch_limit),
]


@pytest.mark.parametrize(("stage", "what", "reason", "limit"), EDGES)
def test_the_limits_are_those_of_the_bench(batch, stage, what, reason, limit):
    """Just inside and just outside of every limit."""
    jobs = some(batch, 2, ())
    episodes = batch.for_jobs(jobs)
    episodes.begin(jobs)
    qpos = episodes.data["qpos"]
    boxes = {"aside": episodes.box, "turn": episodes.box, "tilt": episodes.box}
    boxes |= {"below": episodes.low, "lean": episodes.low, "centre": episodes.box}
    first = boxes[what].start
    if what == "centre":
        qpos[:, first : first + 2] = episodes.middle
    if stage == "carry":
        qpos[:, episodes.box.start + 2] += 0.05
    for i, share in enumerate((0.99, 1.01)):
        if what in ("aside", "below", "centre"):
            qpos[i, first] += share * limit
            continue
        axis = [0, 0, 1] if what == "turn" else [0.6, 0.8, 0]
        turn, now = np.empty(4), qpos[i, first + 3 : first + 7].copy()
        batch.mj.mju_axisAngle2Quat(turn, np.array(axis, float), share * limit)
        batch.mj.mju_mulQuat(qpos[i, first + 3 : first + 7], turn, now)
    episodes._look(stage)
    assert episodes.reason.tolist() == ["", reason] and episodes.where[1] == stage
    place = {"aside": 1, "below": 2, "lean": 2, "centre": 3}.get(what, 0)
    np.testing.assert_allclose(episodes.worst[:, place], [0.99, 1.01], atol=1e-3)


def test_contacts_count_only_where_the_bench_allows_them(batch):
    """The numbers of the sensors are set by hand, the rules are those of the judge."""
    jobs = some(batch, 1, ())
    episodes = batch.for_jobs(jobs)
    values = np.zeros_like(episodes.data["sensordata"])
    episodes.data["sensordata"] = values

    def says(stage, **contacts):
        episodes.begin(jobs)
        values[:] = 0
        for name, (count, force) in contacts.items():
            start = episodes.sensor[name]
            values[0, start : start + 2] = count, force
        episodes._feel(stage)
        return episodes.reason[0]

    episodes.begin(jobs)
    chosen = batch.FLOORS[episodes.target[0]]
    other = next(name for name in batch.FLOORS if name != chosen)
    both = {"arm": (2, 1), "fixed_jaw": (1, 1), "moving_jaw": (1, 1)}
    assert says("approach", box=(4, 1), support=(4, 1)) == ""
    assert says("carry", box=(4, 1), support=(4, 1)) == "Unexpected contact"
    assert says("approach", arm=(1, 1)) == "Unexpected contact"
    assert says("lift", box=(2, 1), **both) == ""
    assert says("carry", box=(3, 1), **both) == "Unexpected contact"
    loose = both | {"moving_jaw": (1, 0)}  # near, but without any force
    assert says("lower", box=(2, 1), **loose) == "Lost grip"
    assert says("release", box=(4, 1), **{chosen: (4, 1)}) == ""
    assert says("release", box=(4, 1), **{other: (4, 1)}) == "Unexpected contact"
    lies = {"box": (4, 1), chosen: (4, 1), "low_desk": (4, 1)}
    assert says("settle", **lies) == ""
    wrong = "Invalid support or gripper contact on "
    assert says("settle", low_desk=(4, 1)) == wrong + "box"
    held = lies | {"box": (5, 1), "arm": (1, 1), "fixed_jaw": (1, 1)}
    assert says("settle", **held) == wrong + "box"
    # The lower box has to stand on the desk by itself, as the bench asks as well
    assert says("settle", **lies | {"low_desk": (4, 0)}) == wrong + "support"
    for jaw in ("low_fixed_jaw", "low_moving_jaw"):
        assert says("settle", **lies, **{jaw: (1, 1)}) == wrong + "support"
        assert says("settle", **lies, **{jaw: (1, 0)}) == ""


@pytest.mark.parametrize("name", ["box", "support"])
@pytest.mark.parametrize("part", [0, 5])
def test_both_boxes_have_to_lie_still(batch, monkeypatch, name, part):
    """As fast as the bench allows, and a little faster. In metres or radians per s."""
    jobs = some(batch, 2, ())
    episodes = batch.for_jobs(jobs)
    episodes.begin(jobs)
    joint = episodes.scene.joint(f"{name}_free")
    first = episodes.box.start
    episodes.data["qpos"][:, first : first + 2] = episodes.middle
    limit = CONFIG["pick_place"]["rest_speed_m_s"]
    limit /= 1 if part < 3 else np.linalg.norm(batch.HALF)
    episodes.data["qvel"][:, joint.dofadr[0] + part] = np.array([0.99, 1.01]) * limit
    episodes._look("settle")
    assert episodes.reason.tolist() == ["", f"{name} is still moving"]
    # The bench says the same. Only the speed counts here, so the contacts are given
    stack, bench = batch.bins.stack, batch.mj.MjData(episodes.scene)
    monkeypatch.setattr(stack, "touching", lambda *_: (set(), {"desk"}))
    bench.qvel[:] = episodes.data["qvel"][0]
    stack.check_rest(episodes.scene, bench, name, "desk")
    bench.qvel[:] = episodes.data["qvel"][1]
    with pytest.raises(RuntimeError, match=f"^{name} is still moving$"):
        stack.check_rest(episodes.scene, bench, name, "desk")


def test_the_very_last_state_counts_as_well(batch, monkeypatch):
    """A step shows the contacts of the moment before it, so the last one is missing."""
    jobs = some(batch, 2, ())
    episodes = batch.for_jobs(jobs)
    last = steps_until(jobs, "lower")
    step, count = episodes.engine.step, []

    def pull(who, times=1):
        step(who, times)
        count.append(who)
        if len(count) == last:  # the box is beyond the jaws, in the air
            episodes.data["qpos"][0, episodes.box][:3] += [0.15, 0, 0.05]

    monkeypatch.setattr(episodes.engine, "step", pull)
    batch.simulate(episodes, jobs, until="lower")
    assert len(count) == last
    assert episodes.reason.tolist() == ["Lost grip", ""]
    assert episodes.where.tolist() == ["lower", ""]
    assert episodes.ended[0] == pytest.approx(last * episodes.dt)


def test_the_jaws_say_the_same_as_on_the_bench(batch):
    """Held, empty, or neither for sure: every answer of _empty_hand(), with the torque
    of now. The one that MuJoCo has stored is still that of the step before."""
    limits = CONFIG["multi_bin"]
    jobs = some(batch, 2, ("late", 20.0), ())
    episodes = batch.for_jobs(jobs)
    episodes.begin(jobs)
    scene = episodes.scene
    bench = batch.mj.MjData(scene)
    jaw, turn = scene.joint("gripper").qposadr[0], scene.joint("gripper").dofadr[0]
    pull = scene.actuator_gainprm[-1, 0]
    edge = limits["empty_torque_max_nm"] / pull
    answers = set()
    for error in (-0.2, -1.01 * edge, -0.99 * edge, 0, 0.99 * edge, 1.01 * edge, 0.2):
        for speed in (-0.1, 0.0, 0.1):
            for data, place in ((episodes.data, (1,)), (vars_of(bench), ())):
                data["qpos"][(*place, jaw)] = data["ctrl"][(*place, -1)] + error
                data["qvel"][(*place, turn)] = speed
            batch.mj.mj_forward(scene, bench)
            try:
                expected = "empty" if batch.bin_motion._empty_hand(bench) else "held"
            except batch.bin_motion.MotionError as fault:
                expected = str(fault)
            empty, held = (bool(answer[1]) for answer in episodes._hand())
            found = "empty" if empty else "held" if held else "holding_unknown"
            assert (found, error, speed) == (expected, error, speed)
            answers.add(found)
    assert answers == {"empty", "held", "holding_unknown"}


def vars_of(data):
    """The arrays of one MjData under the names that Episodes uses."""
    return {name: getattr(data, name) for name in ("qpos", "qvel", "ctrl")}


def test_an_empty_hand_and_a_low_lift_end_an_episode(batch):
    (job,) = some(batch, 1, ())
    aside = {"approach", "descend", "close", "hold", "lift", "carry"}
    moves = [
        (
            stage,
            seconds,
            goal + (np.array([0.5, 0, 0, 0, 0, 0]) if stage in aside else 0),
        )
        for stage, seconds, goal in job.moves
    ]
    low = [
        (stage, seconds, job.moves[5][2] if stage == "lift" else goal)
        for stage, seconds, goal in job.moves
    ]
    jobs = [job._replace(moves=plan) for plan in (moves, low)]
    episodes = batch.for_jobs(jobs)
    batch.simulate(episodes, jobs)
    ends = [*zip(episodes.where, episodes.reason, strict=True)]
    assert ends == [("hold", "empty_grasp"), ("lift", "Incomplete lift")]
    # The box rises by nothing instead of 26 mm, and 20 mm would have been enough.
    assert episodes.worst[1, batch.LIFT] == pytest.approx(26 / 6, abs=0.3)
    np.testing.assert_allclose(episodes.missing, 1, atol=0.05)
    assert episodes.over and episodes.ended[1] == pytest.approx(5.2)


def test_plans_with_other_stages_do_not_go_together(batch):
    jobs = some(batch, 2, ())
    jobs[1] = jobs[1]._replace(moves=jobs[1].moves[:-1])
    with pytest.raises(ValueError, match="other stages or times"):
        batch.for_jobs(jobs).begin(jobs)
    with pytest.raises(ValueError, match="Expected 2 episodes, got 1"):
        batch.for_jobs(jobs).begin(jobs[:1])


def test_commands_must_arrive_while_the_jaws_hold(batch):
    """Or the torque that tells an empty hand would belong to another command."""
    for late, fits in ((100.0, True), (105.0, False)):
        jobs = some(batch, 1, ("late", late))
        episodes = batch.for_jobs(jobs)
        if fits:
            episodes.begin(jobs)
            continue
        with pytest.raises(ValueError, match=r"not hold for as long as 0\.105 s"):
            episodes.begin(jobs)


def test_the_rounding_engine_rounds_before_every_step(batch, monkeypatch):
    """An arm with play settles for 400 steps before its episode begins."""
    jobs = some(batch, 1, ("play", 0.25))
    episodes = batch.for_jobs(jobs, engine="rounded")
    plain, steps = batch.OnThreads.step, []

    def watched(engine, who, times=1):
        rounded = [engine.data[name] for name in batch.STATE]
        exact = all((one == one.astype(np.float32)).all() for one in rounded)
        steps.append((times, exact))
        plain(engine, who, times)

    monkeypatch.setattr(batch.OnThreads, "step", watched)
    episodes.begin(jobs)
    assert steps == [(1, True)] * 400


def follow(apart, same):
    assert same.all() and [*apart][-1] == "lift"
    free = [apart[stage][2] for stage in ("prepare", "approach", "descend")]
    assert max(free) < 0.01  # millimetres at the fingertip, before it touches a box
    assert max(max(gaps) for gaps in apart.values()) < 0.6


def test_two_engines_are_compared_step_by_step(batch, capsys):
    """MuJoCo C with itself: only the last digits differ, and only a little."""
    jobs = some(batch, 3, ("soft", 0.9, "height", 0.002, "late", 20.0), ())
    apart, same = batch.compare(jobs, "lift", "rounded")
    follow(apart, same)
    assert apart["lift"][2] > 0  # but not the same simulation twice
    assert "3 worlds, rounded against MuJoCo C" in capsys.readouterr().out


@pytest.mark.parametrize(("times", "same"), [((2.6, 3.1), True), ((2.6, None), False)])
def test_both_engines_run_until_their_own_end(batch, monkeypatch, capsys, times, same):
    """The same fault a little later is the same verdict. And where no pair is left,
    there is nothing to measure: no distance is not a distance of 0."""
    jobs, begin, left = some(batch, 1, ()), batch.Episodes.begin, list(times)

    def pushed(episodes, jobs):
        begin(episodes, jobs)
        time = left.pop(0)
        if time is not None:
            force = np.array([0, 0, 300.0])
            episodes.shove(0, batch.bin_errors.Push(force, time))

    monkeypatch.setattr(batch.Episodes, "begin", pushed)
    apart, verdicts = batch.compare(jobs, "settle", "rounded")
    assert verdicts.tolist() == [same]
    assert [*apart] == ["unfold", "prepare", "approach"]
    printed = capsys.readouterr().out
    assert (
        f"the same verdict in {int(same)} of 1" in printed and "descend" not in printed
    )


def ask(batch, monkeypatch, capsys, words, found):
    """What the command prints, with these episodes instead of photographed ones."""
    jobs = iter(found)
    monkeypatch.setattr(batch, "photographed", lambda *_: next(jobs))
    monkeypatch.setattr(sys, "argv", ["pick_batch.py", *words.split()])
    try:
        batch.main()
    except SystemExit as stop:
        assert stop.code == 2
    return "".join(capsys.readouterr())


def test_the_command_tells_what_it_left_out(batch, monkeypatch, capsys):
    """Episodes without a move, a box in another bin, and an end before the end."""
    one, two = some(batch, 2, ())
    asked, words = batch.eval30.asked, "--seeds 1000 1002"
    other = {id(two.layout): [99]}
    monkeypatch.setattr(
        batch.eval30, "asked", lambda layout: other.get(id(layout)) or asked(layout)
    )
    said = ask(batch, monkeypatch, capsys, words, [one, None, two])
    assert "1 of 3 stopped before the first move" in said
    assert "no error: kept 2 of 2\n" in said
    assert "1 of 2 went to another bin than eval30.py asks for" in said
    other.clear()
    words += " --until prepare --speed --threads 0"
    said = ask(batch, monkeypatch, capsys, words, [one, two, None])
    assert "no error: kept 2 of 2 until the end of prepare" in said
    assert "another bin" not in said and " all in, 0 threads" not in said
    said = ask(batch, monkeypatch, capsys, words, [None] * 3)
    assert said.splitlines()[-1] == "3 of 3 stopped before the first move"


@pytest.mark.parametrize(
    ("words", "why"),
    [
        ("--seeds 1001 1000", "the smaller one first"),
        ("--seeds -1 1", "the smaller one first"),
        ("--until lfit", "invalid choice: 'lfit'"),
        ("--engine rounded --speed", "without --speed or --threads"),
        ("--engine rounded --threads 2", "without --speed or --threads"),
    ],
)
def test_the_command_refuses_before_it_takes_a_photograph(
    batch, monkeypatch, capsys, words, why
):
    assert why in ask(batch, monkeypatch, capsys, words, [])


def test_the_stages_of_the_command_are_those_of_a_plan(batch):
    (job,) = some(batch, 1, ())
    assert tuple(stage for stage, *_ in job.moves) == batch.STAGES


def test_two_engines_are_compared_with_the_controller_of_the_command(
    batch, monkeypatch
):
    """--steady counts together with --engine as well."""
    jobs, sent = some(batch, 2, ("soft", 0.9), room=0.004), []
    advance = batch.Episodes.advance

    def noted(episodes, extra=None):
        advance(episodes, extra)
        sent.append(extra)

    monkeypatch.setattr(batch.Episodes, "advance", noted)
    monkeypatch.setattr(batch, "photographed", lambda *_: jobs[len(sent) and 1])
    command = "pick_batch.py --seeds 1000 1001 --until prepare --engine rounded"
    for more, corrected in (("", False), (" --steady", True)):
        sent.clear()
        monkeypatch.setattr(sys, "argv", (command + more).split())
        batch.main()
        assert len(sent) == 2 * 125
        assert all((extra is not None) == corrected for extra in sent)
        if corrected:  # both engines, once the arm has measured itself
            assert np.abs(sent[-1]).max() > 0.001 and np.abs(sent[-2]).max() > 0.001


@pytest.mark.parametrize("worlds", [1, 3])
def test_mujoco_warp_follows_mujoco_c(batch, capsys, worlds):
    """Only where the package is installed. On the processor, not on a graphics card.

    Without play in the gears: whether a joint rests on one side of its play or on the
    other can depend on the last digit, also in MuJoCo C alone.
    """
    pytest.importorskip("mujoco_warp")
    low = ("soft", 0.9, "height", 0.002, "late", 20.0)
    jobs = some(batch, worlds, low, ("soft", 0.9, "mass", 0.2, "late", 20.0), ())
    follow(*batch.compare(jobs, "lift"))
    assert f"{worlds} worlds" in capsys.readouterr().out


def test_without_mujoco_warp_the_command_says_how_to_get_it(batch, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "mujoco_warp", None)
    monkeypatch.setattr(batch, "photographed", lambda *_: some(batch, 1, ())[0])
    words = ["pick_batch.py", "--seeds", "1000", "1000", "--engine", "warp"]
    monkeypatch.setattr(sys, "argv", words)
    with pytest.raises(SystemExit) as stop:
        batch.main()
    assert stop.value.code == 2
    assert "--with mujoco-warp==4.1.0" in capsys.readouterr().err
