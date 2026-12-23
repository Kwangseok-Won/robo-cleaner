"""Leave the box on the slope for one second, then measure how far it has slid."""

import math

import mujoco

file = "tutorials/00-mujoco/slope.xml"
count = 500  # number of steps, 0.002 s each

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)

mujoco.mj_forward(model, data)
x = data.body("box").xpos[0]
z = data.body("box").xpos[2]

mujoco.mj_step(model, data, nstep=count)
mujoco.mj_forward(model, data)
left = x - data.body("box").xpos[0]  # m
down = z - data.body("box").xpos[2]  # m
slid = math.hypot(left, down)  # m, along the slope

mass = model.body("box").mass[0]
slope = model.geom("slope").friction[0]  # the first of three numbers
box = model.geom("box").friction[0]
print(f"friction  slope {slope}  box {box}")
print(f"mass      {mass:.0f} kg")
print(f"slid      {100 * slid:.1f} cm in {data.time:.1f} s")
