"""Say a new angle every second."""

import time

import rclpy
from std_msgs.msg import Float64

PAUSE = 1.0  # s between two messages

rclpy.init()
node = rclpy.create_node("talker")

# Message type, topic name, and how many messages may wait to be sent.
publisher = node.create_publisher(Float64, "angle", 10)

for number in range(1, 1000):
    message = Float64()
    message.data = number / 10  # rad
    publisher.publish(message)
    print("sent", message.data)
    time.sleep(PAUSE)
