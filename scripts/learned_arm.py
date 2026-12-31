"""A small learned correction on top of the command of another controller.

A network with two hidden layers of 64 looks at the arm in every control cycle and moves
the fingertip a little: along the closing jaws, across them, up, and by turning and
leaning the tool. It sees only what a real arm can tell: the angles of its encoders, the
load of its motors, its own commands, and through the plan where the photograph showed
the box. How far it may go along and about each of these axes, and how far in one cycle,
stands in [learned_arm] of config/robo_cleaner.toml. With an answer of 0 the other
controller drives alone.

scripts/learn_correction.py makes the weights in models/correction/. They were learned
in the simulation and say nothing about a real arm.

Usage (from the repository root), on top of scripts/steady_arm.py and of v0.9.1:
    uv run --locked python scripts/eval30.py --error together 1 --control learned
    uv run --locked python scripts/eval30.py --error soft 0.9 --control learned released
"""

import json

import mujoco as mj
import numpy as np
import pick_place as pick
import steady_arm
from bin_errors import ARM, encoder, load
from mujoco.batch import Batch
from pick_poc import PAN, PERIOD, TIP

from robo_cleaner.config import ROOT

SETUP = pick.CONFIG["learned_arm"]
WEIGHTS = ROOT / "models" / "correction"
BELOW = ("steady", "released")  # the controllers that it can stand on
# Before the approach it only watches. When the arm holds still at the end, it lets go.
ACTING = ("approach", "descend", "close", "hold", "lift", "carry", "lower")
ACTING += ("release", "retreat")
AXES = 5  # along the closing jaws, across them, up, turn, lean
SIZE, CHANGE, UNIT = (  # of every axis. The unit is that of the inputs, not a limit
    np.array([SETUP[f"{kind}_m"]] * 3 + [np.deg2rad(SETUP[f"{kind}_deg"])] * 2)
    for kind in ("size", "change", "unit")
)
GENTLE = CHANGE / 10  # in one cycle, while the jaws may still be around the box
PAST = 3  # cycles that it remembers
INPUTS = AXES * (PAST + 4) + 7 + len(ACTING)


def shares(offset, limit):
    """Every axis as a share of its limit. One that may not move at all has none."""
    none = np.zeros_like(offset)
    return np.divide(offset, limit, out=none, where=limit > 0)


class Arms:
    """The arm alone, as the planner knows it, in many postures at once."""

    def __init__(self, count):
        self.model = model = pick.arm_model(pick.READY)
        model.opt.disableflags |= mj.mjtDisableBit.mjDSBL_CONTACT  # it only poses
        self.batch = Batch(model, nsim=count, nthread=1)
        self.site = model.site(TIP).id
        self.hand = model.site_bodyid[self.site]
        self.postures = self.batch.bind("qpos")
        self.torques = self.batch.bind("qfrc_bias")
        self.places = self.batch.bind("site_xpos")
        self.turns = self.batch.bind("site_xmat")

    def place(self, postures):
        self.postures[:] = postures
        self.batch.forward(stage=mj.mjtStage.mjSTAGE_VEL)

    @property
    def weight(self):
        """Torque in N m that holds the arm still, for every joint."""
        return self.torques[:, ARM].copy()

    @property
    def tip(self):
        return self.places[:, self.site]

    @property
    def closing(self):
        """The direction in which the jaws close."""
        return self.turns[:, self.site].reshape(-1, 3, 3)[:, :, 2]

    def moves(self):
        """How far every joint moves the tip and how far it turns it, for x, y and z."""
        shift, turn = self.batch.jac(self.hand, self.tip)
        return shift[:, :, ARM], turn[:, :, ARM]

    def frame(self):
        """The same for the five axes of the correction, as one square matrix."""
        shift, turn = self.moves()
        flat = self.closing[:, :2]
        x, y = (flat / np.linalg.norm(flat, axis=1)[:, None]).T[:, :, None]
        side = turn[:, :, 1]  # the axis of the shoulder lift, across the whole arm
        rows = [
            x * shift[:, 0] + y * shift[:, 1],
            x * shift[:, 1] - y * shift[:, 0],
            shift[:, 2],
            turn[:, 2],
            np.einsum("ni,nij->nj", side, turn),
        ]
        return np.stack(rows, axis=1)


