"""Show the control law of every joint and how far the arm stays behind its targets.

The robot stops, takes one photograph and plans the whole path once. After that every
joint only follows its target with a PD position servo. This script reads that law from
the compiled model, then runs episodes with the runner of v0.9.1 to see what the law
leaves over. docs/control.md explains the numbers.

All distances lie between the fingertip that the target angles ask for and the real one,
after a physics step. At the moment when a target jumps, the distance is larger. Lower
is the vertical part of it. A servo without an integral part needs an error to carry the
weight of the arm, so the tip hangs below its target. After an empty grasp the robot
goes back and tries once more. Then the numbers are those of the second try.

PASS: the servos are PD and nothing else, and every episode ended as it should.

Usage (from the repository root):
    uv run --locked python scripts/check_control.py
    uv run --locked python scripts/check_control.py --seeds 1000 1003
    uv run --locked python scripts/check_control.py --every-step
"""

import argparse
import sys
from dataclasses import dataclass, field
from functools import partial
from unittest.mock import patch

import bin_layout
import bin_motion
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_poc
from eval30 import asked

from robo_cleaner.config import load_config

NOISE = 1e-9  # N m. The law and MuJoCo differ by rounding only.
CENTRE_MM = 1000 * load_config()["stack_boxes"]["center_max_m"]  # of the judge
PATH = *pick_poc.ARM_JOINTS, pick_poc.GRIPPER_JOINT  # the angles of a target in order
LAW_HEAD = """torque = kp * (target - angle) - kv * speed, cut off at both limits

                             limits, N m   at rest from, deg
joint           kp      kv  lower  upper    lower   upper  integral  gravity comp."""
STAGE_HEAD = """
              end of the stage, mm  during it, mm   steps at   fastest target
stage       s   median   max lower   median   max  the limit   rad/s  rad/s2"""


