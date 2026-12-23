"""Draw the torque of the motor as an arrow at the tip of the bar."""

import rclpy
from geometry_msgs.msg import Point
from sensor_msgs.msg import JointState
from visualization_msgs.msg import Marker

rclpy.init()
node = rclpy.create_node("arrow")
publisher = node.create_publisher(Marker, "arrow", 1)

# What stays the same. Sizes and colours start at 0, so they have to be given.
arrow = Marker()
arrow.header.frame_id = "arm"  # measured from arm, so TF turns it like the bar
arrow.type = Marker.ARROW
arrow.scale.x = 0.008  # m, width of the shaft
arrow.scale.y = 0.02  # m, width of the head
arrow.color.r = 1.0  # red and green together are yellow
arrow.color.g = 0.85
arrow.color.a = 1.0  # 1 is solid, 0 cannot be seen


# When a state arrives: say where the arrow starts and ends, and send it.
def draw(state):
    torque = state.effort[0]  # N·m that the motor really gives
    start = Point(z=-0.2)  # m, the tip of the bar
    end = Point(x=-torque, z=-0.2)  # 1 N·m is 1 m long, a positive one pushes to -x
    arrow.points = [start, end]
    publisher.publish(arrow)


node.create_subscription(JointState, "joint_states", draw, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("arrow stopped")
