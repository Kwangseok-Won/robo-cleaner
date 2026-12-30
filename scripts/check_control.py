"""Show the control law of every joint and how far the arm stays behind its targets.

The robot stops, takes one photograph and plans the whole path once. After that every
joint only follows its target with a PD position servo. This script reads that law from
the compiled model, then runs episodes of the v1.0 task to see what the law leaves over.
docs/control.md explains the numbers.

All distances lie between the fingertip that the target angles ask for and the real one,
after a physics step. At the moment when a target jumps, the distance is larger. Lower
is the vertical part of it. A servo without an integral part needs an error to carry the
weight of the arm, so the tip hangs below its target.

PASS: the servos are PD and nothing else, and every episode ended as it should.

Usage (from the repository root):
    uv run --locked python scripts/check_control.py
    uv run --locked python scripts/check_control.py --seeds 1000 1003
    uv run --locked python scripts/check_control.py --every-step
"""

import argparse
import sys
from dataclasses import dataclass, field
from unittest.mock import patch

import bin_layout
import bin_motion
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_poc
from eval30 import asked

TAG = "apriltag"
NOISE = 1e-9  # N m. The law and MuJoCo differ by rounding only.
LAW_HEAD = """torque = kp * (target - angle) - kv * speed, never more than the limit

joint           kp      kv   limit at rest from  integral  gravity comp."""
STAGE_HEAD = """
              end of the stage, mm  during it, mm   steps at   fastest target
stage       s   median   max lower   median   max  the limit   rad/s  rad/s2"""


@dataclass(frozen=True)
class Servos:
    """The servos of the compiled model, one entry per joint."""

    names: list
    kp: np.ndarray  # N m for every rad between the target and the angle
    kv: np.ndarray  # N m for every rad/s of the joint
    low: np.ndarray  # N m
    high: np.ndarray
    integral: np.ndarray  # True where the servo remembers past errors
    state: np.ndarray  # True where it remembers something else, such as past targets
    gravity: np.ndarray  # True where something else carries the weight of the arm
    other: np.ndarray  # True where the torque is not kp * error - kv * speed

    @classmethod
    def of(cls, model):
        kp = model.actuator_gainprm[:, 0]
        offset, spring, damper = model.actuator_biasprm[:, :3].T
        joints = model.actuator_trnid[:, 0]
        # Remembering needs a state. A PD servo has none, and a filter has one as well.
        state = model.actuator_dyntype != mj.mjtDyn.mjDYN_NONE
        integral = (model.actuator_dyntype == mj.mjtDyn.mjDYN_PID) & (kp != 0)
        return cls(
            [model.joint(i).name for i in joints],
            kp,
            -damper,
            *model.actuator_forcerange.T,
            integral=integral,
            state=state & ~integral,
            gravity=model.jnt_actgravcomp[joints]
            | (model.body_gravcomp[model.jnt_bodyid[joints]] != 0),
            other=(model.actuator_gaintype != mj.mjtGain.mjGAIN_FIXED)
            | (model.actuator_biastype != mj.mjtBias.mjBIAS_AFFINE)
            | (spring != -kp)
            | (offset != 0)
            | ~(np.isfinite(kp) & (kp > 0))
            | ~(np.isfinite(damper) & (damper < 0)),
        )

    def torque(self, target, angle, speed):
        """The whole law. It knows nothing but this moment."""
        torque = self.kp * (target - angle) - self.kv * speed
        return np.clip(torque, self.low, self.high)

    def faults(self):
        """What makes a servo more than PD, or something else."""
        texts = {
            "has an integral part": self.integral,
            "has a state, such as a filter": self.state,
            "has gravity compensation": self.gravity,
            "is no PD position servo": self.other,
        }
        return [
            f"{name} {text}"
            for text, found in texts.items()
            for name, wrong in zip(self.names, found, strict=True)
            if wrong
        ]

    def report(self):
        print(LAW_HEAD)
        for i, name in enumerate(self.names):
            print(
                f"{name:13} {self.kp[i]:.2f} {self.kv[i]:6.3f} {self.high[i]:6.2f}"
                f" {np.rad2deg(self.high[i] / self.kp[i]):8.3f} deg"
                f" {'yes' if self.integral[i] else 'no':>8}"
                f" {'yes' if self.gravity[i] else 'no':>14}"
            )


@dataclass
class Stage:
    """What one episode showed in one stage."""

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
    law_error: float = 0.0  # N m
    stages: dict = field(default_factory=dict)


