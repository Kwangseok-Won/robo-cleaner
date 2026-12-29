"""Test the programs of the ROS 2 lessons without a window.

    bash tutorials/00-ros2/run.sh --check

This starts pendulum.launch.yaml, talk.py and both listeners in a ROS domain of their
own, measures what the lessons promise and stops everything again. What the programs
print goes to files and appears only when a measurement fails.
"""

import math
import os
import re
import signal
import subprocess
import tempfile
import time
from itertools import pairwise
from pathlib import Path

import mujoco
import rclpy
from rclpy.parameter import Parameter
from rclpy.parameter_client import AsyncParameterClient
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformException, TransformListener

PROGRAMS = {
    "launch": ["ros2", "launch", "tutorials/00-ros2/pendulum.launch.yaml"],
    "talk": ["python3", "tutorials/00-ros2/talk.py"],
    "listen": ["python3", "tutorials/00-ros2/listen.py"],
    "listen_class": ["python3", "tutorials/00-ros2/listen_class.py"],
}
WEIGHT = 0.3 * 9.81 * 0.1  # N·m, holds the bar level: mass, gravity, distance
PATIENCE = 60.0  # s of real time for one measurement on a busy computer

model = mujoco.MjModel.from_xml_path("tutorials/01-mujoco/pendulum.xml")
data = mujoco.MjData(model)

# Do not talk to nodes that are still running in another terminal.
os.environ["ROS_DOMAIN_ID"] = str(50 + os.getpid() % 50)
rclpy.init()
node = rclpy.create_node(
    "check", parameter_overrides=[Parameter("use_sim_time", value=True)]
)
frames = Buffer(node=node)
listener = TransformListener(frames, node)
settings = AsyncParameterClient(node, "controller")
reset = node.create_client(Trigger, "reset")
hand = node.create_publisher(JointState, "joint_command", 1)

states = []  # the last 11 joint states, 0.2 s of simulated time
gaps = set()  # ms of simulated time from one state to the next
sent = []  # when the first and the newest state were sent: simulated s, real s
answered = []  # simulated s of the state that the newest command answers


def seconds(stamp):
    return Time.from_msg(stamp).nanoseconds * 1e-9


def record_state(state, info):
    now = seconds(state.header.stamp)
    if states:
        gaps.add(round(1000 * (now - seconds(states[-1].header.stamp))))
    states.append(state)
    del states[:-11]
    sent.append((now, info["source_timestamp"] * 1e-9))
    del sent[1:-1]


def record_command(command):
    answered[:] = [seconds(command.header.stamp)]


def fail(problem):
    raise SystemExit(f"FAIL {problem}\nThe last joint state was {states[-1:]}")


def wait_until(ready, problem):
    limit = time.monotonic() + PATIENCE
    while not ready():
        if time.monotonic() > limit:
            fail(problem)
        rclpy.spin_once(node, timeout_sec=0.05)


def rests_at(angle):
    return len(states) == 11 and all(
        abs(state.position[0] - angle) < 0.00005 and abs(state.velocity[0]) < 0.001
        for state in states
    )


def torque_is(torque):
    return all(abs(state.effort[0] - torque) < 0.0005 for state in states)


def tip():
    """Return the place of the tip that /tf reports now, or None."""
    try:
        found = frames.lookup_transform("base", "tip", Time())
    except TransformException:
        return None
    place = found.transform.translation
    is_new = sent[-1][0] - seconds(found.header.stamp) < 0.2
    return (place.x, place.y, place.z) if is_new else None


def tip_agrees():
    """Compare /tf with the place that MuJoCo works out for the same angle."""
    data.qpos[0] = states[-1].position[0]
    mujoco.mj_forward(model, data)
    place = tip()
    return place is not None and math.dist(place, data.site("tip").xpos) < 0.0005


def choose(**values):
    answer = settings.set_parameters(
        [Parameter(name, value=value) for name, value in values.items()]
    )
    wait_until(answer.done, "The controller does not answer.")
    if not all(result.successful for result in answer.result().results):
        fail(f"The controller refuses {values}.")


def push_until(torque, ready, problem):
    """Send a torque ten times per simulated second, as ros2 topic pub does."""
    command = JointState(name=["pivot"], effort=[torque])
    timer = node.create_timer(0.1, lambda: hand.publish(command))
    wait_until(ready, problem)
    timer.destroy()


def clock_agrees():
    clock = node.get_clock().now().nanoseconds * 1e-9
    return abs(clock - sent[-1][0]) < 0.2


def time_runs():
    wait_until(lambda: sent and sent[-1][0] > sent[0][0] + 2, "Time stands still.")
    simulated, real = sent[-1][0] - sent[0][0], sent[-1][1] - sent[0][1]
    if min(gaps) != 20 or not 0.6 < simulated / real < 1.1:
        fail(f"{simulated:.2f} s simulated in {real:.2f} s, states {gaps} ms apart.")
    # On a busy computer the states wait in line here, and /clock is always the newest.
    wait_until(clock_agrees, "/clock and the joint states tell different times.")
    print("ok  a state every 0.02 s, simulated and real time agree")


