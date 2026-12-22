"""Compare the height of the ball after one second for four lengths of a step."""

import mujoco

file = "tutorials/00-mujoco/fall.xml"
exact = -3.905  # m, height after 1 s from the exact formula

model = mujoco.MjModel.from_xml_path(file)


def fall(timestep, count):
    model.opt.timestep = timestep  # used instead of the 0.1 in fall.xml
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=count)
    mujoco.mj_forward(model, data)
    height = data.body("ball").xpos[2]
    # :6 fills a number up to six characters, so that the columns line up.
    print(f"{timestep:6} s {count:6}   {height:.4f} m   {exact - height:.4f} m")


print("height of the ball after 1 second")
print("timestep  steps      height   too low by")
fall(0.1, 10)
fall(0.01, 100)
fall(0.002, 500)
fall(0.001, 1000)
print(f"exact formula     {exact:.4f} m")
