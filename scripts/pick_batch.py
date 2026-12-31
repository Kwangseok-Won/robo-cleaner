"""Many episodes side by side, to learn from them: the bench again, but much faster.

scripts/bin_motion.py looks at one episode in Python after every step of the physics.
Here mujoco.batch steps many of them in C, and one check looks at all of them together.
The arm, the disturbances, the plans and the limits are those of the bench. But:

    photograph  is not taken. photographed() lets the real pipeline plan from one, and
                planned() plans from a layout as if the camera had read it so
    full bins   are left out. Nothing touches a box in them
    contacts    come from sensors, which show them one step of the physics later
    empty hand  ends an episode, while the robot goes back and tries once more
    network     begins one cycle later when scripts/learn_correction.py teaches or
                chooses it. At the arm it answers in the first cycle of the approach

So this serves to learn and to choose. The comparison of the controllers comes from
bin_motion.trial().

Usage (from the repository root):
    uv run --locked python scripts/pick_batch.py --seeds 1000 1029 --error together 1
    uv run --locked python scripts/pick_batch.py --seeds 1000 1063 --steady --speed
    uv run --locked --with mujoco-warp==4.1.0 python scripts/pick_batch.py \
        --seeds 1000 1003 --until lift --engine warp
"""

import argparse
import dataclasses
import time
from collections import Counter
from typing import NamedTuple

import bin_errors
import bin_layout
import bin_motion
import eval30
import mujoco as mj
import multi_bin as bins
import numpy as np
from bin_errors import ARM
from learned_arm import ACTING, Arms
from mujoco.batch import Batch
from pick_poc import PAN, PERIOD, RADIUS, TIP, Workspace, default_workspace
from steady_arm import COMING, NEAR, PLACING, TINY
from steady_arm import SETUP as STEADY

from robo_cleaner import run

STACK, TASK = bins.stack.STACK, bins.pick.TASK
HALF = bins.stack.SIZE / 2
UPRIGHT = np.cos(np.deg2rad(STACK["alignment_max_deg"]))
WALL = bins.pick.DESK + bins.RIM
STANDBY = np.array(bins.pick.CONFIG["posture_rad"]["standby"])
LIMIT = bins.pick.CONFIG["episode_limit_s"]
STAGES = ("unfold", "prepare", *ACTING, "settle")
# What the layout and the errors of an episode change in the compiled scene.
OWN = ("actuator_gainprm", "actuator_biasprm", "actuator_delay", "jnt_range")
OWN += ("geom_friction", "body_pos", "body_quat", "body_mass", "body_inertia")
OWN += ("body_subtreemass", "body_invweight0", "dof_invweight0")
OWN += ("dof_M0",)  # MuJoCo C reads the inertia of a free box from here
# It changes these as well, which do not matter without a photograph.
OTHERS = ("geom_pos", "qpos0", "key_qpos", "cam_pos", "cam_quat", "cam_poscom0")
OTHERS += ("light_poscom0",)
STATE = ("time", "qpos", "qvel", "ctrl", "history", "qacc_warmstart", "xfrc_applied")
SEEN = ("sensordata", "site_xpos", "actuator_force")
JAWS = ("fixed_jaw", "moving_jaw")
FLOORS = tuple(bin_motion.body_name(number) + "_floor" for number in bins.BIN_IDS)
GRIPPED = ("lift", "carry", "lower")
LYING = ("lower", "release", "retreat", "settle")  # the box may touch its bin
# The limits that a box can come near to, in the order of Episodes.worst.
TURN, SIDE, BELOW, MIDDLE, LIFT = range(5)
# How much higher the plan lifts a box than it has to.
SPARE = bins.pick.CONFIG["top_box"]["lift_height_m"] - TASK["lift_min_m"]
SPARE -= bins.pick.CONFIG["wrist_place"]["grip_height_m"] + bins.stack.HEIGHT


class Job(NamedTuple):
    """One episode: whatever is random in it, and the plan of the robot."""

    seed: int  # of the errors
    error: tuple  # names and sizes, see scripts/bin_errors.py
    layout: bin_layout.Layout  # where everything really is
    moves: list


class PlannedError(Exception):
    """Carries the moves out of the pipeline before the arm makes one of them."""


def photographed(seed, error=(), room=None):
    """The episode of a seed, planned from its photograph. None if the robot stops."""

    def keep(moves):
        raise PlannedError(moves)

    fixture = run._fixture(seed, "layout", error)
    try:
        bins.run(tower=True, change_moves=keep, room=room, **fixture)
    except bins.StartError:
        return None
    except PlannedError as plan:
        return Job(seed, error, bin_layout.draw(seed), plan.args[0])


def planned(seed, room=None):
    """The episode of a seed, planned as if the camera had read its layout exactly.

    None if all bins are full. Settings with which no plan exists raise a ValueError.
    """
    layout = bin_layout.draw(seed)
    x, y, turn = layout.tower
    middles = {number: np.array(place[:2]) for number, place in layout.bins.items()}
    empty = tuple(number for number in middles if number not in layout.occupied)
    if not empty:
        return None
    seen = bins.Observation(np.array([x, y]), np.pi / 2 + turn, middles, empty)
    _, moves = bin_motion.plan(seen, None, True, default_workspace(), room)
    return Job(seed, (), layout, moves)


