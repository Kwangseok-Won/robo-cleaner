"""Move the bar to an angle on request, report the way, stop when told to.

This program takes the place of controller.py. Do not run both.
"""

import math
import sys
import time

import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from sensor_msgs.msg import JointState

try:
    from turtlesim_msgs.action import RotateAbsolute
except ImportError:
    sys.exit("Install the action type: sudo apt install ros-lyrical-turtlesim-msgs")

RANGE = 1.0  # rad, the joint cannot turn further
CLOSE = 0.01  # rad, near enough to count as arrived
KP = 0.05  # N·m for each rad of gap, weak on purpose: a move takes seconds
KD = 0.02  # N·m for each rad/s of velocity
GRAVITY = 0.2943  # N·m, holds the bar level

# What this program knows. The functions below read and change it.
bar = {"angle": 0.0, "goal": 0.0, "moving": False}


def gap():
    return bar["goal"] - bar["angle"]


# When a state arrives: push towards the goal, as controller.py does.
def control(state):
    bar["angle"] = state.position[0]
    push = KP * gap()
    brake = KD * state.velocity[0]
    lift = GRAVITY * math.sin(bar["angle"])

    command = JointState()
    command.header.stamp = state.header.stamp
    command.name = ["pivot"]
    command.effort = [push - brake + lift]
    command_publisher.publish(command)


# When a goal arrives: say yes or no at once.
def check(goal):
    if bar["moving"]:
        print("refused: the last goal is not finished", flush=True)
        return GoalResponse.REJECT
    if abs(goal.theta) > RANGE:
        print(f"refused: the joint turns only {RANGE} rad to each side", flush=True)
        return GoalResponse.REJECT
    return GoalResponse.ACCEPT


# When someone wants to cancel: always say yes.
def allow(move):
    return CancelResponse.ACCEPT


# After a yes: go there. This takes seconds, and control() goes on beside it.
def go(move):
    start = bar["angle"]
    bar["moving"] = True
    bar["goal"] = move.request.theta
    print(f"goal {bar['goal']:+.2f} rad", flush=True)

    # Ctrl+C makes rclpy.ok() false.
    while abs(gap()) > CLOSE and not move.is_cancel_requested and rclpy.ok():
        move.publish_feedback(RotateAbsolute.Feedback(remaining=gap()))
        time.sleep(0.5)

    if rclpy.ok() and move.is_cancel_requested:
        bar["goal"] = bar["angle"]  # hold the bar where it is now
        move.canceled()
        print(f"canceled, holding {bar['angle']:+.2f} rad", flush=True)
    elif rclpy.ok():
        move.succeed()
        print(f"arrived at {bar['angle']:+.2f} rad", flush=True)
    bar["moving"] = False
    return RotateAbsolute.Result(delta=bar["angle"] - start)


rclpy.init()
node = rclpy.create_node("arm")
command_publisher = node.create_publisher(JointState, "joint_command", 1)
node.create_subscription(JointState, "joint_states", control, 1)
server = ActionServer(
    node,
    RotateAbsolute,
    "go_to_angle",
    go,
    goal_callback=check,
    cancel_callback=allow,
    callback_group=ReentrantCallbackGroup(),  # may run while control() runs
)
try:
    rclpy.spin(node, MultiThreadedExecutor(num_threads=4))
except KeyboardInterrupt:
    print("arm stopped")
