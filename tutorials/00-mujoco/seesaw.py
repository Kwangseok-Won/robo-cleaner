"""Move two boxes along a seesaw. Which side goes down?"""

import mujoco

file = "tutorials/00-mujoco/seesaw.xml"

model = mujoco.MjModel.from_xml_path(file)

print("distance        height after 2 s")
print("1 kg   2 kg     1 kg    2 kg")

for left, right in ((0.4, 0.4), (0.8, 0.4), (0.8, 0.2)):  # m from the pivot
    model.body("left").pos[0] = -left
    model.body("right").pos[0] = right

    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=1000)  # 1000 steps of 0.002 s
    mujoco.mj_forward(model, data)

    left_z = data.body("left").xpos[2]
    right_z = data.body("right").xpos[2]
    print(f"{left} m  {right} m    {left_z:.2f} m  {right_z:.2f} m")