def _watch(spec):
    """Leave out what only a camera sees, and add the sensors of the judge."""
    desk = {f"marker_{number}" for number in bins.pick.DESK_TAGS}
    for geom in list(spec.geoms):
        if geom.name.startswith(("marker_", "grid_")) and geom.name not in desk:
            spec.delete(geom)
    geom, body, tree = mj.mjtObj.mjOBJ_GEOM, mj.mjtObj.mjOBJ_BODY, mj.mjtObj.mjOBJ_XBODY
    pairs = {
        "arm": (tree, "base", None, ""),  # with everything that hangs on it
        "box": (geom, "box", None, ""),
        "fixed_jaw": (geom, "box", body, "gripper"),
        "moving_jaw": (geom, "box", body, "moving_jaw_so101_v1"),
        **{name: (geom, "box", geom, name) for name in ("desk", "support", *FLOORS)},
        "low_desk": (geom, "support", geom, "desk"),
        "low_fixed_jaw": (geom, "support", body, "gripper"),
        "low_moving_jaw": (geom, "support", body, "moving_jaw_so101_v1"),
    }
    # How many contacts there are, and the force of the one that pushes hardest.
    found, force = (
        mj.mjtConDataField.mjCONDATA_FOUND,
        mj.mjtConDataField.mjCONDATA_FORCE,
    )
    for name, (kind, first, other, second) in pairs.items():
        sensor = spec.add_sensor(name=name, type=mj.mjtSensor.mjSENS_CONTACT)
        sensor.objtype, sensor.objname = kind, first
        if other is not None:
            sensor.reftype, sensor.refname = other, second
        sensor.intprm[:3] = 1 << int(found) | 1 << int(force), 2, 1


class OnThreads:
    """The physics of MuJoCo C, on threads of the processor."""

    def __init__(self, model, count, threads):
        self.batch = Batch(model, nsim=count, nthread=threads)
        self.model = {name: self.batch.expand(name) for name in OWN}
        self.data = {name: self.batch.bind(name) for name in (*STATE, *SEEN)}

    def begin(self):
        self.batch.forward()

    def look(self):
        """What the sensors show now. A step leaves them at the moment before it."""
        self.batch.forward()

    def step(self, who, times=1):
        self.batch.step(who, times)


class Rounded(OnThreads):
    """MuJoCo C again, but before every step the state is rounded to 32 bits.

    It shows how far the last digits alone lead two simulations apart.
    """

    def step(self, who, times=1):
        for _ in range(times):
            for name in STATE:
                self.data[name][...] = self.data[name].astype(np.float32)
            super().step(who)


class OnWarp:
    """The same with MuJoCo Warp, which is made for a graphics card.

    An optional package, not one of this project. It counts in 32 bits, and all worlds
    step together, also those whose episode has ended. Without a graphics card it runs
    on the processor, but far slower than MuJoCo C, so only to compare the two. On a
    card it has never run here.
    """

    def __init__(self, model, count, threads, contacts=64, rows=300):
        try:
            import mujoco_warp
        except ImportError as fault:
            hint = "uv run --locked --with mujoco-warp==4.1.0 python scripts/..."
            raise ValueError(f"This engine needs MuJoCo Warp: {hint}") from fault
        self.warp = mujoco_warp
        # It works out the inertia of a box from its mass, and has no dof_M0.
        self.own = [name for name in OWN if name != "dof_M0"]
        self.scene = mujoco_warp.put_model(model, dict.fromkeys(self.own, count))
        # The scene allows few iterations. MuJoCo C stops there too and says nothing.
        kinds = mujoco_warp.OverflowType
        self.lost = int(kinds.ALL & ~(kinds.ITERATIONS | kinds.LS_ITERATIONS))
        self.scene.opt.warn_overflow = self.lost
        self.worlds = mujoco_warp.make_data(
            model, nworld=count, nconmax=contacts, njmax=rows
        )
        self.model = {
            name: np.repeat(getattr(model, name)[None], count, axis=0) for name in OWN
        }
        self.data = {
            name: getattr(self.worlds, name).numpy().astype(float)
            for name in (*STATE, *SEEN)
        }

    def _send(self, target, values, names):
        for name in names:
            array = getattr(target, name)
            if array.size:
                array.assign(values[name].astype(array.numpy().dtype))

    def begin(self):
        self._send(self.scene, self.model, self.own)

    def look(self):
        self._send(self.worlds, self.data, STATE)
        self.warp.forward(self.scene, self.worlds)
        self._fetch()

    def step(self, who, times=1):
        self._send(self.worlds, self.data, STATE)
        for _ in range(times):
            self.warp.step(self.scene, self.worlds)
        self._fetch()

    def _fetch(self):
        if (self.worlds.overflow.numpy() & self.lost).any():
            raise RuntimeError("MuJoCo Warp had no room for all contacts")
        for name, values in self.data.items():
            values[...] = getattr(self.worlds, name).numpy()


