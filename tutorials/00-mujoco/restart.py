"""Let the bar swing for 0.2 s four times. Every swing starts at 0.5 rad."""

import mujoco

file = "tutorials/00-mujoco/two_things.xml"

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)


def swing(name):
    angle = data.joint("pivot").qpos[0]
    velocity = data.joint("pivot").qvel[0]
    before = f"{data.time:.3f} s  {angle:.4f} rad  {velocity:7.4f} rad/s"
    mujoco.mj_step(model, data, nstep=100)  # 100 steps of 0.002 s
    after = data.joint("pivot").qpos[0]
    print(f"{name:22}{before}  {after:7.4f} rad")


print("                      time     angle       velocity        0.2 s later")

data.joint("pivot").qpos[0] = 0.5
swing("1 new data")

data.joint("pivot").qpos[0] = 0.5
swing("2 only angle = 0.5")

mujoco.mj_resetData(model, data)
data.joint("pivot").qpos[0] = 0.5
swing("3 after mj_resetData")

mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
swing("4 keyframe start")
