"""Push both bars once, then draw this one second again and again in slow motion."""

import math
import time

import rclpy
from geometry_msgs.msg import Point
from sensor_msgs.msg import JointState
from visualization_msgs.msg import Marker, MarkerArray

MAGNIFY = 1  # draw the difference between the bars this many times larger
SLOW = 10  # one second of the bars lasts this many seconds in the window

rclpy.init()
node = rclpy.create_node("slow_motion")
command_publisher = node.create_publisher(JointState, "joint_command", 1)
picture_publisher = node.create_publisher(MarkerArray, "slow_motion", 1)
command = JointState(name=["pivot"], effort=[0.1])  # N·m for both bars

# Each bar tells its state every 0.02 s. append puts it at the end of the list.
mujoco = []
gazebo = []
node.create_subscription(JointState, "mujoco/joint_states", mujoco.append, 100)
node.create_subscription(JointState, "joint_states", gazebo.append, 100)


# Have both bars hung still at 0.0000 rad for 50 states, that is for one second?
def both_hang_still():
    for state in mujoco + gazebo:
        if abs(state.position[0]) > 0.00005:
            return False
    return len(mujoco) == 50 and len(gazebo) == 50


# Are the states 0 to 50 of a bar all there, one for every 0.02 s of its own clock?
def complete(states):
    for number in range(51):
        first, now = states[0].header.stamp, states[number].header.stamp
        seconds = now.sec - first.sec + (now.nanosec - first.nanosec) / 1_000_000_000
        if abs(seconds - 0.02 * number) > 0.001:
            return False
    return True


# A bar is a thick green line from the hinge to the tip, to the right of the live bars.
def bar(name, angle, alpha):
    line = Marker(ns=name, type=Marker.LINE_STRIP)
    line.header.frame_id = "base"
    line.scale.x = 0.02  # m, the thickness
    line.color.g = 1.0
    line.color.a = alpha  # 1 is solid, 0 cannot be seen
    tip = Point(x=0.15 - 0.2 * math.sin(angle), z=0.35 - 0.2 * math.cos(angle))
    line.points = [Point(x=0.15, z=0.35), tip]
    return line


try:
    print("waiting until both simulators listen and both bars hang still")
    while command_publisher.get_subscription_count() < 2 or not both_hang_still():
        rclpy.spin_once(node)
        del mujoco[:-50], gazebo[:-50]  # the last second is enough

    # Push for 50 states. The last state before the push is number 0, as in compare.py.
    gazebo.clear()
    while len(gazebo) == 0:
        rclpy.spin_once(node)
        del mujoco[:-1]
    # That is 1 s, or longer on a slow computer. But never push for more than 5 s,
    # and only while both simulators listen.
    latest = time.monotonic() + 5
    while len(mujoco) <= 50 or len(gazebo) <= 50:
        ended = command_publisher.get_subscription_count() < 2
        if ended or time.monotonic() > latest:
            raise SystemExit("a simulator has ended or is far behind, start all again")
        command_publisher.publish(command)
        rclpy.spin_once(node, timeout_sec=0.1)
    if not complete(mujoco) or not complete(gazebo):
        raise SystemExit("a state is missing or came twice, start all again")

    # Equal numbers are equal times after the push. So these two belong together.
    print(f"look at the green bars, difference x{MAGNIFY}, Ctrl+C ends this")
    largest = 0.0
    while True:
        for number in range(51):
            angle = mujoco[number].position[0]
            gap = gazebo[number].position[0] - angle
            largest = max(largest, abs(gap))
            see_through = bar("MuJoCo", angle, 0.4)
            solid = bar("Gazebo", angle + MAGNIFY * gap, 1.0)
            picture_publisher.publish(MarkerArray(markers=[solid, see_through]))
            time.sleep(0.02 * SLOW)
        print(f"difference up to {largest:.4f} rad, {200 * largest:.1f} mm at the tip")
except KeyboardInterrupt:
    print("slow motion stopped")