@dataclass(frozen=True)
class Servos:
    """The servos of the compiled model, one entry per joint."""

    names: tuple  # of the joints, in the order of the path
    called: list  # the actuators whose names the planner does not know
    angles: np.ndarray  # where qpos keeps the angle of the joint
    speeds: np.ndarray  # where qvel and the torques keep it
    kp: np.ndarray  # N m for every rad between the target and the angle
    kv: np.ndarray  # N m for every rad/s of the joint
    low: np.ndarray  # N m, without end where no limit is switched on
    high: np.ndarray
    integral: np.ndarray  # True where the servo remembers past errors
    state: np.ndarray  # True where it remembers something else, such as past targets
    gravity: np.ndarray  # True where something else carries a part behind the joint
    crossed: np.ndarray  # True where it turns another joint than the planner means
    geared: np.ndarray  # True where the joint does not get just the force of the servo
    cut: np.ndarray  # True where the joint takes less than the servo gives
    deaf: np.ndarray  # True where MuJoCo changes targets that the planner may ask for
    other: np.ndarray  # True where the force is not kp * error - kv * speed

    @classmethod
    def of(cls, model):
        kp = model.actuator_gainprm[:, 0].copy()  # as it is now
        offset, spring, damper = model.actuator_biasprm[:, :3].T
        on_joint = model.actuator_trntype == mj.mjtTrn.mjTRN_JOINT
        joints = np.where(on_joint, model.actuator_trnid[:, 0], 0)
        turns = on_joint & (model.jnt_type[joints] == mj.mjtJoint.mjJNT_HINGE)
        limited, (low, high) = model.actuator_forcelimited, model.actuator_forcerange.T
        low, high = np.where(limited, low, -np.inf), np.where(limited, high, np.inf)
        least, most = model.jnt_actfrcrange[joints].T
        first, last = model.actuator_ctrlrange.T
        arm = bins.pick.arm_model()
        for count, who in ((arm.nu, "the planner knows"), (len(PATH), "a target has")):
            if model.nu != count:
                raise bins.MotionError(f"{model.nu} actuators, and {who} {count}")
        known = {arm.joint(joint).name for joint in range(arm.njnt)}
        if unknown := [name for name in PATH if name not in known]:
            text = f"the planner has no joint {', '.join(unknown)}"
            raise bins.MotionError(text)
        planned_first, planned_last = arm.actuator_ctrlrange.T
        clamps = not model.opt.disableflags & mj.mjtDisableBit.mjDSBL_CLAMPCTRL
        # Remembering needs a state or a delay. A PD servo has none of them.
        state = model.actuator_dyntype != mj.mjtDyn.mjDYN_NONE
        integral = (model.actuator_dyntype == mj.mjtDyn.mjDYN_PID) & (kp != 0)
        held = [part for part in range(model.nbody) if model.body_gravcomp[part]]
        return cls(
            PATH,
            [
                (name, own)
                for i, name in enumerate(PATH)
                if (own := model.actuator(i).name) != arm.actuator(i).name
            ],
            model.jnt_qposadr[joints],
            model.jnt_dofadr[joints],
            kp,
            -damper,
            low,
            high,
            integral=integral,
            state=(state & ~integral) | (model.actuator_delay != 0),
            gravity=np.array(
                [
                    any(root in above(model, part) for part in held)
                    for root in model.jnt_bodyid[joints]
                ]
            ),
            crossed=np.array(
                [
                    {own, planned} != {meant}
                    for own, planned, meant in zip(
                        turned(model), turned(arm), PATH, strict=True
                    )
                ]
            ),
            geared=~turns | (model.actuator_gear[:, 0] != 1),
            cut=(model.jnt_actfrclimited[joints] != 0)
            & ((least > low) | (most < high)),
            deaf=(model.actuator_ctrllimited != 0)
            & clamps
            & ((first > planned_first) | (last < planned_last)),
            other=(model.actuator_gaintype != mj.mjtGain.mjGAIN_FIXED)
            | (model.actuator_biastype != mj.mjtBias.mjBIAS_AFFINE)
            | (spring != -kp)
            | (offset != 0)
            | (model.actuator_damping != 0)  # beside the law
            | model.actuator_dampingpoly.any(axis=1)
            | ~(np.isfinite(kp) & (kp > 0))
            | ~(np.isfinite(damper) & (damper < 0)),
        )

    def torque(self, target, angle, speed):
        """The whole law. It knows nothing but this moment."""
        torque = self.kp * (target - angle) - self.kv * speed
        return np.clip(torque, self.low, self.high)

    def error(self, torque, data):
        """How far a torque is from the one that MuJoCo gave the joints, in N m."""
        error = np.abs(torque - data.qfrc_actuator[self.speeds])
        # max() would overlook a value that is no number.
        return error.max() if np.isfinite(error).all() else np.inf

    def probe(self, model):
        """The same without an episode, because the arm of some layouts never moves.

        Every joint gets a small error, and then one that asks for twice its limit.
        """
        data, errors = mj.MjData(model), []
        mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
        target = data.ctrl.copy()
        with np.errstate(divide="ignore"):
            far = 2 * np.maximum(self.high, -self.low) / self.kp
        far = np.where(np.isfinite(far), far, 0.01)  # rad
        for away, speed in ((0.001, 0), (-0.001, 0.1), (far, 0), (-far, 0)):
            angles = target - away
            data.qpos[self.angles], data.qvel[self.speeds] = angles, speed
            mj.mj_forward(model, data)
            errors.append(self.error(self.torque(target, angles, speed), data))
        return max(errors)

    def faults(self):
        """What makes a servo more than PD, or something else."""
        texts = {
            "has an integral part": self.integral,
            "has a state, such as a filter or a delay": self.state,
            "has gravity compensation": self.gravity,
            "turns another joint than the planner means": self.crossed,
            "does not turn its joint one to one": self.geared,
            "gives more torque than its joint takes": self.cut,
            "does not take every target of the planner": self.deaf,
            "is no PD position servo": self.other,
        }
        return [
            f"{name} {text}"
            for text, found in texts.items()
            for name, wrong in zip(self.names, found, strict=True)
            if wrong
        ]

    def table(self):
        """The law of every joint in one text."""
        with np.errstate(divide="ignore"):
            rest = np.rad2deg([self.low / self.kp, self.high / self.kp])
        rows = [
            f"{name:13} {self.kp[i]:.2f} {self.kv[i]:6.3f}"
            f" {self.low[i]:6.2f} {self.high[i]:6.2f}"
            f" {rest[0, i]:8.3f} {rest[1, i]:7.3f}"
            f" {'yes' if self.integral[i] else 'no':>9}"
            f" {'yes' if self.gravity[i] else 'no':>14}"
            for i, name in enumerate(self.names)
        ]
        notes = [
            f"The actuator of {name} has another name, {own}. Targets go by the order"
            for name, own in self.called
        ]
        return "\n".join([LAW_HEAD, *rows, *notes])


