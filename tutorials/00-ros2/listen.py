"""Print every angle that arrives."""

import rclpy
from std_msgs.msg import Float64


def heard(message):
    print("heard", message.data)


rclpy.init()
node = rclpy.create_node("listener")

# Message type, topic name, who to call, and how many messages may wait to be read.
node.create_subscription(Float64, "angle", heard, 10)

try:
    rclpy.spin(node)  # wait here and call heard() for every message
except KeyboardInterrupt:
    print("listener stopped")