def controller_works():
    hold = WEIGHT * math.sin(0.5)
    wait_until(
        lambda: rests_at(0.5) and torque_is(hold),
        "P, D and gravity do not hold 0.5 rad.",
    )
    wait_until(
        lambda: answered and sent[-1][0] - answered[0] < 0.1,
        "The commands do not carry the time of the state they answer.",
    )
    wait_until(tip_agrees, "/tf and MuJoCo put the tip in different places.")
    x, _, z = tip()
    print(f"ok  P, D and gravity: +0.5000 rad, tip at x={x:.4f} z={z:.4f} m")

    # P and D alone rest where the push equals the weight: 0.8 (0.5 - q) = 0.2943 sin q.
    q = 0.367745
    assert math.isclose(0.8 * (0.5 - q), WEIGHT * math.sin(q), abs_tol=1e-6)
    choose(gravity=0.0)
    wait_until(lambda: rests_at(q), "P and D do not stop at 0.3677 rad.")
    print(f"ok  P and D alone: {states[-1].position[0]:+.4f} rad")


def reset_works():
    choose(gravity=WEIGHT, goal=-0.5)
    wait_until(lambda: rests_at(-0.5), "The bar does not reach -0.5 rad.")
    answer = reset.call_async(Trigger.Request())
    wait_until(lambda: states[-1].position[0] > 0.3, "reset does not move the bar.")
    wait_until(answer.done, "reset does not answer.")
    wait_until(lambda: rests_at(-0.5), "The bar does not go back to -0.5 rad.")
    if min(gaps) != 20:
        fail("reset turned the clock back.")
    wait_until(tip_agrees, "/tf does not follow after the reset.")
    print("ok  reset: the bar jumped to the start, the clock and /tf went on")


def motor_obeys(controller):
    os.kill(controller, signal.SIGINT)
    wait_until(lambda: torque_is(0.0), "The motor stays on without a controller.")
    print("ok  no controller: the motor goes off")

    q = math.asin(0.1 / WEIGHT)
    push_until(0.1, lambda: rests_at(q), "0.1 N·m does not hold 0.3467 rad.")
    print(f"ok  0.1 N·m by hand: {states[-1].position[0]:+.4f} rad")
    push_until(5.0, lambda: torque_is(0.2), "5.0 N·m is not cut to 0.2 N·m.")
    print("ok  5.0 N·m by hand: the motor gives 0.2")


def files_grow():
    """Each simulator file must hold every line of the one before, in the same order."""
    for small, big in pairwise(("simulator_1.py", "simulator_2.py", "simulator.py")):
        rest = iter(Path(__file__).with_name(big).read_text("utf-8").splitlines())
        for line in Path(__file__).with_name(small).read_text("utf-8").splitlines():
            if line not in rest:
                fail(f"{big} lacks a line of {small}: {line}")
    print("ok  each simulator file only adds lines to the one before")


def start(command, output):
    with open(output, "w", encoding="utf-8") as file:
        return subprocess.Popen(
            command, stdout=file, stderr=subprocess.STDOUT, start_new_session=True
        )


def stop(program):
    """Press Ctrl+C for a program and all it started. Wait until none is left."""
    for number in (signal.SIGINT, signal.SIGKILL):
        limit = time.monotonic() + 30
        try:
            os.killpg(program.pid, number)
            while time.monotonic() < limit:
                program.poll()
                os.killpg(program.pid, 0)
                time.sleep(0.05)
        except ProcessLookupError:
            return
    raise TimeoutError(f"Still running: {program.args}")


def main():
    node.create_subscription(JointState, "joint_states", record_state, 100)
    node.create_subscription(JointState, "joint_command", record_command, 100)
    # A background job of a shell script starts with Ctrl+C switched off. Switch it on.
    signal.signal(signal.SIGINT, signal.default_int_handler)

    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(ROS_LOG_DIR=folder, PYTHONUNBUFFERED="1")
        outputs = {name: Path(folder, f"{name}.txt") for name in PROGRAMS}
        running = [start(PROGRAMS[name], outputs[name]) for name in PROGRAMS]
        try:
            time_runs()
            controller_works()
            reset_works()
            launched = outputs["launch"].read_text("utf-8")
            number = re.search(r"\[controller-\d+\]: .* pid \[(\d+)\]", launched)
            motor_obeys(int(number[1]))
        except KeyboardInterrupt:
            raise SystemExit("Stopped before the end.") from None
        except BaseException:
            for name, output in outputs.items():
                print(f"---- {name} printed\n{output.read_text('utf-8')}")
            raise
        finally:
            for program in running:
                stop(program)
        for name in ("listen", "listen_class"):
            text = outputs[name].read_text("utf-8")
            if "heard" not in text:
                fail(f"{name}.py did not hear talk.py. It printed {text!r}.")
    print("ok  listen.py and listen_class.py heard talk.py")
    files_grow()
    print("PASS nodes")


if __name__ == "__main__":
    main()