ENGINES = {"mujoco": OnThreads, "warp": OnWarp, "rounded": Rounded}


def pose(joints):
    """Position and rotation matrix of many bodies from their free joints."""
    w, x, y, z = joints[:, 3:].T
    turn = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]
    return joints[:, :3], np.array(turn)


def _angle(cosine):
    return np.rad2deg(np.arccos(np.clip(cosine, -1, 1)))


class Episodes:
    """Episodes that run side by side, each with its own arm, layout and plan.

    A controller asks for the plan of the next cycle (stage, plan()) and for what the
    arm reports (encoder(), load(), sent). Then it gives advance() what to add to the
    command. Everything else is for the judge and for the teacher.

    play, late: whether gears turn freely in any of these episodes, and the longest time
    that a command needs in them, in milliseconds.
    light: every box keeps the inertia of the light one, whatever it weighs. This is
    wrong, but the stored weights were taught so, see models/correction/README.md.
    """

    CLOCK = ("cycle", "steps", "last")  # the same for all of them at any moment

    def __init__(
        self, count, *, play=False, late=0, light=False, engine="mujoco", threads=1
    ):
        parts = [*(("play", 1) if play else ()), *(("late", late) if late else ())]
        rebuild = bin_errors.prepare(0, *parts).rebuild

        def prepare(spec):
            rebuild(spec)
            _watch(spec)

        self.count, self.light = count, light
        self.scene = scene = bins.build(
            "apriltag", bins.BIN_IDS, True, False, rebuild=prepare
        )
        self.plain = {name: getattr(scene, name).copy() for name in (*OWN, *OTHERS)}
        self.engine = ENGINES[engine](scene, count, threads)
        self.model, self.data = self.engine.model, self.engine.data
        self.gain, self.shift = (
            self.model[name][:, :, 0]
            for name in ("actuator_gainprm", "actuator_biasprm")
        )
        self.area, self.arms = Workspace.from_model(scene), Arms(count)
        self.dt = scene.opt.timestep
        self.lower, self.upper = scene.actuator_ctrlrange.T
        self.torque = scene.actuator_forcerange[:, 1]
        self.hinges = scene.jnt_qposadr[scene.jnt_type == mj.mjtJoint.mjJNT_HINGE]
        self.motors = scene.jnt_qposadr[scene.actuator_trnid[:, 0]]
        self.speeds = scene.jnt_dofadr[scene.actuator_trnid[:, 0]]
        joints = [scene.joint(number) for number in range(scene.njnt)]
        self.gears = [joint.id for joint in joints if joint.name.endswith("_play")]
        box, low = scene.joint("box_free"), scene.joint("support_free")
        self.box, self.low = (slice(j.qposadr[0], j.qposadr[0] + 7) for j in (box, low))
        self.fall, self.low_fall = (
            slice(j.dofadr[0], j.dofadr[0] + 6) for j in (box, low)
        )
        self.gripper, self.tip = scene.body("gripper").id, scene.site(TIP).id
        sensors = [scene.sensor(number) for number in range(scene.nsensor)]
        self.sensor = {sensor.name: sensor.adr[0] for sensor in sensors}

    def begin(self, jobs):
        """Put every simulation into the state in which its episode begins."""
        self.jobs = jobs = list(jobs)
        if len(jobs) != self.count:
            raise ValueError(f"Expected {self.count} episodes, got {len(jobs)}")
        scene, rested = self.scene, np.zeros(self.count, bool)
        self.force = np.zeros((self.count, 3))  # of the push, in newtons
        self.pushed = np.zeros((self.count, 2), int)  # the steps in which it acts
        for i, job in enumerate(jobs):
            for name, values in self.plain.items():
                getattr(scene, name)[...] = values
            size = bin_errors.sizes(job.error)
            faults = bin_errors.prepare(job.seed, *job.error)
            faults.disturb(scene)
            bin_layout.arrange(scene, dataclasses.replace(job.layout, stored={}))
            play = np.deg2rad(size.get("play", 0))
            scene.jnt_range[self.gears] = -play, play
            scene.actuator_delay[:] = size.get("late", 0) / 1000
            for name in OWN:
                self.model[name][i] = getattr(scene, name)
            if self.light:
                self.model["dof_M0"][i] = self.plain["dof_M0"]
            start = bins.start(scene)
            for name in ("qpos", "ctrl", "history"):
                self.data[name][i] = getattr(start, name)
            rested[i] = faults.rested
            if faults.push is not None:
                self.shove(i, faults.push(job.moves))
        for name in ("time", "qvel", "qacc_warmstart", "xfrc_applied"):
            self.data[name][...] = 0
        self._schedule([job.moves for job in jobs])
        late = self.model["actuator_delay"].max()
        if late > self.seconds[self.stages.index("hold")]:
            raise ValueError(f"The jaws do not hold for as long as {late:g} s")
        self._rest(np.flatnonzero(rested))
        self.engine.begin()
        self._first_look()

    def shove(self, number, push):
        """Give one episode another push."""
        self.force[number], self.pushed[number] = push.force, push.steps(self.dt)

    def _rest(self, who):
        """Let these arms settle first, see start() in scripts/multi_bin.py."""
        steps = round(bin_errors.SETUP["rest_s"] / self.dt)
        if not len(who) or not steps:
            return
        self.engine.begin()
        before = {name: self.data[name].copy() for name in STATE}
        self.engine.step(who, steps)
        joints = np.ix_(who, self.hinges)
        settled = self.data["qpos"][joints]
        for name, values in before.items():
            self.data[name][...] = values
        self.data["qpos"][joints] = settled
        self.data["qacc_warmstart"][...] = 0

    def _schedule(self, plans):
        """The same stages for all of them, with the goals of each."""
        self.stages, seconds, _ = zip(*plans[0], strict=True)
        for plan in plans:
            if [move[:2] for move in plan] != [*zip(self.stages, seconds, strict=True)]:
                raise ValueError("Plans with other stages or times")
        self.seconds = seconds
        self.goals = np.array([[goal for *_, goal in plan] for plan in plans])
        starts = [np.repeat(STANDBY[None], self.count, axis=0)]
        for k in range(len(seconds)):  # where trial() begins the next stage
            starts.append(starts[-1] + (self.goals[:, k] - starts[-1]))
        self.starts = np.stack(starts[:-1], axis=1)
        self.schedule = [
            (k, cycle, round(length / PERIOD))
            for k, length in enumerate(seconds)
            for cycle in range(1, round(length / PERIOD) + 1)
        ]
        self.cycle = 0
        # The bin that a plan aims at is the one below the tip after the carry.
        self.arms.place(self.goals[:, self.stages.index("carry")])
        names = [bin_motion.body_name(number) for number in bins.BIN_IDS]
        numbers = np.array([self.scene.body(name).id for name in names])
        middles = self.model["body_pos"][:, numbers, :2]
        away = np.linalg.norm(middles - self.arms.tip[:, None, :2], axis=2)
        self.target = away.argmin(axis=1)
        self.middle = middles[np.arange(self.count), self.target]

    def _first_look(self):
        """Where the boxes stand before anything has moved."""
        place, axes = pose(self.data["qpos"][:, self.box])
        self.home = place.copy()
        self.heading = np.arctan2(axes[1, 0], axes[0, 0])
        self.base = self.data["qpos"][:, self.low][:, :3].copy()
        self.steps = 0
        self.last = None  # the stage of the step before
        self.reason = np.full(self.count, "", dtype=object)  # of the first fault
        self.where = np.full(self.count, "", dtype=object)  # the stage of it
        self.ended = np.full(self.count, np.nan)  # the time of it, in seconds
        self.worst = np.zeros((self.count, 5))  # share of every limit so far
        self.missing = np.ones(self.count)  # share of the least lift

    def arrays(self):
        """Everything that tells one episode from another, with one row for each."""
        names = ("force", "pushed", "goals", "starts", "target", "middle", "home")
        names += ("heading", "base", "reason", "where", "ended", "worst", "missing")
        state = {name: self.data[name] for name in STATE}
        return state | self.model | {name: getattr(self, name) for name in names}

    @property
    def active(self):
        return self.reason == ""

    @property
    def over(self):
        """Whether nothing is left to do."""
        return self.cycle == len(self.schedule) or not self.active.any()

    @property
    def stage(self):
        """The stage of the next cycle."""
        return self.stages[self.schedule[self.cycle][0]]

    def plan(self):
        """Command, speed and acceleration of the next cycle, like drive_stage()."""
        k, cycle, cycles = self.schedule[self.cycle]
        u, seconds, start = cycle / cycles, self.seconds[k], self.starts[:, k]
        way = self.goals[:, k] - start
        command = start + u * u * (3 - 2 * u) * way
        speed = 6 * u * (1 - u) / seconds * way
        return command, speed, (6 - 12 * u) / seconds**2 * way

    @property
    def sent(self):
        """The last command, with everything that was added to it."""
        return self.data["ctrl"]

    def encoder(self):
        """What encoder() of scripts/bin_errors.py would report of every arm."""
        angles = self.data["qpos"][:, self.motors]
        return bin_errors.read_angle(angles, self.gain, self.shift)

    def load(self):
        """The same for load()."""
        return bin_errors.read_load(self.encoder(), self.sent, self.gain, self.torque)

    def advance(self, extra=None):
        """One control cycle: send the command, step the physics, look at the boxes."""
        stage, (command, *_) = self.stage, self.plan()
        if extra is not None:
            if np.shape(extra) != (self.count, 5):
                raise ValueError("Expected five numbers for every arm")
            fine = np.isfinite(extra).all(axis=1)  # others are not sent, as at the arm
            self._fail(~fine, "Unsafe correction", stage)
            extra = np.where(fine[:, None], extra, 0)
            low, high = self.lower[ARM], self.upper[ARM]
            command[:, ARM] = np.clip(command[:, ARM] + extra, low, high)
        self.data["ctrl"][:] = command
        first, last = self.pushed.T
        for _ in range(round(PERIOD / self.dt)):
            late = round((self.steps + 1) * self.dt, 9) > LIMIT
            self._fail(np.full(self.count, late), "Episode timeout", stage)
            on = (first <= self.steps) & (self.steps < last)
            self.data["xfrc_applied"][:, self.gripper, :3] = self.force * on[:, None]
            self.engine.step(np.flatnonzero(self.active))
            if self.last is not None:
                self._feel(self.last)
            self.steps += 1
            self._look(stage)
            self.last = stage
        _, cycle, cycles = self.schedule[self.cycle]
        if cycle == cycles:
            self._end(stage)
        self.cycle += 1

    def look_back(self):
        """The contacts of the very last state too, which no later step would show.

        For the end of a run. While it learns, scripts/learn_correction.py leaves this
        out: it would move the fingertip that Shelf.take() leaves to the critic, and so
        change the stored weights.
        """
        if self.last is not None:
            self.engine.look()
            self._feel(self.last)

    def _fail(self, fault, reason, stage):
        """Only the first fault of an episode counts, as in trial()."""
        new = fault & self.active
        self.reason[new], self.where[new] = reason, stage
        self.ended[new] = self.steps * self.dt

    def _near(self, limit, share):
        """How near every episode has come to a limit before its first fault."""
        now = self.active
        self.worst[now, limit] = np.maximum(self.worst[now, limit], share[now])

    def _contacts(self, name):
        return self.data["sensordata"][:, self.sensor[name]]

    def _pressed(self, name):
        """Not only near. The force begins with the part across the surface."""
        return self.data["sensordata"][:, self.sensor[name] + 1] > 0

    def _of_target(self, look):
        """The answer for the bin that every episode aims at."""
        every = np.stack([look(name) for name in FLOORS])
        return every[self.target, np.arange(self.count)]

    def _feel(self, stage):
        """The fingertip and the contacts as they were at the step before."""
        tip = self.data["site_xpos"][:, self.tip]
        far = np.linalg.norm(tip[:, :2] - PAN, axis=1) > RADIUS
        beside = (tip[:, :2] < self.area.lower) | (tip[:, :2] > self.area.upper)
        outside = far | beside.any(axis=1) | (tip[:, 2] < self.area.top)
        self._fail(outside, "out_of_bounds", stage)
        jaws = sum(self._contacts(name) for name in JAWS)
        allowed = jaws.copy()
        if stage in LYING:
            allowed += self._of_target(self._contacts)
        elif stage != "carry":
            allowed += self._contacts("desk") + self._contacts("support")
        wrong = (self._contacts("arm") > jaws) | (self._contacts("box") > allowed)
        self._fail(wrong, "Unexpected contact", stage)
        one, other = (self._pressed(name) for name in JAWS)
        if stage in GRIPPED:
            self._fail(~(one & other), "Lost grip", stage)
        if stage == "settle":
            lies = self._of_target(self._pressed) & ~one & ~other
            self._fail(~lies, "Invalid support or gripper contact on box", stage)
            free = ~self._pressed("low_fixed_jaw") & ~self._pressed("low_moving_jaw")
            stands = self._pressed("low_desk") & free
            wrong = "Invalid support or gripper contact on support"
            self._fail(~stands, wrong, stage)

    def _look(self, stage):
        """The same limits in the same order as in trial() of scripts/bin_motion.py."""
        place, axes = pose(self.data["qpos"][:, self.box])
        below, floor = pose(self.data["qpos"][:, self.low])
        fell = np.minimum(place[:, 2], below[:, 2]) < self.area.top
        self._fail(fell, "Box fell off the desk", stage)

        shift = np.linalg.norm(below - self.base, axis=1)
        self._near(BELOW, shift / STACK["support_shift_max_m"])
        self._near(BELOW, _angle(floor[2, 2]) / STACK["alignment_max_deg"])
        lost = (shift > STACK["support_shift_max_m"]) | (floor[2, 2] < UPRIGHT)
        self._fail(lost, "Disturbed lower box", stage)

        if stage in ("close", "hold", "lift"):
            aside = np.linalg.norm(place[:, :2] - self.home[:, :2], axis=1)
            self._near(SIDE, aside / STACK["center_max_m"])
            self._fail(aside > STACK["center_max_m"], "Not a vertical lift", stage)

        heading = np.arctan2(axes[1, 0], axes[0, 0]) - self.heading
        least = np.minimum(np.cos(heading), axes[2, 2])
        self._near(TURN, _angle(least) / STACK["alignment_max_deg"])
        self._fail(least < UPRIGHT, "Upper box turned", stage)

        self.bottom = place[:, 2] - np.abs(axes[2]).T @ HALF
        self.surface = below[:, 2] + np.abs(floor[2]).T @ HALF
        if stage == "carry":
            low = self.bottom <= np.maximum(WALL, self.surface)
            self._fail(low, "Insufficient clearance", stage)
        if stage == "settle":
            self._fail(self._moves(self.fall), "box is still moving", stage)
            off = np.linalg.norm(place[:, :2] - self.middle, axis=1)
            self._near(MIDDLE, off / STACK["center_max_m"])
            self._fail(off > STACK["center_max_m"], "Off centre", stage)
            self._fail(self._moves(self.low_fall), "support is still moving", stage)

    def _moves(self, box):
        """Whether a corner of this box may be too fast, see check_rest()."""
        speed = self.data["qvel"][:, box]
        fast = np.linalg.norm(speed[:, :3], axis=1)
        fast += np.linalg.norm(speed[:, 3:], axis=1) * np.linalg.norm(HALF)
        return ~(fast < TASK["rest_speed_m_s"])

    def _end(self, stage):
        """What is asked once, at the end of a stage."""
        if stage == "hold":
            empty, held = self._hand()
            self._fail(empty, "empty_grasp", stage)
            self._fail(~held, "holding_unknown", stage)
        if stage == "lift":
            above = self.bottom - self.surface - TASK["lift_min_m"]
            self._near(LIFT, 1 - above / SPARE)
            now, share = self.active, np.clip(-above / TASK["lift_min_m"], 0, 1)
            self.missing[now] = share[now]
            self._fail(above < 0, "Incomplete lift", stage)

    def _hand(self):
        """_empty_hand() of scripts/bin_motion.py: surely empty, and surely not.

        The torque that a step leaves is that of the moment before it, so this works out
        the one of now. The jaws have held for longer than a command needs, see begin().
        """
        angle = self.data["qpos"][:, self.motors[-1]]
        error = angle - self.sent[:, -1]
        shift, *slopes = self.model["actuator_biasprm"][:, -1, :3].T
        speed = self.data["qvel"][:, self.speeds[-1]]
        torque = self.gain[:, -1] * self.sent[:, -1] + shift
        torque += slopes[0] * angle + slopes[1] * speed
        torque = np.clip(torque, -self.torque[-1], self.torque[-1])
        near = np.abs(error) <= bins.TASK["empty_angle_error_rad"]
        unloaded = bins.TASK["empty_torque_max_nm"]
        empty = near & (np.abs(torque) <= unloaded)
        return empty, (error > 0) & (torque < -unloaded)