def turned(model):
    """The joint of every actuator. None where it turns something else."""
    on_joint = model.actuator_trntype == mj.mjtTrn.mjTRN_JOINT
    return [
        model.joint(joint).name if on_joint[i] else None
        for i, joint in enumerate(model.actuator_trnid[:, 0])
    ]


def above(model, part):
    """A body and all bodies that carry it."""
    chain = {part}
    while part := model.body_parentid[part]:
        chain.add(part)
    return chain


@dataclass
class Stage:
    """What one try showed in one stage."""

    seconds: float
    speed: float  # of the fastest target, rad/s
    acceleration: float  # rad/s2
    steps: int = 0
    limited: int = 0  # physics steps with a servo at its limit
    lag: float = 0.0  # metres
    end: np.ndarray | None = None  # from the target to the real tip, metres


@dataclass
class Result:
    seed: int
    bin: int | None = None
    fault: str = ""
    centre_mm: float | None = None
    servos: Servos | None = None  # None when the episode ended before its Scene
    period: float | None = None  # s from one torque to the next in that Scene
    law_error: float = 0.0  # N m
    tries: list = field(default_factory=list)  # the stages of every try

    def failed(self, error):
        """Keep what went wrong. An error without words is an error as well."""
        self.fault = str(error) or type(error).__name__


def fingertip():
    """A function from six joint angles to the tip. It uses the arm of the planner."""
    arm = bins.pick.arm_model()
    data, spots = mj.MjData(arm), [arm.joint(name).qposadr[0] for name in PATH]

    def place(angles):
        data.qpos[spots] = angles
        mj.mj_kinematics(arm, data)
        return data.site(pick_poc.TIP).xpos.copy()

    return place


def planned(moves, start):
    """Every stage with the fastest target of the curve in drive_stage()."""
    for name, seconds, goal in moves:
        turn = np.abs(goal - start).max()
        # u * u * (3 - 2 * u) rises by 1.5 in the middle and bends by 6 at both ends.
        yield name, Stage(seconds, 1.5 * turn / seconds, 6 * turn / seconds**2)
        start = goal


