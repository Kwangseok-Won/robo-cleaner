"""Load the arm of the SO-101 and measure how far its shoulder sags."""

import math

import mujoco

file = ".menagerie/models/robotstudio_so101-8b739c94709abfe1/scene.xml"
shoulder = 1.346  # rad, with this elbow the arm is stretched forward
elbow = -1.304  # rad
loads = [0.0, 0.2, 0.4, 0.6]  # kg, held in the gripper

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)


def pose():
    mujoco.mj_resetData(model, data)
    data.joint("shoulder_lift").qpos[0] = shoulder
    data.joint("elbow_flex").qpos[0] = elbow
    data.actuator("shoulder_lift").ctrl[0] = shoulder
    data.actuator("elbow_flex").ctrl[0] = elbow
    mujoco.mj_forward(model, data)


pose()
# The motor lifts with a negative torque. abs() leaves the minus out.
own = abs(data.joint("shoulder_lift").qfrc_bias[0])
# The site gripperframe of so101.xml marks the place between the jaws.
distance = data.site("gripperframe").xpos[0] - data.body("upper_arm").xpos[0]
print(f"arm alone {own:.2f} N m  distance {distance:.3f} m")

for load in loads:
    pose()
    data.joint("shoulder_lift").qfrc_applied[0] = load * 9.81 * distance
    mujoco.mj_step(model, data, nstep=400)  # 2 s
    mujoco.mj_forward(model, data)
    motor = abs(data.actuator("shoulder_lift").force[0])
    sag = math.degrees(data.joint("shoulder_lift").qpos[0] - shoulder)
    print(f"load {load:.1f} kg  motor {motor:.2f} N m  sag {sag:5.2f} deg")
