"""Learn the weights of scripts/learned_arm.py: PPO, written out with NumPy.

The student is the network that later corrects the arm. It sees what a real arm can
tell. In training a second network, the critic, judges how promising a moment is. It may
see everything, also the hidden errors, but it never drives the arm.

Every episode has its own arm: how soft, loose, late, crooked and worn it is gets drawn
from [learning.ranges] of config/robo_cleaner.toml, and one push comes on top. An
episode costs points for every share of a limit of the judge that a box comes nearer
to, and more when it fails. It earns some when the box lies in its bin at the end.

Usage (from the repository root). About half an hour for each run on one core:
    uv run --locked python scripts/learn_correction.py train steady --seed 1
    uv run --locked python scripts/learn_correction.py choose steady
    uv run --locked python scripts/learn_correction.py explain steady
"""

import argparse
import csv
import dataclasses
import os
import shutil
import time
from contextlib import contextmanager
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

# The matrices are small. One thread adds them up in the same order on every machine.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import bin_errors
import numpy as np
import pick_batch as batch
from bin_errors import ARM
from learned_arm import (
    ACTING,
    AXES,
    BELOW,
    CHANGE,
    INPUTS,
    UNIT,
    WEIGHTS,
    Correction,
    Net,
    read,
    settings,
    shares,
)

SETUP = batch.bins.pick.CONFIG["learning"]
RANGES = SETUP["ranges"]
OUT = Path("results/learning")
FIRST, LAST = SETUP["first_layout"], SETUP["last_layout"]
NOTHING = "no error"  # in the tables


def some_size(rng, low, high):
    """How large an error is in one episode."""
    share = rng.random()
    if share < SETUP["absent"]:
        return 0.0
    if share < SETUP["absent"] + SETUP["largest"]:
        up = rng.random() < 0.5
        return high if low >= 0 or (up and high > 0) else low
    return rng.uniform(low, high)


def draw(number, seed, plans):
    """One episode to learn from: a known plan, but another arm and other places.

    Every error is missing in a part of the episodes and as large as it gets in another
    part. The plan stands for what the robot saw, so the boxes and bins move away from
    it by what the desk markers and the camera err together.
    """
    rng = np.random.default_rng((number, seed))
    plan = plans[rng.integers(len(plans))]
    size = {name: some_size(rng, *RANGES[name]) for name in RANGES}
    size["soft"] = 1 - np.exp(-size.pop("softer"))
    base, spot, turn = (size.pop(name) for name in ("base", "camera_m", "camera_deg"))

    def some_way(length):
        way = rng.uniform(0, 2 * np.pi)
        return length * np.array([np.cos(way), np.sin(way)])

    shift = some_way(base)
    x, y = plan.layout.tower[:2] + shift + some_way(spot)
    heading = plan.layout.tower[2] + np.deg2rad(turn)
    places = {
        name: (*(np.array(place[:2]) + shift), place[2])
        for name, place in plan.layout.bins.items()
    }
    layout = dataclasses.replace(plan.layout, tower=(x, y, heading), bins=places)
    error = tuple(part for pair in size.items() for part in pair)
    return batch.Job(number, error, layout, plan.moves)


