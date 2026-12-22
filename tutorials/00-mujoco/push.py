"""Push the cart for three seconds, then let go."""

import mujoco

file = "tutorials/00-mujoco/cart.xml"
force = 1  # N

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)

data.actuator("push").ctrl[0] = force
for _ in range(3):
    mujoco.mj_step(model, data, nstep=500)  # 500 steps of 0.002 s
    velocity = data.joint("rail").qvel[0]
    print(f"t={data.time:.0f} s  force={force} N  velocity={velocity:.2f} m/s")

data.actuator("push").ctrl[0] = 0
for _ in range(3):
    mujoco.mj_step(model, data, nstep=500)
    velocity = data.joint("rail").qvel[0]
    print(f"t={data.time:.0f} s  force=0 N  velocity={velocity:.2f} m/s")
