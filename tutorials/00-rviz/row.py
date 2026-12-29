"""Send twelve balls to RViz2: in twelve messages, or all in one."""

import time

import rclpy
from visualization_msgs.msg import Marker, MarkerArray

TOGETHER = False  # True: all balls in one message

rclpy.init()
node = rclpy.create_node("row")
publisher = node.create_publisher(MarkerArray, "row", 12)  # room for all messages

# Twelve balls side by side. Each has a number of its own, else only one would stay.
balls = []
for number in range(12):
    ball = Marker()
    ball.id = number
    ball.type = Marker.SPHERE
    ball.header.frame_id = "base"
    ball.pose.position.x = -0.22 + 0.04 * number  # m
    ball.pose.position.z = 0.1
    ball.scale.x = 0.03  # m
    ball.scale.y = 0.03
    ball.scale.z = 0.03
    ball.color.r = 1.0
    ball.color.g = 0.45
    ball.color.a = 1.0
    balls.append(ball)

print("waiting until RViz2 listens to /row")
try:
    while publisher.get_subscription_count() == 0:
        time.sleep(0.1)
    if TOGETHER:
        publisher.publish(MarkerArray(markers=balls))
    else:
        for ball in balls:
            publisher.publish(MarkerArray(markers=[ball]))
    print("sent 12 balls")
    time.sleep(1.0)  # s, until the last one has left
except KeyboardInterrupt:
    print("row stopped")
