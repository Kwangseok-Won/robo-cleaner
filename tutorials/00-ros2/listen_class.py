"""Do the same as listen.py. Here the node is written as a class."""

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64


class Listener(Node):
    def __init__(self):
        super().__init__("listener")
        self.create_subscription(Float64, "angle", self.heard, 10)

    def heard(self, message):
        print("heard", message.data)


rclpy.init()
node = Listener()

try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("listener stopped")
