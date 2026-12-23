"""Try gains in MuJoCo before the bar of Gazebo gets them."""

import time

import mujoco

GOAL = 0.5  # rad
HOLD = 1  # steps of 0.002 s from one answer to the next
GAINS = [(0.8, 0.0), (3.0, 0.0), (3.0, 0.02), (3.0, 0.08), (3.0, 0.5)]  # kp, kd

model = mujoco.MjModel.from_xml_path("tutorials/00-mujoco/bar_motor.xml")
data = mujoco.MjData(model)
pivot = data.joint("pivot")
drive = data.actuator("drive")

start = time.time()
print("  kp    kd   rests at      still swings")
for kp, kd in GAINS:
    mujoco.mj_resetData(model, data)  # the bar hangs still
    last = []  # rad, all angles of the last second
    while data.time < 10.0:
        # The rule of controller.py. Its gravity is 0 here.
        push = kp * (GOAL - pivot.qpos[0])
        brake = kd * pivot.qvel[0]
        drive.ctrl[0] = push - brake
        mujoco.mj_step(model, data, nstep=HOLD)
        if data.time > 9.0:
            last.append(pivot.qpos[0])

    swing = max(last) - min(last)
    rests_at = "not in 10 s"
    if swing < 0.001:
        rests_at = f"{pivot.qpos[0]:.4f} rad"
    print(f"{kp:4.1f}  {kd:4.2f}   {rests_at:11}   {swing:.3f} rad")
print(f"{len(GAINS) * 10} s of trying took {time.time() - start:.1f} s")
