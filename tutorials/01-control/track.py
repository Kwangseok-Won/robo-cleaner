"""Compare tip errors of a position servo, motor PD and motor PID on a planar 2R arm."""

import argparse
import json
import math
from pathlib import Path

import mujoco as mj
import numpy as np

HERE = Path(__file__).resolve().parent
L1, L2 = 0.24, 0.16  # m
KP, KD = 14.0, 0.85  # same gains as servo.xml
DEFAULT_KI = 24.0
LOAD = np.array([0.18, -0.10])  # constant external torque on both joints (N·m)


def target(t: float) -> np.ndarray:
    """Move along a straight line for the first second, then hold the end point."""
    u = min(t, 1.0)
    s = u * u * (3 - 2 * u)
    return np.array([0.30 - 0.18 * s, 0.10 + 0.20 * s])


def inverse(x: float, y: float) -> tuple[float, float]:
    """Pick the solution with elbow angle >= 0. Joint limits are checked separately."""
    c = (x * x + y * y - L1 * L1 - L2 * L2) / (2 * L1 * L2)
    if abs(c) > 1 + 1e-12:
        raise ValueError("The point is out of reach for these link lengths.")
    elbow = math.acos(max(-1, min(1, c)))
    shoulder = math.atan2(y, x) - math.atan2(
        L2 * math.sin(elbow), L1 + L2 * math.cos(elbow)
    )
    return shoulder, elbow


def simulate(model, goals, *, ki=None):
    """ki=None uses the built-in servo, ki=0 the motor PD, ki>0 the motor PID."""
    data = mj.MjData(model)
    data.qpos[:] = goals[0]
    data.qfrc_applied[:] = LOAD
    integral = np.zeros(2)
    angles = np.empty_like(goals)
    tips = np.empty_like(goals)
    for i, goal in enumerate(goals):
        # Pair the goal and the actual pose at the current time before stepping.
        mj.mj_forward(model, data)
        angles[i] = data.qpos
        tips[i] = data.site("tip").xpos[:2]
        if i == len(goals) - 1:
            break
        if ki is None:
            data.ctrl[:] = goal
        else:
            error = goal - data.qpos
            torque = KP * error + ki * integral - KD * data.qvel
            low, high = model.actuator_ctrlrange.T
            data.ctrl[:] = np.clip(torque, low, high)
            # Anti-windup: stop integrating in the direction of a saturated torque.
            allow = (torque - data.ctrl) * error <= 0
            integral[allow] += error[allow] * model.opt.timestep
        mj.mj_step(model, data)
    np.testing.assert_allclose(data.time, (len(goals) - 1) * model.opt.timestep)
    return angles, tips


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ki",
        type=float,
        default=DEFAULT_KI,
        help="integral gain of the motor controller",
    )
    parser.add_argument("--html", type=Path, help="new HTML path for offline replay")
    args = parser.parse_args()
    if not math.isfinite(args.ki) or args.ki < 0:
        parser.error("--ki must be a finite number greater than or equal to 0.")
    if args.html and args.html.exists():
        parser.error("The replay file already exists. Choose a new path.")
    servo = mj.MjModel.from_xml_path(str(HERE / "servo.xml"))
    motor = mj.MjModel.from_xml_path(str(HERE / "motor.xml"))
    np.testing.assert_allclose([servo.opt.timestep, motor.opt.timestep], 0.002)
    times = np.arange(2001) * servo.opt.timestep
    targets = np.array([target(t) for t in times])
    goals = np.array([inverse(x, y) for x, y in targets])
    low, high = servo.jnt_range.T
    if np.any((goals < low) | (goals > high)):
        raise ValueError("A goal angle is outside the joint range.")
    # Feed the inverse kinematics angles to the MJCF model to recover the target path.
    probe = mj.MjData(servo)
    for q, xy in zip(goals, targets, strict=True):
        probe.qpos[:] = q
        mj.mj_forward(servo, probe)
        if np.linalg.norm(probe.site("tip").xpos[:2] - xy) > 1e-9:
            raise ValueError(
                "Tip and target differ. Check the link lengths and joint axes."
            )

    servo_q, servo_xy = simulate(servo, goals)
    pd_q, pd_xy = simulate(motor, goals, ki=0.0)
    pid_q, pid_xy = simulate(motor, goals, ki=args.ki)
    np.testing.assert_allclose(servo_q, pd_q, rtol=0, atol=1e-10)
    np.testing.assert_allclose(servo_q[-1] - goals[-1], LOAD / KP, atol=1e-8)
    if args.ki == DEFAULT_KI:
        np.testing.assert_array_less(np.linalg.norm(pid_xy[-1] - targets[-1]), 0.0001)
    print(f"Ki={args.ki:g}")
    for name, xy in [("servo", servo_xy), ("motor PD", pd_xy), ("motor PID", pid_xy)]:
        mm = 1000 * np.linalg.norm(xy - targets, axis=1)
        if not np.isfinite(mm).all():
            raise ValueError(f"The {name} result contains non-finite coordinates.")
        print(
            f"{name:9}  peak={mm.max():.3f} mm  "
            f"t=1s {mm[500]:.3f} mm  final={mm[-1]:.3f} mm"
        )

    if args.html:
        # Export one frame every 5 steps (0.01 s).
        rows = np.column_stack([times, targets, servo_q, pid_q])[::5]
        trace = json.dumps(rows.round(10).tolist(), allow_nan=False)
        template = (HERE / "replay.html").read_text(encoding="utf-8")
        template = template.replace("__KI__", f"{args.ki:g}")
        try:
            args.html.parent.mkdir(parents=True, exist_ok=True)
            with args.html.open("x", encoding="utf-8", newline="\n") as output:
                output.write(template.replace("__TRACE_JSON__", trace))
        except OSError as error:
            parser.error(f"Cannot save the replay: {error}")
        print(args.html)


if __name__ == "__main__":
    main()
