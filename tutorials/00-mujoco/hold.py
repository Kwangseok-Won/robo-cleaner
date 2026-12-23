"""Let the motor twist the bar for 0.2 s. Every try starts at 0.5 rad."""

import mujoco

file = "tutorials/00-mujoco/bar_motor.xml"
torques = [0.0, 0.1, 0.2]  # N m

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)

for torque in torques:
    mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
    data.actuator("drive").ctrl[0] = torque
    mujoco.mj_step(model, data, nstep=100)  # 100 steps of 0.002 s
    mujoco.mj_forward(model, data)
    angle = data.sensor("angle").data[0]
    print(f"torque {torque:.4f} N m  angle {angle:.4f} rad")
