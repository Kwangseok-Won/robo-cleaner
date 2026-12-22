"""Read the accelerometer of a phone twice: lying on the floor, then falling."""

import mujoco

file = "tutorials/00-mujoco/phone.xml"
count = 150  # number of steps, 0.002 s each

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)


def show(name):
    mujoco.mj_step(model, data, nstep=count)
    mujoco.mj_forward(model, data)
    velocity = data.joint("phone").qvel[2]
    push = data.joint("phone").qfrc_constraint[2]
    acc = data.sensor("acc").data[2]
    print(f"{name:8}{velocity:6.2f} m/s  {push:7.3f} N  {acc:7.2f} m/s2")


print("        velocity    push       sensor z")
show("lying")

mujoco.mj_resetDataKeyframe(model, data, model.key("drop").id)
show("falling")
