"""Keep the planned path with an arm that gives way, follows late and has play.

A correction without learning on top of the plan. It knows what a real arm can tell: its
own commands and the angles of its encoders. The weight of the arm comes from the model
that the planner uses as well. Every part can be left out to measure what it brings:

    sag      raise the command by what the servos give way under the weight of the arm
    lag      send it ahead by what they stay behind while they move
    lean     lift the joints that carry weight against the play of their gears
    rise     come in higher above the tower, so that a low arm does not hit the box
    grip     go down with more room beside the box, close the jaws around its middle
    landing  bring the box to the middle of its bin if the servos are soft

How far every servo gives way and how late it is gets measured in every episode, while
the arm unfolds and turns to the side of the boxes. It unfolds exactly as planned.

Usage (from the repository root), with all parts and with two of them:
    uv run --locked python scripts/eval30.py --error together 1 --control steady
    uv run --locked python scripts/eval30.py --error soft 0.9 --control steady sag lag
"""

import mujoco as mj
import numpy as np
import pick_place as pick
from bin_errors import ARM, encoder
from pick_poc import PAN, PERIOD, TIP

SETUP = pick.CONFIG["steady_arm"]
PARTS = ("sag", "lag", "lean", "rise", "grip", "landing")
# The open jaws are on their way over the tower, or go back over it with an empty hand.
COMING = ("prepare", "approach", "retry")
PLACING = ("lower", "release", "retreat", "settle")  # the arm is at the bin
NEAR = 2  # cycles before and after, for the speed from readings in whole steps
TINY = 1e-6  # stands for a setting of 0, by which nobody can divide