class Teacher:
    """What only the critic may see: where everything is and what is wrong with it."""

    CLOCK = ()
    HIDDEN = ("soft", "play", "late", "worn", "mass", "height")

    def __init__(self, episodes, correction):
        self.episodes, self.correction = episodes, correction

    def begin(self):
        """After Episodes.begin()."""
        episodes, arms = self.episodes, self.correction.arms
        sizes = [bin_errors.sizes(job.error) for job in episodes.jobs]
        # An error that nobody has here is 0, and so is its share of the largest one.
        most = [max(RANGES[name], key=abs) or 1 for name in self.HIDDEN[1:]]
        hidden = np.array([[size.get(n, 0) for n in self.HIDDEN] for size in sizes])
        hidden[:, 0] = -np.log(1 - hidden[:, 0])
        self.hidden = hidden / [RANGES["softer"][1] or 1, *most]
        self.zeros = (episodes.shift / episodes.gain)[:, ARM]
        # How far the plan aims beside the box and beside the middle of the bin.
        self.beside = []
        for stage, place in (("lift", episodes.home), ("carry", episodes.middle)):
            arms.place(episodes.goals[:, episodes.stages.index(stage)])
            self.beside.append(place[:, :2] - arms.tip[:, :2])
        self.beside = np.stack(self.beside, axis=1)

    def arrays(self):
        return {name: getattr(self, name) for name in ("hidden", "zeros", "beside")}

    def look(self):
        """After Correction.look(), whose frame of the jaws this uses as well."""
        episodes, arms = self.episodes, self.correction.arms
        data, flat = episodes.data, arms.closing[:, :2]
        x, y = (flat / np.linalg.norm(flat, axis=1)[:, None]).T

        def turned(way):
            """Along the closing jaws, across them, and up if there is such a part."""
            along, across = x * way[:, 0] + y * way[:, 1], x * way[:, 1] - y * way[:, 0]
            return np.stack([along, across, *way.T[2:]], axis=1)

        place, axes = batch.pose(data["qpos"][:, episodes.box])
        below = data["qpos"][:, episodes.low][:, :3]
        tip = data["site_xpos"][:, episodes.tip]
        heading = np.arctan2(axes[1, 0], axes[0, 0]) - episodes.heading
        first, last = episodes.pushed.T
        now = (first <= episodes.steps) & (episodes.steps < last)
        ahead = first > episodes.steps
        early = max(1, round(SETUP["critic_ahead_s"] / episodes.dt))
        soon = np.clip(1 - (first - episodes.steps) / early, 0, 1)
        push = turned(episodes.force[:, :2]) / (RANGES["push"][1] or 1)
        unit, lean = SETUP["critic_m"], np.deg2rad(SETUP["critic_deg"])
        parts = [
            self.hidden,
            np.einsum("nij,nj->ni", self.correction.frame, self.zeros) / UNIT / 3,
            turned(tip - arms.tip) / unit,
            turned(place - tip) / SETUP["critic_grip_m"],
            turned(place - episodes.home) / unit,
            turned(below - episodes.base) / unit,
            turned(self.beside[:, 0]) / unit,
            turned(self.beside[:, 1]) / unit,
            np.stack([axes[2, 0], axes[2, 1], heading], axis=1) / lean,
            episodes.worst,
            push * now[:, None],
            push * (soon * ahead)[:, None],
            np.stack([now, soon * ahead, ahead], axis=1),
        ]
        return np.clip(np.concatenate(parts, axis=1), -10, 10).astype(np.float32)


class Adam:
    """Steps of the size that every parameter needs. It changes the arrays in place."""

    def __init__(self, arrays, rate):
        self.arrays, self.rate, self.steps = arrays, rate, 0
        self.mean = [np.zeros_like(array) for array in arrays]
        self.square = [np.zeros_like(array) for array in arrays]

    def step(self, slopes, longest=1.0):
        length = np.sqrt(sum(float((slope**2).sum()) for slope in slopes))
        scale = min(1.0, longest / (length + 1e-8))
        self.steps += 1
        grown = 1 - 0.9**self.steps, 1 - 0.999**self.steps
        for array, slope, mean, square in zip(
            self.arrays, slopes, self.mean, self.square, strict=True
        ):
            slope = slope * scale
            mean += 0.1 * (slope - mean)
            square += 0.001 * (slope * slope - square)
            array -= self.rate * mean / grown[0] / (np.sqrt(square / grown[1]) + 1e-8)


def fresh(sizes, rng, last):
    """A network with random weights. The last layer starts with small ones."""
    layers = []
    for k, (a, b) in enumerate(pairwise(sizes)):
        scale = (last if k == len(sizes) - 2 else 1.0) / np.sqrt(a)
        layers += [(scale * rng.normal(size=(a, b))).astype(np.float32)]
        layers += [np.zeros(b, np.float32)]
    return Net(layers)