class Net:
    """Layers of weights and shifts in turn, with tanh in between."""

    def __init__(self, layers):
        self.layers = layers

    def run(self, values):
        """The values of every layer, the answer last."""
        seen = [values]
        for k in range(0, len(self.layers), 2):
            values = values @ self.layers[k] + self.layers[k + 1]
            if k + 2 < len(self.layers):
                values = np.tanh(values)
            seen.append(values)
        return seen

    def __call__(self, values):
        return self.run(values)[-1]


class Correction:
    """What a network gets to see of many arms, and what becomes of its answers."""

    def __init__(self, count):
        self.count = count
        self.arms = Arms(count)
        self.begin()

    def begin(self):
        self.offset = np.zeros((self.count, AXES))  # of the tip from the other command
        self.gaps = np.zeros((self.count, PAST, 5))
        self.due = self.angles = None  # the plan and the encoders one cycle ago
        self.stage, self.cycles = None, 0

    CLOCK = ("stage", "cycles")

    def arrays(self):
        """What it remembers of every arm, see Episodes.arrays() of pick_batch.py."""
        names = ("offset", "gaps", "due", "angles")
        return {name: getattr(self, name) for name in names}

    def look(self, stage, command, angles, sent, share):
        """The inputs of the network. None in the stages in which it does not act.

        command: the plan for the next cycle. sent: the last command. angles and share:
        what the servos report, see encoder() and load(). Six joints of every arm each.
        """
        self.cycles = self.cycles + 1 if stage == self.stage else 1
        self.stage = stage
        if self.due is None:
            self.due, self.angles = command, angles
        moved = (angles - self.angles)[:, ARM]
        self.gaps = np.roll(self.gaps, 1, axis=1)
        self.gaps[:, 0] = (angles - self.due)[:, ARM]
        self.due, self.angles = command.copy(), angles.copy()
        if stage not in ACTING:
            return None
        self.arms.place(command)
        self.frame = self.arms.frame()

        def at_the_tip(joints):
            """Small values stay as they are. Large ones must not drown the others."""
            return np.arcsinh(np.einsum("nij,nj->ni", self.frame, joints) / UNIT)

        tip, way = self.arms.tip, self.arms.closing
        out = tip[:, :2] - PAN
        turn = np.arctan2(way[:, 1], way[:, 0]) - np.arctan2(out[:, 1], out[:, 0])
        (radius, far), (height, high) = SETUP["radius_m"], SETUP["height_m"]
        others = [
            np.clip((angles - sent)[:, 5] / SETUP["unit_jaw_rad"], -5, 5),
            share[:, 5],
            (np.linalg.norm(out, axis=1) - radius) / far,
            (tip[:, 2] - pick.DESK - height) / high,
            np.sin(turn),
            np.cos(turn),
            np.full(self.count, self.cycles * PERIOD),
        ]
        parts = [
            *(at_the_tip(gap) for gap in self.gaps.transpose(1, 0, 2)),
            at_the_tip((sent - angles)[:, ARM]),
            at_the_tip(moved),
            SETUP["load_factor"] * share[:, ARM],
            shares(self.offset, SIZE),
            np.stack(others, axis=1),
            np.eye(len(ACTING))[[ACTING.index(stage)] * self.count],
        ]
        return np.concatenate(parts, axis=1, dtype=np.float32)

    def turn(self, answer):
        """Move the offset by the answer, a share of the change that a cycle allows.

        Returns it for the five joints of every arm. Without an answer it goes back to
        nothing, as fast as it may.
        """
        if answer is None:
            if not self.offset.any():
                return np.zeros((self.count, 5))
            return self.lead(0.0, CHANGE)
        return self.move(np.clip(answer, -1, 1) * CHANGE)

    def lead(self, goal, most):
        """Bring the offset to this one, by so much in a cycle. No network is asked."""
        self.arms.place(self.due)
        self.frame = self.arms.frame()
        return self.move(np.clip(goal - self.offset, -most, most))

    def move(self, step):
        self.offset = np.clip(self.offset + step, -SIZE, SIZE)
        return np.linalg.solve(self.frame, self.offset[:, :, None])[:, :, 0]


