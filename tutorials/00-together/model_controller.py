"""Hear the angle of the bar, ask MuJoCo which torque holds it there, answer."""

import mujoco
import rclpy
from sensor_msgs.msg import JointState

rclpy.init()
node = rclpy.create_node("controller")

# What this program knows about the bar stands in a file. It is read once, at the start.
node.declare_parameter("file", "tutorials/00-mujoco/bar_motor.xml")
model = mujoco.MjModel.from_xml_path(node.get_parameter("file").value)
data = mujoco.MjData(model)
pivot = data.joint("pivot")

# The settings that can be changed while it runs, and the topic it writes to.
node.declare_parameter("goal", 0.5)  # rad
node.declare_parameter("kp", 0.8)  # N·m for each rad of gap
node.declare_parameter("kd", 0.08)  # N·m for each rad/s of velocity
command_publisher = node.create_publisher(JointState, "joint_command", 1)


def setting(name):
    return node.get_parameter(name).value


# Lay the bar of MuJoCo at this angle and work out everything for this one moment.
# There is no mj_step: this bar never moves by itself. MuJoCo is a calculator here.
def holding_torque(angle):
    pivot.qpos[0] = angle
    mujoco.mj_forward(model, data)
    return pivot.qfrc_bias[0]


# When a state arrives: work out the torque for it and send it.
def answer(state):
    angle = state.position[0]
    velocity = state.velocity[0]
    gap = setting("goal") - angle
    push = setting("kp") * gap
    brake = setting("kd") * velocity
    lift = holding_torque(angle)

    command = JointState()
    command.header.stamp = state.header.stamp  # the moment this torque answers
    command.name = ["pivot"]
    command.effort = [push - brake + lift]
    command_publisher.publish(command)


node.create_subscription(JointState, "joint_states", answer, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("controller stopped")