class SteadyArms:
    """scripts/steady_arm.py for all episodes at once, with all of its parts.

    A test holds it against the one that drives the arm in a real result.
    """

    CLOCK = ("share", "risen", "placed")

    def __init__(self, episodes):
        self.episodes = episodes
        self.now = Arms(episodes.count)
        self.past = {}  # the arms in all postures of a measurement, by its cycle

    def begin(self):
        episodes = self.episodes
        stages = [episodes.stages[k] for k, *_ in episodes.schedule]
        self.first, self.second = stages.index("prepare"), stages.index("approach")
        for cycle in (self.first, self.second):
            if cycle not in self.past:
                self.past[cycle] = Arms((cycle + 1 - 2 * NEAR) * episodes.count)
        self.angles, self.lacking, self.jaws = [], [], []
        self.give, self.lag, self.swing = np.zeros((3, episodes.count, 5))
        self.soft = np.zeros(episodes.count, bool)
        self.share = self.risen = self.placed = 0.0

    def arrays(self):
        """What it has measured of every arm, see Episodes.arrays()."""
        return {name: getattr(self, name) for name in ("give", "lag", "swing", "soft")}

    def __call__(self):
        """What to add to the next command, see SteadyArm.correct()."""
        episodes = self.episodes
        cycle, stage = episodes.cycle, episodes.stage
        command, speed, acceleration = episodes.plan()
        if cycle <= self.second:
            angles = episodes.encoder()[:, ARM]
            self.angles.append(angles)
            self.lacking.append(episodes.sent[:, ARM] - angles)
            self.jaws.append(command[:, -1:])
            if cycle in self.past:
                self._measure(self.past[cycle])
        if cycle < self.first:
            return np.zeros((episodes.count, 5))
        self.now.place(command)
        growth = PERIOD / max(STEADY["blend_s"], PERIOD)
        self.share = min(1.0, self.share + growth)
        weight = self.now.weight
        side = np.clip(weight / max(STEADY["lean_load_nm"], TINY), -1, 1)
        extra = self.give * weight
        extra += self.lag * speed[:, ARM] + self.swing * acceleration[:, ARM]
        extra += np.deg2rad(STEADY["lean_deg"]) * side
        extra *= self.share
        way = growth if stage in COMING else -growth
        self.risen = min(1.0, max(0.0, self.risen + way))
        if self.risen:
            extra += self.risen * self._higher()
        if stage in PLACING:
            self.placed = min(1.0, self.placed + growth)
            extra += self.placed * self._to_middle() * self.soft[:, None]
        return extra

    def _measure(self, arms):
        """Least squares for every joint, see SteadyArm.measure()."""
        angles, lacking, jaws = (
            np.stack(readings, axis=1)
            for readings in (self.angles, self.lacking, self.jaws)
        )
        middle, span = slice(NEAR, -NEAR), NEAR * PERIOD
        postures = np.concatenate([angles, jaws], axis=2)[:, middle]
        arms.place(postures.reshape(-1, 6))
        torque = arms.weight.reshape(*postures.shape[:2], 5)
        before, now = angles[:, : -2 * NEAR], angles[:, middle]
        after = angles[:, 2 * NEAR :]
        speed = (after - before) / (2 * span)
        acceleration = (after - 2 * now + before) / span**2
        torque += arms.model.dof_frictionloss[ARM] * np.sign(speed)
        causes = np.stack([torque, speed, acceleration], axis=-1)
        lacking = lacking[:, middle]
        count = len(angles)
        common = _least(causes.reshape(count, -1, 3), lacking.reshape(count, -1))
        usual = np.sqrt((causes**2).mean(axis=(1, 2)))
        share = max(STEADY["common_readings"], TINY)
        hint = share * usual[:, :, None] * np.eye(3)
        meant = np.einsum("nij,nj->ni", hint, np.maximum(common, 0))
        found = [
            _least(
                np.concatenate([causes[:, :, joint], hint], axis=1),
                np.concatenate([lacking[:, :, joint], meant], axis=1),
            )
            for joint in range(5)
        ]
        self.give, self.lag, self.swing = np.maximum(found, 0).transpose(2, 1, 0)
        load = (torque**2).sum(axis=1)
        mean = (self.give * load).sum(axis=1) / load.sum(axis=1)
        self.soft = mean > STEADY["soft_rad_nm"]

    def _higher(self):
        shift, _ = self.now.moves()
        up = np.repeat([[0, 0, STEADY["rise_m"]]], len(shift), axis=0)
        extra = np.zeros((len(shift), 5))
        extra[:, 1:3] = _least(shift[:, :, 1:3], up)
        return extra

    def _to_middle(self):
        shift, _ = self.now.moves()
        carried = -TASK["box_mass_kg"] * self.now.model.opt.gravity[2]
        aim = np.zeros((len(shift), 3))
        aim[:, :2] = np.einsum("nij,nj->ni", shift[:, :2], self.give * shift[:, 2])
        aim *= carried
        beyond = bins.TASK["carry_offset_m"][1]
        aim[:, 1] -= np.copysign(beyond, self.now.tip[:, 1] - PAN[1])
        shift[:, :, 0] += shift[:, :, 4]
        shift[:, :, 1:3] -= shift[:, :, 3:4]
        turns = np.linalg.solve(shift[:, :, :3], aim[:, :, None])[:, :, 0]
        pan, lift, elbow = turns.T
        return np.stack([pan, lift, elbow, -lift - elbow, pan], axis=1)