class SteadyArm:
    """Corrects the commands of one episode. trial() asks it once per control cycle.

    SteadyArms of scripts/pick_batch.py does the same for many arms at once, to learn on
    top of it. Whoever changes one of them has to change both. A test compares them.
    """

    def __init__(self, parts=PARTS):
        self.parts = parts
        self.model = pick.arm_model(pick.READY)
        self.posture = mj.MjData(self.model)  # of this model, not of the simulation
        self.tip = self.posture.site(TIP)
        self.readings = []  # postures and what they lacked of the command
        self.give = self.lag = self.swing = None  # per joint, rad per N m, s, s^2
        self.done = self.soft = False
        self.share = self.risen = self.placed = 0.0

    def __call__(self, stage, model, data, command, speed, acceleration):
        """The one place that reads the arm: its encoders and the last command sent."""
        angles = encoder(model, data)[ARM]
        lacking = data.ctrl.copy()[ARM] - angles
        return self.correct(stage, angles, lacking, command, speed, acceleration)

    def correct(self, stage, angles, lacking, command, speed, acceleration):
        """What to add to the planned command of the five arm joints, in radians."""
        if not self.done:
            self.readings.append((np.append(angles, command[-1]), lacking))
            if stage == "unfold":
                return np.zeros(5)
            # Once more after prepare, where the shoulder turns for the first time.
            self.done = stage != "prepare"
            if self.give is None or self.done:
                self.measure()
        growth = PERIOD / max(SETUP["blend_s"], PERIOD)
        self.share = min(1.0, self.share + growth)
        weight = self.weight(command)
        extra = np.zeros(5)
        if "sag" in self.parts:
            extra += self.give * weight
        if "lag" in self.parts:
            extra += self.lag * speed[ARM] + self.swing * acceleration[ARM]
        if "lean" in self.parts:
            side = np.clip(weight / max(SETUP["lean_load_nm"], TINY), -1, 1)
            extra += np.deg2rad(SETUP["lean_deg"]) * side
        extra *= self.share
        if "rise" in self.parts:
            way = growth if stage in COMING else -growth
            self.risen = min(1.0, max(0.0, self.risen + way))
            extra += self.risen * self.higher()
        if "landing" in self.parts and self.soft and stage in PLACING:
            self.placed = min(1.0, self.placed + growth)
            extra += self.placed * self.to_middle()
        return extra

    def weight(self, posture):
        """Torque in N m that holds the arm still in this posture, for every joint."""
        self.posture.qpos[:] = posture
        mj.mj_forward(self.model, self.posture)
        return self.posture.qfrc_bias[ARM].copy()

    def measure(self):
        """Give, lag and swing of the servos, by least squares.

        What a joint lacks of its command = give * torque that weight and friction ask
        for + lag * speed + swing * acceleration. A wrong zero of an encoder does not
        matter here. If all masses are wrong by the same share, the give is wrong the
        other way, and give * torque stays right. Play does not show in the encoders.

        First all five joints together, then each on its own. What they have in common
        counts there like less than one reading, enough for a joint that has not moved.
        """
        postures, lacking = map(np.array, zip(*self.readings, strict=True))
        middle = slice(NEAR, -NEAR)
        torque = np.array([self.weight(posture) for posture in postures[middle]])
        angles, span = postures[:, ARM], NEAR * PERIOD
        before, now, after = angles[: -2 * NEAR], angles[middle], angles[2 * NEAR :]
        speed = (after - before) / (2 * span)
        acceleration = (after - 2 * now + before) / span**2
        torque += self.model.dof_frictionloss[ARM] * np.sign(speed)
        causes = np.stack([torque, speed, acceleration], axis=-1)
        lacking = lacking[middle]
        common = np.linalg.lstsq(causes.reshape(-1, 3), lacking.ravel())[0]
        usual = np.sqrt((causes**2).mean(axis=(0, 1)))
        hint = max(SETUP["common_readings"], TINY) * np.diag(usual)
        found = []
        for joint in range(5):
            rows = np.vstack([causes[:, joint], hint])
            wanted = np.append(lacking[:, joint], hint @ np.maximum(common, 0))
            found.append(np.linalg.lstsq(rows, wanted)[0])
        # A stiff servo lacks less than one step of its encoder. That may come out as
        # less than nothing.
        self.give, self.lag, self.swing = np.maximum(found, 0).T
        load = (torque**2).sum(axis=0)
        self.soft = self.give @ load / load.sum() > SETUP["soft_rad_nm"]

    def moves(self):
        """How far every joint moves the tip, in metres per radian, for x, y and z.

        weight() has just put the model into the planned posture.
        """
        jac = np.empty((3, self.model.nv))
        mj.mj_jacSite(self.model, self.posture, jac, None, self.tip.id)
        return jac

    def higher(self):
        """Joint angles that lift the tool straight up, by two joints only.

        The plan leaves the open jaws little room above the box, and the wrist cannot
        point down from much higher. So the tool leans a bit until it goes down.
        """
        straight_up = [0, 0, SETUP["rise_m"]]
        lift, elbow = np.linalg.lstsq(self.moves()[:, 1:3], straight_up)[0]
        return np.array([0, lift, elbow, 0, 0])

    def to_middle(self):
        """Joint angles that bring the box over the middle of its bin.

        The planner aims beyond it, because stiff servos jerk and the box slips in the
        jaws. Soft ones do not. They give way to the weight of the box instead, and that
        moves it sideways. The tool keeps its height, its heading and points down, as in
        waypoint().
        """
        beyond = pick.CONFIG["multi_bin"]["carry_offset_m"][1]
        jac = self.moves()
        carried = -pick.TASK["box_mass_kg"] * self.model.opt.gravity[2]
        x, y = jac[:2, ARM] @ (self.give * jac[2, ARM] * carried)
        y -= np.copysign(beyond, self.tip.xpos[1] - PAN[1])
        jac[:, 0] += jac[:, 4]
        jac[:, 1:3] -= jac[:, 3:4]
        pan, lift, elbow = np.linalg.solve(jac[:, :3], [x, y, 0])
        return np.array([pan, lift, elbow, -lift - elbow, pan])


def options(parts=()):
    """Options of multi_bin.run() for one episode. No part named means all of them."""
    for part in parts:
        if part not in PARTS:
            raise ValueError(f"Unknown part of the steady arm: {part}")
    parts = parts or PARTS
    return {
        "steer": SteadyArm(parts),
        "room": SETUP["room_m"] if "grip" in parts else None,
    }
