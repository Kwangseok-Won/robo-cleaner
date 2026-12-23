"""Own the pendulum: move it, tell everyone its angle, obey torque commands."""

import mujoco
import rclpy
from rclpy.time import Time
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger

PERIOD = 0.02  # s from one message to the next
STEPS = 10  # MuJoCo steps of 0.002 s in that time
TIME_LIMIT = 0.5  # s that one command counts

# Only this program holds the data of the bar. It starts at 0.5 rad.
model = mujoco.MjModel.from_xml_path("tutorials/01-mujoco/pendulum.xml")
data = mujoco.MjData(model)
mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
pivot = data.joint("pivot")
drive = data.actuator("drive")

# The node and the two topics it writes to.
rclpy.init()
node = rclpy.create_node("simulator")
clock_publisher = node.create_publisher(Clock, "/clock", 1)
state_publisher = node.create_publisher(JointState, "joint_states", 1)


# Every 0.02 s: move on, then tell everyone the time and the state of the joint.
def tick():
    mujoco.mj_step(model, data, nstep=STEPS)
    # ROS 2 writes a time as whole nanoseconds.
    milliseconds = round(data.time * 1000)
    now = Time(nanoseconds=milliseconds * 1_000_000).to_msg()

    clock = Clock()
    clock.clock = now
    clock_publisher.publish(clock)

    state = JointState()
    state.header.stamp = now
    state.name = ["pivot"]
    state.position = [pivot.qpos[0]]  # rad
    state.velocity = [pivot.qvel[0]]  # rad/s
    state.effort = [drive.force[0]]  # N·m that the motor really gives
    state_publisher.publish(state)


# Every second: show the angle and the torque in this terminal.
def report():
    angle = pivot.qpos[0]
    torque = drive.force[0]
    text = f"t={data.time:.1f} s  angle={angle:+.4f} rad  torque={torque:+.4f} N·m"
    print(text, flush=True)  # show it at once


# When no command has come for 0.5 s: switch the motor off.
def motor_off():
    drive.ctrl[0] = 0.0


# When a command arrives: ask the motor for its torque.
def receive(command):
    drive.ctrl[0] = command.effort[0]
    time_limit.reset()  # start the 0.5 s again


# When someone asks for it: put the bar back at the start. The clock goes on.
def reset(request, response):
    now = data.time
    mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
    data.time = now
    response.success = True
    response.message = "the bar is back at 0.5 rad"
    return response


# Say who is called when. Then wait, and ROS 2 does the calling.
node.create_timer(PERIOD, tick)
node.create_timer(1.0, report)
time_limit = node.create_timer(TIME_LIMIT, motor_off)
node.create_subscription(JointState, "joint_command", receive, 1)
node.create_service(Trigger, "reset", reset)
report()
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("simulator stopped")