def _least(causes, effects):
    """Least squares for many small problems of the same size."""
    q, r = np.linalg.qr(causes)
    size = np.abs(np.diagonal(r, axis1=1, axis2=2))
    good = size.min(axis=1) > 1e-10 * size.max(axis=1)
    aim = np.einsum("nki,nk->ni", q, effects)[:, :, None]
    found = np.empty(size.shape)
    found[good] = np.linalg.solve(r[good], aim[good])[:, :, 0]
    for i in np.flatnonzero(~good):  # an arm that has not moved, as in SteadyArm
        found[i] = np.linalg.lstsq(causes[i], effects[i])[0]
    return found


class Shelf:
    """The same moment of many episodes, to go on from there again and again.

    things: what belongs to an episode, each with arrays() and CLOCK.
    """

    def __init__(self, *things):
        self.things = things
        self.kept = [{} for _ in things]

    def put(self):
        """Keep the present moment of all episodes that are still active."""
        good = self.things[0].active
        for thing, kept in zip(self.things, self.kept, strict=True):
            for name, values in thing.arrays().items():
                kept.setdefault(name, []).append(values[good].copy())
        self.clocks = [
            {name: getattr(thing, name) for name in thing.CLOCK}
            for thing in self.things
        ]

    def close(self):
        """Call this after the last put(). Returns how many moments there are."""
        for kept in self.kept:
            for name, parts in kept.items():
                kept[name] = np.concatenate(parts)
        return len(self.kept[0]["qpos"])

    def take(self, who):
        """Go on from the moments with these numbers, one for every simulation.

        What MuJoCo works out from the state, like the place of the fingertip, comes
        with the next step only. So the critic of scripts/learn_correction.py sees that
        of the last episode once. The stored weights come from this.
        """
        for thing, kept, clock in zip(self.things, self.kept, self.clocks, strict=True):
            for name, values in thing.arrays().items():
                values[...] = kept[name][who]
            for name, value in clock.items():
                setattr(thing, name, value)


