"""Turn the bar, then find its end twice: by calculation and with MuJoCo."""

import math

import mujoco

file = "tutorials/00-mujoco/bar.xml"
angle = 0.5  # rad
length = 0.2  # m, from the joint to the end of the bar

# The joint is at x = 0 m and z = 0.35 m.
sideways = length * math.sin(angle)
down = length * math.cos(angle)
x = 0 - sideways
z = 0.35 - down

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
data.joint("pivot").qpos[0] = angle
mujoco.mj_forward(model, data)
tip = data.site("tip").xpos

print(f"angle       {angle:.4f} rad = {math.degrees(angle):.1f} deg")
print(f"calculated  x={x:.4f} m  z={z:.4f} m")
print(f"MuJoCo      x={tip[0]:.4f} m  z={tip[2]:.4f} m")
