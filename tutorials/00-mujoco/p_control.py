"""Look at the bar at every step and push it towards the goal."""

import math

import mujoco

file = "tutorials/00-mujoco/strong_motor.xml"
goal = math.radians(90)  # rad
kp = 2.0  # N m for each rad of gap
gravity = -9.81  # m/s², minus means downwards

model = mujoco.MjModel.from_xml_path(file)
model.opt.gravity[2] = gravity
data = mujoco.MjData(model)

for count in (25, 25, 25, 25, 25, 25, 1850):  # steps of 0.002 s
    for _ in range(count):
        gap = goal - data.joint("pivot").qpos[0]
        push = kp * gap
        data.actuator("drive").ctrl[0] = push
        mujoco.mj_step(model, data)
    angle = data.joint("pivot").qpos[0]
    print(f"{data.time:.2f} s  {math.degrees(angle):5.1f} deg")

print(f"gap {gap:.3f} rad  push {push:.3f} N m")
