"""Make a click in RViz2 the goal of the controller."""

import math

import rclpy
from geometry_msgs.msg import PointStamped
from rclpy.parameter import Parameter
from rclpy.parameter_client import AsyncParameterClient
from sensor_msgs.msg import JointState
from visualization_msgs.msg import Marker

END = 1.0  # rad, the bar turns this far to each side

rclpy.init()
node = rclpy.create_node("goal")
controller = AsyncParameterClient(node, "controller")  # does what ros2 param does

# RViz2 reports a click only when it hits a thing. So here is a thin board to hit.
board_publisher = node.create_publisher(Marker, "board", 1)
board = Marker()
board.header.frame_id = "base"
board.type = Marker.CUBE
board.pose.position.z = 0.25  # m
board.scale.x = 0.5  # m
board.scale.y = 0.001
board.scale.z = 0.3
board.color.r = 1.0
board.color.g = 1.0
board.color.b = 1.0
board.color.a = 0.1  # 1 is solid, 0 cannot be seen

# For lesson 7: the angle of a second bar. It starts like the goal in controller.py.
goal_publisher = node.create_publisher(JointState, "goal/joint_states", 1)
goal = JointState(name=["pivot"], position=[0.5])  # rad


# When a click arrives: work out the angle and hand it to the controller.
def clicked(click):
    left = -click.point.x  # m, left of the hinge. Measured from base, the Fixed Frame
    down = 0.35 - click.point.z  # m, below the hinge
    angle = math.atan2(left, down)  # rad, the angle at which the bar points there
    angle = max(-END, min(END, angle))  # but not beyond the end of the joint
    controller.set_parameters([Parameter("goal", value=angle)])
    print(f"goal={angle:+.4f} rad", flush=True)
    goal.position = [angle]  # for lesson 7


# When a state arrives: send the board, and for lesson 7 the goal of the same moment.
def tell(state):
    board_publisher.publish(board)
    goal.header.stamp = state.header.stamp
    goal_publisher.publish(goal)


node.create_subscription(PointStamped, "clicked_point", clicked, 1)
node.create_subscription(JointState, "joint_states", tell, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("goal stopped")
