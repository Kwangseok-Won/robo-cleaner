"""Write a new angle, then read the end of the bar before and after mj_forward."""

import mujoco

file = "tutorials/00-mujoco/two_things.xml"

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)


def show(name):
    angle = data.joint("pivot").qpos[0]
    x = data.site("tip").xpos[0]
    z = data.site("tip").xpos[2]
    print(f"{name:16}{data.time:.3f} s  {angle:.6f} rad  {x:9.6f} m  {z:.6f} m")


print("                time     angle          tip x        tip z")

mujoco.mj_forward(model, data)
show("1 start")

data.joint("pivot").qpos[0] = 0.5
show("2 angle = 0.5")

mujoco.mj_forward(model, data)
show("3 mj_forward")

mujoco.mj_step(model, data)
show("4 mj_step")

mujoco.mj_forward(model, data)
show("5 mj_forward")
