"""Let MuJoCo and Gazebo make the same steps with the same torque."""

import time

import mujoco
from gz.msgs.boolean_pb2 import Boolean
from gz.msgs.double_pb2 import Double
from gz.msgs.model_pb2 import Model
from gz.msgs.world_control_pb2 import WorldControl
from gz.transport import Node

TORQUE = 0.1  # N·m for both bars
LINES = 10  # below the line of the start
STEPS = 50  # of 0.002 s from line to line. Gazebo tells its angle every 10 steps.

model = mujoco.MjModel.from_xml_path("tutorials/00-mujoco/bar_motor.xml")
data = mujoco.MjData(model)
pivot = data.joint("pivot")

gazebo = Node()
heard = Model()  # the last state that Gazebo told


def hear(state):
    heard.CopyFrom(state)


# The same as gz service -s /world/lab/control --req '...'. Waits 5000 ms at most.
def control(request):
    gazebo.request("/world/lab/control", request, WorldControl, Boolean, 5000)


# How many steps Gazebo had made when it told that state.
def steps_made():
    return heard.header.stamp.sec * 500 + heard.header.stamp.nsec // 2_000_000


gazebo.subscribe(Model, "/world/lab/model/bar/joint_state", hear)
torque_publisher = gazebo.advertise("/model/bar/joint/pivot/cmd_force", Double)
print("waiting for Gazebo", flush=True)  # show it at once
time.sleep(1)  # until both programs have found each other
while not heard.joint or steps_made() > 0:
    control(WorldControl(pause=True, reset={"all": True}))  # back to time 0
    time.sleep(1)  # until Gazebo has told this state

# Both bars hang still at time 0. Now both motors get the torque.
data.actuator("drive").ctrl[0] = TORQUE
torque_publisher.publish(Double(data=TORQUE))
time.sleep(0.5)  # until the torque has arrived

print("steps      MuJoCo          Gazebo")
for line in range(LINES + 1):
    steps = line * STEPS
    angle = heard.joint[0].axis1.position
    print(f"{steps:5}  {pivot.qpos[0]:+.10f}   {angle:+.10f} rad")
    mujoco.mj_step(model, data, nstep=STEPS)
    control(WorldControl(pause=True, multi_step=STEPS))
    while steps_made() < steps + STEPS:
        time.sleep(0.01)  # until Gazebo tells the state after these steps
gazebo.unsubscribe("/world/lab/model/bar/joint_state")  # for a clean end