def for_jobs(jobs, **options):
    """Episodes with a scene that has all that these jobs need."""
    sizes = [bin_errors.sizes(job.error) for job in jobs]
    play = any(size.get("play", 0) for size in sizes)
    late = max(size.get("late", 0) for size in sizes)
    return Episodes(len(jobs), play=play, late=late, **options)


def simulate(episodes, jobs, correct=None, until="settle"):
    """Run these episodes to the end of a stage. correct() makes the correction."""
    episodes.begin(jobs)
    if correct is not None:
        correct.begin()
    last = episodes.stages.index(until)
    while not episodes.over and episodes.schedule[episodes.cycle][0] <= last:
        episodes.advance(correct() if correct is not None else None)
    episodes.look_back()


def report(title, episodes, until="settle"):
    """How many episodes were kept, and where the others ended."""
    lost = Counter(zip(episodes.where, episodes.reason, strict=True))
    del lost["", ""]
    faults = [f"{n} x {why} in {stage}" for (stage, why), n in lost.most_common()]
    kept = f"{title}: kept {episodes.active.sum()} of {episodes.count}"
    if until != "settle":
        kept += f" until the end of {until}"
    print("; ".join([kept, *faults]), flush=True)


def compare(jobs, until, engine="warp", steady=False):
    """MuJoCo C and another engine with the same controller. Distances in mm."""
    pair = one, other = [for_jobs(jobs, engine=name) for name in ("mujoco", engine)]
    arms = [SteadyArms(episodes) if steady else None for episodes in pair]
    for episodes, arm in zip(pair, arms, strict=True):
        episodes.begin(jobs)
        if arm is not None:
            arm.begin()
    apart, begun = {}, time.perf_counter()
    for k, *_ in one.schedule:
        stage = one.stages[k]
        if k > one.stages.index(until) or (one.over and other.over):
            break
        for episodes, arm in zip(pair, arms, strict=True):
            episodes.advance(arm() if arm is not None else None)
        both = one.active & other.active
        if not both.any():
            continue  # no pair is left to measure
        way = one.data["qpos"] - other.data["qpos"]
        tip = (one.data["site_xpos"] - other.data["site_xpos"])[:, one.tip]
        gaps = way[:, one.box][:, :3], way[:, one.low][:, :3], tip
        far = [1000 * np.linalg.norm(gap[both], axis=1).max(initial=0) for gap in gaps]
        apart[stage] = np.maximum(apart.get(stage, 0), far)
    for episodes in pair:
        episodes.look_back()
    seconds = time.perf_counter() - begun
    print(f"{len(jobs)} worlds, {engine} against MuJoCo C, largest distances in mm")
    for stage, (box, low, tip) in apart.items():
        print(f"  {stage:9} box {box:.4f}  lower box {low:.4f}  fingertip {tip:.4f}")
    same = (one.reason == other.reason) & (one.where == other.where)
    print(f"  the same verdict in {same.sum()} of {len(jobs)}, after {seconds:.0f} s")
    return apart, same


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds", type=int, nargs=2, default=(1000, 1029), metavar=("FIRST", "LAST")
    )
    parser.add_argument(
        "--error", nargs="+", action="extend", default=[], metavar="NAME SIZE"
    )
    parser.add_argument("--steady", action="store_true", help="scripts/steady_arm.py")
    parser.add_argument(
        "--until", choices=STAGES, default="settle", help="the last stage to run"
    )
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--speed", action="store_true", help="steps per second as well")
    parser.add_argument(
        "--engine",
        choices=ENGINES,
        default="mujoco",
        help="another one is compared with MuJoCo C. rounded: C with 32 bits",
    )
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    if args.engine != "mujoco" and (args.speed or args.threads != 1):
        parser.error("--engine compares on one thread, without --speed or --threads")
    try:
        error = bin_errors.read(args.error)
        room = STEADY["room_m"] if args.steady else None
        found = [photographed(seed, error, room) for seed in range(first, last + 1)]
        jobs = [job for job in found if job is not None]
        if stopped := len(found) - len(jobs):
            print(f"{stopped} of {len(found)} stopped before the first move")
        if not jobs:
            return
        if args.engine != "mujoco":
            compare(jobs, args.until, args.engine, args.steady)
            return
        episodes = for_jobs(jobs, threads=args.threads)
    except ValueError as fault:
        parser.error(str(fault))
    correct = SteadyArms(episodes) if args.steady else None
    begun = time.perf_counter()
    simulate(episodes, jobs, correct, args.until)
    seconds = time.perf_counter() - begun
    report(bin_errors.label(error) or "no error", episodes, args.until)
    goals = zip(episodes.target, jobs, strict=True)
    wrong = sum(bins.BIN_IDS[k] not in eval30.asked(job.layout) for k, job in goals)
    if wrong:
        print(f"{wrong} of {len(jobs)} went to another bin than eval30.py asks for")
    if args.speed:
        whole = episodes.steps * episodes.dt
        steps = np.nan_to_num(episodes.ended, nan=whole).sum() / episodes.dt
        threads = episodes.engine.batch.nthread
        print(f"{steps / seconds:,.0f} steps a second, all in, {threads} threads")


if __name__ == "__main__":
    main()
