"""Turn the bar to four angles. How hard does its weight twist the joint?"""

import math

import mujoco

file = "tutorials/00-mujoco/bar.xml"

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
weight = 0.3 * 9.81  # N

print("angle    sideways  weight x sideways  qfrc_bias")

for angle in (0, 30, 60, 90):  # degrees
    data.joint("pivot").qpos[0] = math.radians(angle)
    mujoco.mj_forward(model, data)

    sideways = 0 - data.site("middle").xpos[0]  # m, the joint is at x = 0
    torque = weight * sideways
    bias = data.joint("pivot").qfrc_bias[0]
    print(f"{angle:2} deg   {sideways:.4f} m  {torque:.4f} N m         {bias:.4f} N m")
