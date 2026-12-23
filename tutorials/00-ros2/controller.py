"""Hear the angle of the bar and answer every time with a torque."""

import math
import time

import rclpy
from sensor_msgs.msg import JointState

THINKING = 0.0  # s that one answer takes
QUEUE = 1  # states that may wait while the program is thinking

# The node, the settings that can be changed while it runs, and its topic.
rclpy.init()
node = rclpy.create_node("controller")
node.declare_parameter("goal", 0.5)  # rad
node.declare_parameter("kp", 0.8)  # N·m for each rad of gap
node.declare_parameter("kd", 0.0)  # N·m for each rad/s of velocity
node.declare_parameter("gravity", 0.0)  # N·m, 0.2943 holds this bar level
command_publisher = node.create_publisher(JointState, "joint_command", 1)


def setting(name):
    return node.get_parameter(name).value


# When a state arrives: work out the torque for it and send it.
def answer(state):
    angle = state.position[0]
    velocity = state.velocity[0]
    time.sleep(THINKING)
    gap = setting("goal") - angle
    push = setting("kp") * gap
    brake = setting("kd") * velocity
    lift = setting("gravity") * math.sin(angle)

    command = JointState()
    command.header.stamp = state.header.stamp  # the moment this torque answers
    command.name = ["pivot"]
    command.effort = [push - brake + lift]
    command_publisher.publish(command)


node.create_subscription(JointState, "joint_states", answer, QUEUE)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("controller stopped")
