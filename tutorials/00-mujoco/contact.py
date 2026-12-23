"""Let the ball and the box come to rest, then read how hard the floor pushes."""

import mujoco

file = "tutorials/00-mujoco/floor.xml"
count = 1000  # number of steps, 0.002 s each

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
mujoco.mj_step(model, data, nstep=count)
mujoco.mj_forward(model, data)


def show(name, half_height):
    weight = model.body(name).mass[0] * 9.81  # N
    push = data.joint(name).qfrc_constraint[2]  # N, upwards
    height = data.body(name).xpos[2]  # m
    overlap = 1000 * (half_height - height)  # mm
    print(f"{name:6}{weight:6.2f} N  {push:6.2f} N  {overlap:.3f} mm")


print(f"after {data.time:.1f} s")
print("      weight    push      overlap")
show("ball", 0.1)
show("box", 0.05)
