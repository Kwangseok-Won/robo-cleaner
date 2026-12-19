"""Send angles through the bridge and compare joint feedback, TF and simulation time."""

import math
import time

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64
from tf2_ros import Buffer, TransformException, TransformListener


def check(node: Node) -> None:
    angles = node.create_publisher(Float64, "/pendulum/cmd_pos", 1)
    position = None
    sample_time = 0

    def record(message: JointState) -> None:
        nonlocal position, sample_time
        if "pivot" in message.name:
            index = message.name.index("pivot")
            if index < len(message.position):
                position = message.position[index]
                sample_time = Time.from_msg(message.header.stamp).nanoseconds

    node.create_subscription(JointState, "/joint_states", record, 1)
    frames = Buffer()
    listener = TransformListener(frames, node)
    clock = node.get_clock()
    for goal in (0.5, -0.5, 0.0):
        expected = (-0.2 * math.sin(goal), 0.0, 0.35 - 0.2 * math.cos(goal))
        start = clock.now().nanoseconds
        in_range_since = None
        tip = None
        position = None
        # A paused simulation must still time out on the host clock.
        deadline = time.monotonic() + 30
        next_command = 0.0
        while time.monotonic() < deadline:
            if time.monotonic() >= next_command:
                angles.publish(Float64(data=goal))
                next_command = time.monotonic() + 0.2
            rclpy.spin_once(node, timeout_sec=0.05)
            if position is None or not math.isclose(position, goal, abs_tol=0.002):
                in_range_since = None
                continue
            if in_range_since is None:
                in_range_since = max(start, sample_time)
            # Wait for feedback and TF after 100 ms at the target.
            settled = in_range_since + 100_000_000
            if sample_time < settled:
                continue
            try:
                transform = frames.lookup_transform("base", "tip", Time())
            except TransformException:
                continue
            point = transform.transform.translation
            tip = (point.x, point.y, point.z)
            stamp = Time.from_msg(transform.header.stamp).nanoseconds
            now = clock.now().nanoseconds
            if settled <= stamp <= now and math.dist(tip, expected) < 0.0005:
                print(
                    f"goal={goal:+.1f} pivot={position:+.4f} "
                    f"tip=({point.x:+.5f}, {point.y:+.5f}, {point.z:+.5f}) "
                    f"t={now * 1e-9:.3f}s",
                    flush=True,
                )
                break
        else:
            raise TimeoutError(
                f"goal={goal}, pivot={position}, tip={tip}, "
                f"clock_ns={clock.now().nanoseconds}. Check clock, joints and TF."
            )
    listener.unregister()
    print("PASS bridge")


if __name__ == "__main__":
    with (
        rclpy.init(),
        Node(
            "check_pendulum",
            parameter_overrides=[Parameter("use_sim_time", value=True)],
        ) as node,
    ):
        check(node)
