"""Push the bars of both simulators with one torque and compare their angles."""

import rclpy
from sensor_msgs.msg import JointState

TORQUE = 0.1  # N·m for both bars
TIMES = [0.0, 0.1, 0.2, 0.3, 0.5, 1.0, 2.0, 5.0]  # s after the push

# All angles that each bar has told, in rad, one for every 0.02 s of its own time.
mujoco_angles = []
gazebo_angles = []

rclpy.init()
node = rclpy.create_node("compare")
command_publisher = node.create_publisher(JointState, "joint_command", 1)
command = JointState(name=["pivot"], effort=[TORQUE])


def hear_mujoco(state):
    mujoco_angles.append(state.position[0])


def hear_gazebo(state):
    gazebo_angles.append(state.position[0])


# Has this bar hung still at 0.0000 rad for its last 50 angles, that is for one second?
def hangs_still(angles):
    last = angles[-50:]
    return len(last) == 50 and max(last) < 0.00005 and min(last) > -0.00005


node.create_subscription(JointState, "mujoco/joint_states", hear_mujoco, 100)
node.create_subscription(JointState, "joint_states", hear_gazebo, 100)

print("waiting until both bars hang still", flush=True)  # show it at once
while command_publisher.get_subscription_count() < 2:  # both simulators listen
    rclpy.spin_once(node)
while not hangs_still(mujoco_angles) or not hangs_still(gazebo_angles):
    rclpy.spin_once(node)

# The last angle of a bar before the push belongs to 0.0 s. Gazebo does not wait for the
# torque, so the push begins right behind one of its angles.
gazebo_angles.clear()
while len(gazebo_angles) == 0:
    rclpy.spin_once(node)
mujoco_angles = mujoco_angles[-1:]

# Both lists grow by one angle every 0.02 s. So number 5 belongs to 0.1 s after the
# push in both of them, even when one simulator runs slower than the other.
print("after     MuJoCo    Gazebo    difference")
for seconds in TIMES:
    number = round(seconds / 0.02)
    while len(mujoco_angles) <= number or len(gazebo_angles) <= number:
        command_publisher.publish(command)
        rclpy.spin_once(node)
    a = mujoco_angles[number]
    b = gazebo_angles[number]
    print(f"{seconds:.1f} s   {a:+.4f}   {b:+.4f}   {b - a:+.4f} rad", flush=True)