def episode(seed, place):
    """One episode with the runner of v0.9.1, watched at every step of the physics."""
    layout, result = bin_layout.draw(seed), Result(seed)
    goals = asked(layout)  # by the true positions. None of them means stop
    servos, step, judging, watched = None, mj.mj_step, False, 0

    def watched_step(model, data, *more, **options):
        """No step of the runner may escape the watching below."""
        nonlocal watched
        if not judging:
            raise bins.MotionError("The arm moved while the judge did not watch")
        # A hand that carries the arm shows in no torque of a servo.
        root = model.body_rootid[model.jnt_bodyid[model.dof_jntid[servos.speeds[0]]]]
        links = (model.body_rootid == root) & (model.body_weldid != 0)
        if data.xfrc_applied[links].any() or data.qfrc_applied[servos.speeds].any():
            raise bins.MotionError("A force from outside moves the arm")
        step(model, data, *more, **options)
        watched += 1

    def arrange(model):
        nonlocal servos
        bin_layout.arrange(model, layout)
        servos = result.servos = Servos.of(model)
        result.period = model.opt.timestep
        result.law_error = servos.probe(model)

    def trial(judge, model, data, moves, ids, target, *task, replan, **options):
        """The judge of v0.9.1. It gets everything as before."""
        nonlocal judging
        before = driven = None
        seen = []  # the names under which the judge looked at the steps of this try
        drive_stage, clock = bin_motion.drive_stage, data.time

        def state():
            return data.qpos[servos.angles], data.qvel[servos.speeds]

        def compared(torques):
            """The clock knows every step of the physics, whoever makes it."""
            nonlocal clock, watched
            steps = round((data.time - clock) / model.opt.timestep)
            seen, clock, watched = watched, data.time, 0
            if steps != torques:
                text = f"physics steps: {steps}, compared torques: {torques}"
                raise bins.MotionError(text)
            if steps != seen:  # with mj_step1() and mj_step2(), for example
                raise bins.MotionError("A step went past the look for outside forces")

        def begin(moves):
            seen.clear()
            result.tries.append(dict(planned(moves, data.ctrl.copy())))

        def look_again(attempt):
            number, moves = replan(attempt)
            if len(moves):
                begin(moves)
            return number, moves

        def drive(*stage, **options):
            """Compare the torque that moved the arm, before the judge asks for more."""
            nonlocal before, driven
            before = state()
            for step in drive_stage(*stage, **options):
                compared(1)
                driven = servos.torque(data.ctrl.copy(), *before)
                result.law_error = max(result.law_error, servos.error(driven, data))
                yield step
                before = state()

        def watch(name, model, data):
            """After every step, while the target of this step is still set."""
            stage = result.tries[-1].get(name)
            if stage is None:  # on the way back from an empty grasp
                return
            seen.append(name)
            stage.steps += 1
            full = (driven == servos.low) | (driven == servos.high)
            stage.limited += bool(full.any())
            stage.end = data.site(pick_poc.TIP).xpos - place(data.ctrl.copy())
            if not np.isfinite(stage.end).all():  # max() would overlook it
                raise bins.MotionError("The place of the fingertip is no number")
            stage.lag = max(stage.lag, np.linalg.norm(stage.end))

        result.bin = target
        begin(moves)
        judging = True
        with patch.object(bin_motion, "drive_stage", drive):
            judged = judge(
                model,
                data,
                moves,
                ids,
                target,
                *task,
                **options | {"observe": watch, "replan": look_again},
            )
        judging = False
        compared(0)
        for name, stage in result.tries[-1].items():
            steps = round(stage.seconds / model.opt.timestep)
            if stage.steps != steps:
                raise bins.MotionError(f"{stage.steps} of {steps} steps seen at {name}")
        # Two stages may be equally long. The errors of one would count for the other.
        due = [name for name, s in result.tries[-1].items() for _ in range(s.steps)]
        for name, right in zip(seen, due, strict=True):
            if name != right:
                raise bins.MotionError(f"a step of {right} was seen as {name}")
        return judged

    try:
        with (
            patch.object(mj, "mj_step", watched_step),
            patch.object(bins, "trial", partial(trial, bins.trial)),
        ):
            *_, judged = bins.run(tower=True, occupied=layout.occupied, arrange=arrange)
    except bins.StartError as stop:
        if goals or str(stop) != "No empty bin":
            result.failed(stop)
    except bins.MotionError as fault:
        result.failed(fault)
    else:
        result.centre_mm = judged["max_error_mm"]
        if judged["target"] != result.bin:
            result.fault = f"bin {result.bin} was chosen, not {judged['target']}"
        elif result.bin not in goals:
            result.fault = "not the nearest empty bin"
        elif not 0 <= result.centre_mm <= CENTRE_MM:
            result.fault = f"{result.centre_mm:g} mm from the middle of the bin"
    return result


def report(placed):
    """One line per stage over all tries that placed the box."""
    print(STAGE_HEAD)
    tries = [result.tries[-1] for result in placed]
    for name in tries[0]:
        stages = [stages[name] for stages in tries]
        ends = 1000 * np.array([stage.end for stage in stages])
        away, lag = np.linalg.norm(ends, axis=1), [1000 * s.lag for s in stages]
        limited = np.median([stage.limited for stage in stages])
        print(
            f"{name:9} {stages[0].seconds:3.1f}"
            f" {np.median(away):8.2f} {away.max():5.2f} {-np.median(ends[:, 2]):5.2f}"
            f" {np.median(lag):8.2f} {max(lag):5.2f}"
            f" {limited:6g}/{stages[0].steps:<3}"
            f" {max(s.speed for s in stages):7.2f}"
            f" {max(s.acceleration for s in stages):7.1f}"
        )
    lower = [-1000 * s.end[2] for stages in tries for s in stages.values()]
    limited = [sum(s.limited for s in stages.values()) for stages in tries]
    steps = sum(stage.steps for stage in tries[0].values())
    centre = [result.centre_mm for result in placed]
    print(
        f"\nBelow the target at the end of {sum(d > 0 for d in lower)} of {len(lower)}"
        f" stages, {np.median(lower):.2f} mm (median), {max(lower):.2f} mm at most"
    )
    print(
        f"A servo at its limit in {np.median(limited):g} of the {steps} steps of a"
        f" try (median), {min(limited)} to {max(limited)}"
    )
    print(
        f"Boxes {np.median(centre):.2f} mm from the middle of the bin (median),"
        f" {max(centre):.2f} mm at most"
    )


