"""The motor of the bar in Gazebo: hear every command and pass its torque on."""

import rclpy
from rclpy.clock import Clock  # the clock on the wall, not the message Clock
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64

TIME_LIMIT = 0.5  # s that one command counts

torque = Float64()  # the last torque passed on, N·m
heard = JointState()  # the last state of the bar, empty until one comes

rclpy.init()
node = rclpy.create_node("motor")
torque_publisher = node.create_publisher(Float64, "torque", 1)


# When a command arrives: Gazebo wants one plain number, the torque.
def receive(command):
    if len(command.effort) != 1:
        print("ignored: a command needs one effort", flush=True)
        return
    torque.data = command.effort[0]
    torque_publisher.publish(torque)
    time_limit.reset()  # start the 0.5 s again


# When no command has come for 0.5 s: switch the motor off.
def motor_off():
    torque.data = 0.0
    torque_publisher.publish(torque)


# When a state arrives: keep it for the report.
def remember(state):
    heard.header = state.header
    heard.position = state.position


# Every second: show the angle and the torque asked for. The state lacks the real one.
def report():
    if len(heard.position) == 0:
        print("waiting for the angle of the bar", flush=True)
        return
    seconds = heard.header.stamp.sec + heard.header.stamp.nanosec / 1e9
    angle = heard.position[0]
    text = f"t={seconds:.2f} s  angle={angle:+.4f} rad  asked={torque.data:+.4f} N·m"
    print(text, flush=True)  # show it at once


# With use_sim_time:=true this timer counts the seconds of the bar. The report follows
# the clock on the wall, so it goes on while the world stands still.
time_limit = node.create_timer(TIME_LIMIT, motor_off)
node.create_timer(1.0, report, clock=Clock())
node.create_subscription(JointState, "joint_command", receive, 1)
node.create_subscription(JointState, "joint_states", remember, 1)
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("motor stopped")