def slopes(net, seen, push):
    """How a loss changes with every parameter if it changes by push with the answer."""
    found = []
    for k in range(len(net.layers) - 2, -1, -2):
        before = seen[k // 2]
        found += [push.sum(axis=0), before.T @ push]
        if k:
            push = (push @ net.layers[k].T) * (1 - before**2)
    return found[::-1]


class Classroom:
    """The simulations, the controller below, and the part before the network acts.

    No network changes anything before the approach. So the arms unfold once, and every
    episode takes one of them from the shelf and gets a new push.
    light: every box falls like the light one. Only the stored weights were taught so.
    """

    def __init__(self, below, count, play=True, late=RANGES["late"][1], light=False):
        self.episodes = batch.Episodes(count, play=bool(play), late=late, light=light)
        self.below = batch.SteadyArms(self.episodes) if below == "steady" else None
        self.correction = Correction(count)
        self.teacher = Teacher(self.episodes, self.correction)

    def unfold(self, jobs):
        """Up to the first cycle of the approach, in which steady_arm.py measures.

        No network answers in this cycle yet. At the arm it does, so here it begins one
        cycle later, in learning and in choosing. The stored weights come from this.
        """
        episodes = self.episodes
        episodes.begin(jobs)
        for thing in (self.below, self.correction, self.teacher):
            if thing is not None:
                thing.begin()
        while episodes.stage not in ACTING:
            self.cycle()
        self.cycle()

    def cycle(self, answer=None):
        """One control cycle. answer(inputs): what the network says."""
        episodes = self.episodes
        extra = self.below() if self.below else np.zeros((episodes.count, 5))
        command, *_ = episodes.plan()
        seen = command, episodes.encoder(), episodes.sent, episodes.load()
        inputs = self.correction.look(episodes.stage, *seen)
        if answer is None or inputs is None:
            extra = extra + self.correction.turn(None)
        else:
            extra = extra + self.correction.turn(answer(inputs))
        episodes.advance(extra)

    def shelf(self, batches):
        """Unfold many arms and keep them. batches: lists of jobs."""
        things = [self.episodes, self.correction, self.teacher]
        if self.below:
            things.append(self.below)
        shelf = None
        for jobs in batches:
            self.unfold(jobs)
            shelf = shelf or batch.Shelf(*things)
            shelf.put()
        self.arms = shelf.close()
        self.taken = shelf
        return self.arms

    def take(self, who, numbers):
        """Go on with these arms. numbers: one for each, to draw another push."""
        self.taken.take(who)
        moves = self.episodes.jobs[0].moves
        for i, number in enumerate(numbers):
            rng = np.random.default_rng(int(number))
            size = some_size(rng, *RANGES["push"])
            push = bin_errors.prepare(int(number), "push", size).push
            still = bin_errors.Push(np.zeros(3), 0.0)
            self.episodes.shove(i, push(moves) if push else still)


def lost(episodes):
    """The points that an episode has lost so far.

    While it lasts, they tell how near the boxes came to the limits of the judge. A
    failure costs the same whatever the reason, and more the less the box was lifted.
    So trying is always worth more than letting the box go.
    """
    near = np.minimum(episodes.worst, 1) ** 2 @ SETUP["near"]
    failed = SETUP["failed"] + SETUP["unlifted"] * episodes.missing
    return np.where(episodes.active, near, np.maximum(near, failed))


def practise(room, net, critic, spread, rng):
    """Let the network try things out. Returns what there is to learn from."""
    episodes, seen = room.episodes, {}
    kept = {
        name: [] for name in ("inputs", "truth", "answer", "chance", "points", "on")
    }
    before = lost(episodes)

    def answer(inputs):
        # The second half has the same arms and pushes as the first. Whatever the two
        # have in common cancels, and what is left comes from the deviations.
        half = rng.normal(size=(len(inputs) // 2, AXES))
        noise = np.concatenate([half, -half], dtype=np.float32)
        seen["answer"] = net(inputs) + np.exp(spread) * noise
        seen["chance"] = -0.5 * (noise**2).sum(axis=1) - spread.sum()
        seen["inputs"] = inputs
        seen["truth"] = np.concatenate([inputs, room.teacher.look()], axis=1)
        seen["on"] = episodes.active
        return seen["answer"]

    while not episodes.over:
        acts = episodes.stage in ACTING
        room.cycle(answer)
        after = lost(episodes)
        points = before - after
        before = after
        if acts:
            effort = (np.clip(seen["answer"], -1, 1) ** 2).sum(axis=1)
            seen["points"] = points - SETUP["effort"] * effort
            for name, values in seen.items():
                kept[name].append(values)
        else:  # at the end the arm only waits
            kept["points"][-1] += points
    kept["points"][-1] += SETUP["bonus"] * episodes.active
    kept = {name: np.array(values) for name, values in kept.items()}
    shape = kept["on"].shape
    kept["worth"] = critic(kept["truth"].reshape(-1, kept["truth"].shape[-1]))
    kept["worth"] = kept["worth"].reshape(shape)
    return kept


def better_than_expected(kept):
    """How much better every answer was than the critic thought, looking ahead."""
    fade, trust = SETUP["fade"], SETUP["trust"]
    points, worth, on = kept["points"], kept["worth"], kept["on"]
    gain, later = np.zeros_like(points), np.zeros(points.shape[1])
    for t in reversed(range(len(points))):
        goes = on[t + 1] if t + 1 < len(points) else np.zeros(points.shape[1], bool)
        coming = worth[t + 1] * goes if t + 1 < len(points) else 0
        now = points[t] + fade * coming - worth[t]
        later = now + fade * trust * later * goes
        gain[t] = later
    return gain


def learn(kept, net, critic, spread, tools, rng, *, only_critic=False):
    """PPO: make good answers more likely, but not much more at once."""
    gain = better_than_expected(kept)
    on = kept["on"].ravel()
    goal = (gain + kept["worth"]).ravel()[on].astype(np.float32)
    known = 1 - np.var(gain.ravel()[on]) / np.var(goal)
    gain = gain.ravel()[on]
    gain = ((gain - gain.mean()) / (gain.std() + 1e-8)).astype(np.float32)
    inputs, truth, answer = (
        kept[name].reshape(len(on), -1)[on] for name in ("inputs", "truth", "answer")
    )
    chance = kept["chance"].ravel()[on].astype(np.float32)
    part, limit = SETUP["part"], SETUP["clip"]
    apart = [0.0]
    for _ in range(SETUP["rounds"]):
        order = rng.permutation(len(goal))
        for k in range(0, max(1, len(goal) - part // 2), part):
            i = order[k : k + part]
            seen = critic.run(truth[i])
            push = (seen[-1] - goal[i, None]) / len(i)
            tools["critic"].step(slopes(critic, seen, push))
            if only_critic or apart[-1] > SETUP["apart"]:
                continue
            seen = net.run(inputs[i])
            away = (answer[i] - seen[-1]) / np.exp(spread)
            now = -0.5 * (away**2).sum(axis=1) - spread.sum()
            ratio = np.exp(now - chance[i])
            worse = ratio * gain[i] <= np.clip(ratio, 1 - limit, 1 + limit) * gain[i]
            push = -(gain[i] * ratio * worse)[:, None] / len(i)
            change = slopes(net, seen, push * away / np.exp(spread))
            tools["net"].step([*change, (push * (away**2 - 1)).sum(axis=0)])
            apart.append(float(np.mean(chance[i] - now)))
    return {"known": known, "apart": np.mean(apart[1:] or [0.0]), "steps": len(goal)}


def exam(room, net, numbers):
    """Which of the first arms on the shelf are kept without any trying out."""
    count, found = room.episodes.count, []
    for k in range(0, len(numbers), count):
        room.take(np.arange(k, k + count), numbers[k : k + count])
        while not room.episodes.over:
            room.cycle(net)
        found.append(room.episodes.active)
    return np.concatenate(found)


def plans_of(below, count):
    """Plans for so many layouts, from FIRST on. No evaluation uses their seeds."""
    room = batch.STEADY["room_m"] if below == "steady" else None
    found, seed = [], FIRST
    while len(found) < count:
        if seed > LAST:
            few = f"only {len(found)} of the seeds {FIRST} to {LAST} have an empty bin"
            raise ValueError(f"layouts = {count} is too many: {few}")
        job = batch.planned(seed, room)
        if job is not None:
            found.append(job)
        seed += 1
    return found


def check_setup(below):
    """Refuse numbers with which a run would count or teach something else than it says.

    Every arm of a lesson has a twin. Every batch of an exam or of the shelf is full.
    The arms of the exam serve for nothing else. Only a photograph shows some errors,
    and nobody takes one here.
    """
    count, tests, shelf = (SETUP[name] for name in ("episodes", "exam", "shelf"))
    if count < 2 or count % 2:
        raise ValueError(f"episodes = {count} is no even number")
    for name, number in (("exam", tests), ("shelf", shelf)):
        if number < count or number % count:
            raise ValueError(f"{name} = {number} is no multiple of episodes = {count}")
    if shelf < tests + count // 2:
        raise ValueError(f"shelf = {shelf} leaves too few arms beside exam = {tests}")
    if SETUP["warm_up"] >= SETUP["turns"]:
        raise ValueError("The network learns nothing in the turns of warm_up")
    if min(SETUP[below]["spread"]) <= 0:
        raise ValueError(f"spread of {below}: every axis has to be tried out a little")
    if unseen := sorted(RANGES.keys() & {"noise", "lens", "smudge"}):
        raise ValueError(f"Only a photograph would show {', '.join(unseen)}")


@contextmanager
def claimed(path):
    """Take this name before the slow part, so that no other run can take it as well."""
    try:
        path.touch(exist_ok=False)
    except FileExistsError:
        words = "is from an earlier run. Move it, or set --out"
        raise ValueError(f"{path} {words}") from None
    try:
        yield
    finally:
        if path.exists() and not path.stat().st_size:
            path.unlink()  # not even one lesson ended


def store(path, net, below, **others):
    """Keep a network with the settings to which it belongs, see read()."""
    layers = {f"layer_{k}": layer for k, layer in enumerate(net.layers)}
    np.savez(path, settings=settings(below), **layers, **others)


def train(below, seed, out, plans=None, light=False):
    """One run. Writes the learning curve and the network every now and then.

    It never mixes with an earlier run: choose() would also try the networks that a
    shorter one has not replaced.
    """
    check_setup(below)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"{below}_{seed}_*.npz"):
        raise ValueError(f"{old} is from an earlier run. Move it, or set --out")
    with claimed(out / f"{below}_{seed}.csv"):
        plans = plans or plans_of(below, SETUP["layouts"])
        return lessons(below, seed, out, plans, light)


def lessons(below, seed, out, plans, light):
    """All turns of one run."""
    rng = np.random.default_rng((SETUP["first_layout"], seed))
    count, tests = SETUP["episodes"], SETUP["exam"]
    own = SETUP[below]
    room = Classroom(below, count, light=light)
    first = FIRST + seed * 1_000_000  # so that no two runs meet the same arm
    numbers = np.arange(SETUP["shelf"]) + first
    jobs = [draw(int(number), seed, plans) for number in numbers]
    arms = room.shelf(jobs[k : k + count] for k in range(0, len(jobs), count))
    net = fresh((INPUTS, *SETUP["hidden"], AXES), rng, 0.01)
    spread = np.log(own["spread"]).astype(np.float32)
    questions = first + 900_000 + np.arange(tests)
    plain = exam(room, silent(net), questions)
    print(
        f"{arms} arms, {plain.sum()} of {tests} kept without a correction", flush=True
    )
    critic, tools, steps, rows = None, None, 0, []
    for turn in range(SETUP["turns"]):
        begun = time.perf_counter()
        half = count // 2
        who = np.tile(tests + rng.choice(arms - tests, half, replace=False), 2)
        pushes = np.tile(first + 100_000 + turn * half + np.arange(half), 2)
        room.take(who, pushes)
        if critic is None:
            command, *_ = room.episodes.plan()
            state = command, room.episodes.encoder(), command, room.episodes.load()
            room.correction.look(room.episodes.stage, *state)
            width = INPUTS + room.teacher.look().shape[1]
            critic = fresh((width, *SETUP["hidden_critic"], 1), rng, 0.1)
            tools = {
                "net": Adam([*net.layers, spread], own["rate"]),
                "critic": Adam(critic.layers, SETUP["rate_critic"]),
            }
            room.take(who, pushes)
        kept = practise(room, net, critic, spread, rng)
        warm = turn < SETUP["warm_up"]
        tools["net"].rate = own["rate"] * (1 - turn / SETUP["turns"])
        found = learn(kept, net, critic, spread, tools, rng, only_critic=warm)
        steps += found["steps"]
        weights = *net.layers, *critic.layers, spread
        if not all(np.isfinite(part).all() for part in weights):
            raise ValueError(f"Lesson {turn + 1} gave weights that are no numbers")
        row = {
            "turn": turn + 1,
            "steps": steps,
            "kept": round(float(room.episodes.active.mean()), 4),
            "points": round(float((kept["points"] * kept["on"]).sum(axis=0).mean()), 4),
            "known": round(float(found["known"]), 3),
            "apart": round(float(found["apart"]), 4),
            "spread": round(float(np.exp(spread).mean()), 4),
            "exam": "",
            "gained": "",
            "lost": "",
        }
        if (turn + 1) % SETUP["exam_every"] == 0 or turn + 1 == SETUP["turns"]:
            now = exam(room, net, questions)
            row |= {"exam": int(now.sum()), "gained": int((now & ~plain).sum())}
            row["lost"] = int((plain & ~now).sum())
            path = out / f"{below}_{seed}_{turn + 1:03}.npz"
            facts = {"spread": spread, "run": seed, "turn": turn + 1, "light": light}
            store(path, net, below, **facts)
        row["seconds"] = round(time.perf_counter() - begun, 1)
        rows.append(row)
        with (out / f"{below}_{seed}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, row, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        print("  ".join(f"{name} {value}" for name, value in row.items()), flush=True)
    return net


def examined(below, light=False):
    """The arms on which a network is chosen, one kind of error after the other.

    Their plans come from photographs. The arms have unfolded and stand on the shelf.
    """
    room = batch.STEADY["room_m"] if below == "steady" else None
    first, last = SETUP["choose_seeds"]
    for words in SETUP["choose_errors"]:
        error = bin_errors.read(words.split())
        found = [batch.photographed(s, error, room) for s in range(first, last + 1)]
        jobs = [job for job in found if job is not None]
        size = bin_errors.sizes(error)
        parts = size.get("play", 0), size.get("late", 0)
        school = Classroom(below, len(jobs), *parts, light)
        if school.shelf([jobs]) < len(jobs):
            raise ValueError("An episode ended before the network could act")
        yield words, school


def finish(school, answer, path=None):
    """All of these episodes to their end. How many were kept, and the points lost.

    path: keeps to where the answers moved the tip in every cycle, on average.
    """
    episodes = school.episodes
    school.taken.take(np.arange(school.arms))
    while not episodes.over:
        cycle = episodes.cycle
        school.cycle(answer)
        if path is not None and episodes.active.any():
            path[cycle] = school.correction.offset[episodes.active].mean(axis=0)
    episodes.look_back()
    return int(episodes.active.sum()), float(lost(episodes).mean())


def silent(net):
    """A network of the same size that always answers 0."""
    return Net([np.zeros_like(layer) for layer in net.layers])


def choose(below, folder, light=False):
    """Try every stored network of this kind on photographed episodes.

    The seeds serve for nothing but choosing. The one that keeps most of the episodes
    wins, or of several the one that stays farther from the limits. It goes to
    models/correction/, and every count to a table beside the networks.
    """
    paths = sorted(folder.glob(f"{below}_*_*.npz"))
    if not paths:
        raise ValueError(f"No networks for {below} in {folder}")
    alone = Path("none")  # the controller below without a correction
    rows = {path: {"network": path.stem} for path in (alone, *paths)}
    points = dict.fromkeys(rows, 0.0)
    for words, school in examined(below, light):
        for path, row in rows.items():
            net = read(paths[0] if path == alone else path, below)
            net = silent(net) if path == alone else net
            row[words or NOTHING], missed = finish(school, net)
            points[path] += missed
        print(f"{words or NOTHING}: {school.arms} episodes", flush=True)
    for path, row in rows.items():
        row["sum"] = sum(value for value in row.values() if isinstance(value, int))
        row["points lost"] = round(points[path] / len(SETUP["choose_errors"]), 3)
    best = max(paths, key=lambda path: (rows[path]["sum"], -points[path]))
    with (folder / f"choice_{below}.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, rows[best], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows.values())
    WEIGHTS.mkdir(parents=True, exist_ok=True)
    # The network in use stays until the whole new one lies beside it
    new = WEIGHTS / f"{below}.npz.{uuid4()}"
    try:
        shutil.copy(best, new)
        new.replace(WEIGHTS / f"{below}.npz")
    finally:
        new.unlink(missing_ok=True)
    print(f"Chose {best.stem}: {rows[best]['sum']}, without {rows[alone]['sum']}")
    return best


def along(path, school):
    """An answer that leads the tip along a path, whatever the arm reports."""

    def answer(inputs):
        place = school.correction.offset
        return shares(path.get(school.episodes.cycle, place) - place, CHANGE)

    return answer


def explain(below, light=False):
    """Does the chosen network react to the arm, or has it only found a better path?

    To find out, every arm also gets the path that the network takes on average with an
    arm without errors. It is the same for all, whatever their encoders say. Before that
    arm had its turn there is no path, and - stands in the table.
    """
    net, path = read(WEIGHTS / f"{below}.npz", below), {}
    print("kept              alone  network  path  of")
    for words, school in examined(below, light):
        alone, _ = finish(school, silent(net))
        learned, _ = finish(school, net, None if words else path)
        fixed = finish(school, along(path, school))[0] if path else "-"
        words = words or NOTHING
        print(
            f"{words:16} {alone:6} {learned:8} {fixed:>5} {school.arms:3}", flush=True
        )
    episodes = school.episodes
    stages = [episodes.stages[k] for k, *_ in episodes.schedule]
    print("path of the tip, in mm and degrees")
    print("until        along  across      up    turn    lean")
    for stage in ACTING:
        cycles = [cycle for cycle in path if stages[cycle] == stage]
        if cycles:
            place = path[max(cycles)] * [1000, 1000, 1000, *np.rad2deg([1, 1])]
            print(f"{stage:10}" + "".join(f"{value:+8.1f}" for value in place))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("train", "choose", "explain"))
    parser.add_argument("below", choices=BELOW, help="the controller to stand on")
    parser.add_argument("--seed", type=int, help="of a run, only for train")
    parser.add_argument(
        "--out", type=Path, help="folder of all runs, for train and choose"
    )
    parser.add_argument(
        "--light",
        action="store_true",
        help="every box falls like the light one, as when the stored weights were"
        " taught. To repeat them, not for new ones",
    )
    args = parser.parse_args()
    # An option that does nothing would look as if it had chosen the run.
    if args.seed is not None and args.what != "train":
        parser.error("--seed is only for train")
    if args.out is not None and args.what == "explain":
        parser.error("explain reads the network in models/correction/, not --out")
    out = args.out or OUT
    try:
        if args.what == "train":
            seed = 1 if args.seed is None else args.seed
            train(args.below, seed, out, light=args.light)
        elif args.what == "choose":
            choose(args.below, out, args.light)
        else:
            explain(args.below, args.light)
    except ValueError as fault:
        parser.error(str(fault))


if __name__ == "__main__":
    main()