class LearnedArm:
    """Corrects the commands of one episode. trial() asks it once per control cycle."""

    def __init__(self, below, net):
        self.below, self.net = below, net
        self.correction = Correction(1)
        self.way = []  # the plan and the offset of every cycle of this attempt
        self.back = False

    def __call__(self, stage, model, data, command, speed, acceleration):
        """The one place that reads the arm: its encoders, its motors, the command."""
        base = np.zeros(5)
        if self.below is not None:
            base = self.below(stage, model, data, command, speed, acceleration)
        seen = command, encoder(model, data), data.ctrl.copy(), load(model, data)
        inputs = self.correction.look(stage, *(values[None] for values in seen))
        if stage == "retry":
            self.back = True
            return base + self.correction.lead(self.before(command), GENTLE)[0]
        if self.back:  # another plan begins
            self.way, self.back = [], False
        answer = None if inputs is None else self.net(inputs)
        extra = self.correction.turn(answer)[0]
        self.way.append((command[ARM].copy(), self.correction.offset[0]))
        return base + extra

    def before(self, command):
        """The offset that this posture of the plan had on the way to the box.

        With an empty hand the arm goes back over the tower as it has come. No network
        has learned that. What let the open jaws pass there on the way in should let
        them pass once more. Of several cycles with this posture the last one counts.
        """
        postures, offsets = map(np.array, zip(*reversed(self.way), strict=True))
        return offsets[np.linalg.norm(postures - command[ARM], axis=1).argmin()]


def settings(below):
    """The settings to which a network on this controller belongs, as text for its file.

    On top of the steady arm its table counts as well. v0.9.1 does not read that one.
    """
    tables = ("learned_arm", "steady_arm") if below == "steady" else ("learned_arm",)
    return json.dumps({table: pick.CONFIG[table] for table in tables})


def read(path, below):
    """The network in a file, if it was learned on this controller and with the settings
    that count now. Both networks have the same size, so nothing else would tell."""
    with np.load(path, allow_pickle=False) as stored:
        learned = json.loads(str(stored["settings"]))
        if learned.keys() != json.loads(settings(below)).keys():
            raise ValueError(f"{path.name} was not learned on {below}")
        for table, then in learned.items():
            now = pick.CONFIG[table]
            names = [k for k in {**then, **now} if then.get(k) != now.get(k)]
            if names:
                others = f"other values of {', '.join(names)} in [{table}]"
                raise ValueError(f"{path.name} was learned with {others}")
        count = sum(name.startswith("layer_") for name in stored.files)
        net = Net([stored[f"layer_{k}"] for k in range(count)])
    if net.layers[0].shape[0] != INPUTS or net.layers[-1].shape != (AXES,):
        raise ValueError(f"{path.name} belongs to another network")
    return net


def options(parts=()):
    """Options of multi_bin.run() for one episode. The part says what it stands on."""
    below = parts[0] if parts else BELOW[0]
    if len(parts) > 1 or below not in BELOW:
        raise ValueError(f"The learned arm stands on one of: {', '.join(BELOW)}")
    net = read(WEIGHTS / f"{below}.npz", below)
    if below == "released":
        return {"steer": LearnedArm(None, net)}
    rival = steady_arm.options()
    return rival | {"steer": LearnedArm(rival["steer"], net)}
