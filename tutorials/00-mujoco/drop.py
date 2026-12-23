"""Let the ball of floor.xml fall 0.1 m and follow what the floor does to it."""

import mujoco

file = "tutorials/00-mujoco/floor.xml"

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)

print("time     push      overlap  velocity")
for count in (71, 4, 5, 10, 10, 50):  # steps before each line, 0.002 s each
    mujoco.mj_step(model, data, nstep=count)
    mujoco.mj_forward(model, data)
    push = data.joint("ball").qfrc_constraint[2]  # N, upwards
    height = data.body("ball").xpos[2]  # m
    overlap = 1000 * (0.1 - height)  # mm
    velocity = data.joint("ball").qvel[2]  # m/s, minus means downwards
    print(f"{data.time:.3f} s  {push:5.1f} N  {overlap:.2f} mm  {velocity:5.2f} m/s")
