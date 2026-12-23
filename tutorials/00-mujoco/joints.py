"""Let time pass, then print how high the middle of each bar is."""

import mujoco

file = "tutorials/00-mujoco/joints.xml"
count = 100  # number of steps, 0.002 s each

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
mujoco.mj_step(model, data, nstep=count)
mujoco.mj_forward(model, data)

print(f"height of the middle after {data.time:.1f} s")
for name in ("fixed_bar", "hinge_bar", "slide_bar", "free_bar"):
    height = data.geom(name).xpos[2]
    print(f"{name:12}{height:.3f} m")