def fingertip():
    """A function from six joint angles to the tip. It uses the arm of the planner."""
    arm = bins.pick.arm_model()
    data = mj.MjData(arm)

    def place(angles):
        data.qpos[:] = angles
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
    """One episode with the planner and the judge of v1.0, watched at every step."""
    layout, result = bin_layout.draw(seed), Result(seed)
    model = bins.build(TAG, bins.BIN_IDS, True, False, layout.occupied)
    bin_layout.arrange(model, layout)
    data, servos = bins.start(model), Servos.of(model)
    goals = asked(layout)  # by the true positions. None of them means stop
    with mj.Renderer(model, bins.pick.HEIGHT, bins.pick.WIDTH) as camera:
        image = bins.bin_capture.read(camera, data, str(seed), 1)
    try:
        seen = bins.sense(image, TAG, bins.BIN_IDS, True)
        area = bins.Workspace.from_model(model)
        result.bin, moves = bins.plan(seen, None, True, area)
    except ValueError as stop:
        if goals or str(stop) != "No empty bin":
            result.fault = str(stop)
        return servos, result
    if result.bin not in goals:
        result.fault = "not the nearest empty bin"
        return servos, result

    def state():
        return data.qpos[: model.nu].copy(), data.qvel[: model.nu].copy()

    result.stages = dict(planned(moves, data.ctrl.copy()))
    before, driven = state(), np.zeros(model.nu)

    def drive(*stage, **options):
        """Keep what moved the arm, before trial() computes the next torque."""
        for step in pick_poc.drive_stage(*stage, **options):
            driven[:] = data.actuator_force
            yield step

    def watch(name, model, data):
        """After every physics step, while the target of this step is still set."""
        nonlocal before
        stage, torque = result.stages[name], servos.torque(data.ctrl, *before)
        # max() would overlook a value that is no number.
        error = np.abs(torque - driven)
        error = error.max() if np.isfinite(error).all() else np.inf
        result.law_error = max(result.law_error, error)
        stage.steps += 1
        stage.limited += bool(np.any((torque == servos.low) | (torque == servos.high)))
        stage.end = data.site(pick_poc.TIP).xpos - place(data.ctrl)
        stage.lag = max(stage.lag, np.linalg.norm(stage.end))
        before = state()

    try:
        with patch.object(bin_motion, "drive_stage", drive):
            judged = bins.trial(
                model, data, moves, bins.BIN_IDS, result.bin, True, observe=watch
            )
        result.centre_mm = judged["max_error_mm"]
    except bins.MotionError as fault:
        result.fault = str(fault)
    return servos, result


def report(placed):
    """One line per stage over all episodes that placed the box."""
    print(STAGE_HEAD)
    for name in placed[0].stages:
        stages = [result.stages[name] for result in placed]
        ends = 1000 * np.array([stage.end for stage in stages])
        away, lag = np.linalg.norm(ends, axis=1), [1000 * s.lag for s in stages]
        limited = np.median([stage.limited for stage in stages])
        print(
            f"{name:9} {stages[0].seconds:3.1f}"
            f" {np.median(away):8.2f} {away.max():5.2f} {-np.median(ends[:, 2]):5.2f}"
            f" {np.median(lag):8.2f} {max(lag):5.2f}"
            f" {limited:6.0f}/{stages[0].steps:<3}"
            f" {max(s.speed for s in stages):7.2f}"
            f" {max(s.acceleration for s in stages):7.1f}"
        )
    lower = [-1000 * s.end[2] for result in placed for s in result.stages.values()]
    limited = [sum(s.limited for s in r.stages.values()) for r in placed]
    steps = sum(stage.steps for stage in placed[0].stages.values())
    centre = [result.centre_mm for result in placed]
    print(
        f"\nBelow the target at the end of {sum(d > 0 for d in lower)} of {len(lower)}"
        f" stages, {np.median(lower):.2f} mm (median), {max(lower):.2f} mm at most"
    )
    print(
        f"A servo at its limit in {np.median(limited):.0f} of the {steps} steps of an"
        f" episode (median), {min(limited)} to {max(limited)}"
    )
    print(
        f"Boxes {np.median(centre):.2f} mm from the middle of the bin (median),"
        f" {max(centre):.2f} mm at most"
    )


def check(seeds):
    """The law, one episode for every seed and the sums. The value is the exit code."""
    model = bins.build(TAG, bins.BIN_IDS, True, False)
    print(
        f"A new target every {pick_poc.PERIOD:g} s,"
        f" a new torque every {model.opt.timestep:g} s"
    )
    servos = Servos.of(model)
    servos.report()

    print()
    faults, results, place = set(servos.faults()), [], fingertip()
    for seed in seeds:
        try:
            servos, result = episode(seed, place)
        except mj.FatalError as fault:  # no graphics
            print(f"ERROR: {fault}", file=sys.stderr)
            return 2
        faults |= set(servos.faults())
        results.append(result)
        text = "placed" if result.bin else "every bin is full, so the arm stays"
        if result.fault:
            text = f"FAILED: {result.fault}"
        print(f"seed {seed}  bin {result.bin or '-'}  {text}", flush=True)

    placed = [result for result in results if result.bin and not result.fault]
    if placed:
        report(placed)
    if moved := [result.law_error for result in results if result.stages]:
        print(f"The law gives the torque of every step, to {max(moved):.0e} N m")
        if max(moved) > NOISE:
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
        " v1.0. This shows what those steps cause",
    )
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")

    period = pick_poc.PERIOD
    if args.every_step:
        period = bins.build(TAG, bins.BIN_IDS, True, False).opt.timestep
    # Both modules keep the period. The next user of them gets the one of v1.0 again.
    with (
        patch.object(pick_poc, "PERIOD", period),
        patch.object(bin_motion, "PERIOD", period),
    ):
        return check(range(first, last + 1))


if __name__ == "__main__":
    raise SystemExit(main())
