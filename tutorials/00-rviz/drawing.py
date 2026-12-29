"""Draw the way of the tip, the torque as an arrow and the torque as a number."""

import math

import rclpy
from geometry_msgs.msg import Point
from sensor_msgs.msg import JointState
from visualization_msgs.msg import Marker, MarkerArray

MOST = 1000  # points of the way that are kept, 50 come each second

rclpy.init()
node = rclpy.create_node("drawing")
publisher = node.create_publisher(MarkerArray, "drawing", 1)


# Make one thing to draw. By its name RViz2 tells it from the other things.
def thing(name, shape, frame, red, green, blue):
    marker = Marker()
    marker.ns = name
    marker.type = shape
    marker.header.frame_id = frame
    marker.color.r = red
    marker.color.g = green
    marker.color.b = blue
    marker.color.a = 1.0
    return marker


way = thing("way", Marker.LINE_STRIP, "base", 1.0, 0.45, 0.05)  # orange
way.scale.x = 0.008  # m, width of the line
way.scale.y = 0.008  # y and z are for balls (SPHERE_LIST), a line uses only x
way.scale.z = 0.008

arrow = thing("torque", Marker.ARROW, "arm", 1.0, 0.85, 0.0)  # yellow
arrow.scale.x = 0.008  # m, width of the shaft
arrow.scale.y = 0.02  # m, width of the head

number = thing("number", Marker.TEXT_VIEW_FACING, "base", 1.0, 1.0, 1.0)  # white
number.pose.position.z = 0.42  # m
number.scale.x = 0.01  # m, width of a space
number.scale.z = 0.03  # m, height of a line


# When a state arrives: bring all three up to date and send them in one message.
def draw(state):
    angle = state.position[0]
    torque = state.effort[0]

    x = -0.2 * math.sin(angle)  # m, the place of the tip, measured from base
    z = 0.35 - 0.2 * math.cos(angle)
    way.points.append(Point(x=x, z=z))
    if len(way.points) > MOST:
        way.points.pop(0)  # forget the oldest one

    arrow.points = [Point(z=-0.2), Point(x=-torque, z=-0.2)]  # as in arrow.py
    number.text = f"t={state.header.stamp.sec} s  torque={torque:+.4f} Nm"
    publisher.publish(MarkerArray(markers=[way, arrow, number]))


node.create_subscription(JointState, "joint_states", draw, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("drawing stopped")
