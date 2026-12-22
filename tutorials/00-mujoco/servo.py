"""Tell the servo the goal once, then watch the angle."""

import math

import mujoco

file = "tutorials/00-mujoco/servo.xml"
goal = math.radians(90)  # rad

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
data.actuator("target").ctrl[0] = goal

for count in (25, 25, 25, 25, 25, 25, 1850):  # steps of 0.002 s
    mujoco.mj_step(model, data, nstep=count)
    angle = data.joint("pivot").qpos[0]
    print(f"{data.time:.2f} s  {math.degrees(angle):5.1f} deg")

mujoco.mj_forward(model, data)
torque = data.actuator("target").force[0]
print(f"torque {torque:.3f} N m")
