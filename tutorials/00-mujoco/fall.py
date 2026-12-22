"""Let the ball of fall.xml fall step by step in MuJoCo."""

import mujoco

file = "tutorials/00-mujoco/fall.xml"
count = 3  # number of steps

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)

for _ in range(count):
    mujoco.mj_step(model, data)
    mujoco.mj_forward(model, data)
    height = data.body("ball").xpos[2]
    print(f"t={data.time:.3f} s  height={height:.4f} m")