def check(seeds):
    """The law, one episode for every seed and the sums. The value is the exit code."""
    model = bins.build("apriltag", bins.BIN_IDS, True, False)
    # The path is cut into targets with one of them, and the steps with the other.
    periods = sorted({pick_poc.PERIOD, bin_motion.PERIOD})
    period = " and ".join(f"{seconds:g} s" for seconds in periods)
    torques = model.opt.timestep
    print(f"A new target every {period}, a new torque every {torques:g} s")
    try:
        servos = Servos.of(model)
    except bins.MotionError as fault:
        print("FAIL", fault)
        return 1
    shown = servos.table()
    print(shown, end="\n\n")
    faults, results, place = set(servos.faults()), [], fingertip()
    if len(periods) > 1:
        faults.add(f"the runner has two periods, {period}")
    for seed in seeds:
        try:
            result = episode(seed, place)
        except mj.FatalError as fault:  # no graphics
            print(f"ERROR: {fault}", file=sys.stderr)
            return 2
        results.append(result)
        if result.servos is not None:
            faults |= set(result.servos.faults())
            if result.period != torques:
                faults.add(f"seed {seed} has a new torque every {result.period:g} s")
            if (own := result.servos.table()) != shown:
                print(f"\nseed {seed} has other servos: {own}", end="\n\n")
                shown = own
        text = "placed" if result.bin else "every bin is full, so the arm stays"
        if len(result.tries) > 1:
            text += " in the second try, after an empty grasp"
        if result.fault:
            text = f"FAILED: {result.fault}"
        print(f"seed {seed}  bin {result.bin or '-'}  {text}", flush=True)

    placed = [result for result in results if result.bin and not result.fault]
    # The sums below give one number of steps for every stage.
    lengths = {
        tuple((name, s.seconds, s.steps) for name, s in result.tries[-1].items())
        for result in placed
    }
    if len(lengths) > 1:
        faults.add("the stages do not take as many steps in every episode")
    elif placed:
        report(placed)
    away = max(result.law_error for result in results)
    print(f"The law gives the torque of every joint, to {away:.0e} N m")
    if away > NOISE:
        faults.add("the law does not give the torque of MuJoCo")
    failed = [f"seed {r.seed}: {r.fault}" for r in results if r.fault]
    if faults or failed:
        print("FAIL", "; ".join([*sorted(faults), *failed]))
        return 1
    stopped = len(results) - len(placed)
    print(
        "PASS PD servos without integral part or gravity compensation."
        f" Boxes placed: {len(placed)}. Stopped because every bin was full: {stopped}"
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds",
        type=int,
        nargs=2,
        default=(1000, 1019),
        metavar=("FIRST", "LAST"),
        help="layouts of scripts/bin_layout.py. No evaluation uses those from 1000 on",
    )
    parser.add_argument(
        "--every-step",
        action="store_true",
        help="move the target before every physics step, not in the larger steps of"
        " v0.9.1. This shows what those steps cause",
    )
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")

    seeds = range(first, last + 1)
    if not args.every_step:
        return check(seeds)
    period = bins.build("apriltag", bins.BIN_IDS, True, False).opt.timestep
    # Both modules keep the period. The next user of them gets the one of v0.9.1 again.
    with (
        patch.object(pick_poc, "PERIOD", period),
        patch.object(bin_motion, "PERIOD", period),
    ):
        return check(seeds)


if __name__ == "__main__":
    raise SystemExit(main())
