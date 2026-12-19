"""Check one pendulum's geometry, state updates, forces, and feedback control."""

import argparse
from math import asin, cos, sin
from pathlib import Path

import mujoco as mj
import numpy as np

PENDULUM = Path(__file__).resolve().parents[1] / "01-mujoco" / "pendulum.xml"

# Independent predictions from the dimensions and mass in the MJCF.
INERTIA = 0.3 * (0.02**2 + 0.2**2) / 12 + 0.3 * 0.1**2
GRAVITY_SCALE = 0.3 * 9.81 * 0.1
LIMIT = 0.2


def tip(q: float) -> list[float]:
    return [-0.2 * sin(q), 0.0, 0.35 - 0.2 * cos(q)]


def pose() -> None:
    m = mj.MjModel.from_xml_path(str(PENDULUM))
    d = mj.MjData(m)
    print("[pose] q (rad), tip (m), velocity (m/s) at +1 rad/s")
    for q in (0.0, 0.5, -0.5):
        d.qpos[0] = q
        d.qvel[0] = 1.0
        mj.mj_forward(m, d)
        predicted = np.array(tip(q))
        measured = d.site("tip").xpos
        velocity = np.zeros(6)
        mj.mj_objectVelocity(m, d, mj.mjtObj.mjOBJ_SITE, m.site("tip").id, velocity, 0)
        print(f"q={q:+.1f} predicted={predicted.round(6)} measured={measured.round(6)}")
        print(f"       velocity={velocity[3:].round(6)}")
        np.testing.assert_allclose(measured, predicted, atol=1e-10)
        np.testing.assert_allclose(
            velocity[3:], [-0.2 * cos(q), 0, 0.2 * sin(q)], atol=1e-10
        )
        np.testing.assert_allclose([d.time, d.sensor("angle").data[0]], [0, q])


def show_state(label: str, d: mj.MjData) -> None:
    print(
        f"{label:8} {d.time:.3f} {d.qpos[0]:+.6f} {d.qvel[0]:+.6f}"
        f" {d.sensor('angle').data[0]:+.6f} {d.site('tip').xpos[0]:+.6f}"
    )


def step() -> None:
    m = mj.MjModel.from_xml_path(str(PENDULUM))
    d = mj.MjData(m)
    mj.mj_resetDataKeyframe(m, d, m.key("start").id)
    print("[step]   t     q         qvel      sensor    tip_x")
    mj.mj_forward(m, d)
    show_state("forward", d)
    np.testing.assert_allclose([d.time, d.qpos[0], d.qvel[0]], [0, 0.5, 0])
    mj.mj_step(m, d)
    show_state("step", d)
    state = [d.time, d.qpos[0], d.qvel[0]]
    mj.mj_forward(m, d)
    show_state("forward", d)
    np.testing.assert_allclose([d.time, d.qpos[0], d.qvel[0]], state)
    np.testing.assert_allclose(d.sensor("angle").data[0], d.qpos[0])
    np.testing.assert_allclose(d.site("tip").xpos, tip(d.qpos[0]), atol=1e-10)
    np.testing.assert_allclose(d.qfrc_passive[0], -0.02 * d.qvel[0])
    # MuJoCo's Euler integrator treats the joint damping implicitly.
    dt = 0.002
    omega = -dt * GRAVITY_SCALE * sin(0.5) / (INERTIA + dt * 0.02)
    np.testing.assert_allclose(state, [dt, 0.5 + dt * omega, omega])


def torque() -> None:
    m = mj.MjModel.from_xml_path(str(PENDULUM))
    d = mj.MjData(m)
    hold = GRAVITY_SCALE * sin(0.5)
    print("[torque] g   request   applied   qacc(0)    q(0.2)")
    for g, request in (
        (9.81, 0.0),
        (9.81, hold),
        (9.81, 0.2),
        (9.81, 0.5),
        (9.81, -0.5),
        (0.0, 0.0),
    ):
        m.opt.gravity[2] = -g
        mj.mj_resetDataKeyframe(m, d, m.key("start").id)
        d.ctrl[0] = request
        mj.mj_forward(m, d)
        applied = d.qfrc_actuator[0]
        acceleration = d.qacc[0]
        bias = 0.3 * g * 0.1 * sin(0.5)
        np.testing.assert_allclose(d.qfrc_bias[0], bias, atol=1e-10)
        np.testing.assert_allclose(applied, np.clip(request, -LIMIT, LIMIT))
        np.testing.assert_allclose(acceleration, (applied - bias) / INERTIA, atol=1e-10)

        mj.mj_step(m, d, nstep=100)
        print(
            f"        {g:4.2f} {request:+.6f} {applied:+.6f}"
            f" {acceleration:+10.5f} {d.qpos[0]:+.6f}"
        )
        np.testing.assert_allclose(d.time, 0.2)
        if abs(applied - bias) < 1e-10:
            np.testing.assert_allclose([d.qpos[0], d.qvel[0]], [0.5, 0], atol=1e-10)


def control(goal: float) -> None:
    m = mj.MjModel.from_xml_path(str(PENDULUM))
    hold_limit = asin(LIMIT / GRAVITY_SCALE)
    print(f"[control] goal={goal:+.3f} hold_limit={hold_limit:.6f} rad")
    print("mode  max_abs_q q(3.0)    abs_error clipped_steps")
    for name, kd, compensate in (
        ("P", 0, False),
        ("PD", 0.08, False),
        ("PD+G", 0.08, True),
    ):
        d = mj.MjData(m)  # Start at rest at q=0.
        peak = 0.0
        clipped = 0
        for _ in range(1500):
            q = d.qpos[0]
            request = 0.8 * (goal - q) - kd * d.qvel[0]
            if compensate:
                request += GRAVITY_SCALE * sin(q)
            if abs(request) > LIMIT:
                clipped += 1
            d.ctrl[0] = request
            mj.mj_step(m, d)
            peak = max(peak, abs(d.qpos[0]))

        q = d.qpos[0]
        print(f"{name:5} {peak:.6f}  {q:+.6f} {abs(goal - q):.6f}  {clipped}")
        np.testing.assert_allclose(d.time, 3.0)
        if compensate:
            expected = np.clip(goal, -hold_limit, hold_limit)
            np.testing.assert_allclose(q, expected, atol=1e-4)
        else:
            # At rest the proportional torque must balance gravity.
            motor = np.clip(0.8 * (goal - q), -LIMIT, LIMIT)
            np.testing.assert_allclose(motor, GRAVITY_SCALE * sin(q), atol=0.001)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--part", choices=["pose", "step", "torque", "control", "all"], default="all"
    )
    parser.add_argument(
        "--goal", type=float, default=0.5, help="Control target in radians"
    )
    args = parser.parse_args()
    if not -1 <= args.goal <= 1:
        parser.error("--goal must be between -1 and 1 rad")
    if args.part in ("all", "pose"):
        pose()
    if args.part in ("all", "step"):
        step()
    if args.part in ("all", "torque"):
        torque()
    if args.part in ("all", "control"):
        control(args.goal)


if __name__ == "__main__":
    main()
