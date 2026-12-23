"""Throw a light and a heavy ball upwards with the same velocity."""

import mujoco

file = "tutorials/00-mujoco/balls.xml"
velocity = 3  # m/s, upwards

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
light = data.joint("light")
heavy = data.joint("heavy")
light.qvel[2] = velocity
heavy.qvel[2] = velocity

print("time   light ball, 0.1 kg     heavy ball, 10 kg")
for _ in range(7):
    left = f"{light.qpos[2]:.3f} m  {light.qvel[2]:6.3f} m/s"
    right = f"{heavy.qpos[2]:.3f} m  {heavy.qvel[2]:6.3f} m/s"
    print(f"{data.time:.1f} s  {left}   {right}")
    mujoco.mj_step(model, data, nstep=50)  # 50 steps of 0.002 s
