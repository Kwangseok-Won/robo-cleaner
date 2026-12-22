"""Send the shoulder of the SO-101 to -60 degrees in two ways: qpos and ctrl."""

import math

import mujoco

file = ".menagerie/models/robotstudio_so101-8b739c94709abfe1/scene.xml"
goal = math.radians(-60)  # rad

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)


def watch(name):
    start = math.degrees(data.joint("shoulder_lift").qpos[0])
    mujoco.mj_step(model, data, nstep=100)  # 100 steps of 0.005 s
    middle = math.degrees(data.joint("shoulder_lift").qpos[0])
    mujoco.mj_step(model, data, nstep=100)
    end = math.degrees(data.joint("shoulder_lift").qpos[0])
    print(f"{name:13}{start:5.1f}  {middle:5.1f}  {end:5.1f} deg")


print("              0 s   0.5 s    1 s")

data.joint("shoulder_lift").qpos[0] = goal
watch("1 only qpos")

mujoco.mj_resetData(model, data)
data.actuator("shoulder_lift").ctrl[0] = goal
watch("2 only ctrl")
