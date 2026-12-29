"""Push the bar to and fro, so that there is always something to look at."""

import math

import rclpy
from sensor_msgs.msg import JointState

TORQUE = 0.14  # N·m, the strongest push
PERIOD = 4.0  # s for one swing there and back

rclpy.init()
node = rclpy.create_node("swing")
publisher = node.create_publisher(JointState, "joint_command", 1)


# When a state arrives: send the torque that belongs to its time. The sine goes
# from 0 to 1, down to -1 and back to 0 in one PERIOD.
def push(state):
    stamp = state.header.stamp
    seconds = stamp.sec + stamp.nanosec / 1_000_000_000

    command = JointState()
    command.header.stamp = stamp  # the moment this torque answers
    command.name = ["pivot"]
    command.effort = [TORQUE * math.sin(2 * math.pi * seconds / PERIOD)]
    publisher.publish(command)


node.create_subscription(JointState, "joint_states", push, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("swing stopped")
