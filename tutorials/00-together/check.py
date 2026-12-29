"""Test the programs of the lessons on MuJoCo, ROS 2 and Gazebo without a window.

    bash tutorials/00-together/run.sh --check

This types the commands of the lessons in a ROS domain and a Gazebo partition of their
own, waits for the numbers that the lessons promise and stops everything again. What the
programs print goes to files and appears only when a promise is broken.
"""

import faulthandler
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import mujoco
import rclpy
import yaml
from gz.msgs.boolean_pb2 import Boolean
from gz.msgs.world_control_pb2 import WorldControl
from gz.transport import Node as GazeboNode
from rclpy.parameter import Parameter
from rclpy.parameter_client import AsyncParameterClient
from rclpy.time import Time
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import MarkerArray

HERE = "tutorials/00-together"
WORLD = "tutorials/00-gazebo/bar.sdf"
MODEL = "tutorials/00-mujoco/bar_motor.xml"
CONTROLLER = "python3 tutorials/00-ros2/controller.py --ros-args"
SIMULATOR = "python3 tutorials/00-ros2/simulator.py --ros-args"
ANSWERS = "python3 tutorials/00-together/model_controller.py"
BRIDGE = "ros2 run ros_gz_bridge parameter_bridge"
ANGLE = "/world/lab/model/bar/joint_state"  # as Gazebo calls it
FORCE = "/model/bar/joint/pivot/cmd_force"
LOAD = '<geom name="load" type="sphere" pos="0 0 -0.2" size="0.02" mass="0.05"/>'
PUSH = f"gz topic -t {FORCE} -m gz.msgs.Double -p 'data: 0.1'"
PATIENCE = 60  # s of real time for one promise on a busy computer

# Do not talk to programs that are still running in another terminal. ASIDE, NOWHERE and
# OTHER are for programs that run beside the first lesson and must not be heard there.
DOMAIN = 50 + os.getpid() % 25 * 2
PARTITION = f"check-{os.getpid()}"
ASIDE = {"ROS_DOMAIN_ID": str(DOMAIN + 1), "GZ_PARTITION": f"{PARTITION}-aside"}
NOWHERE = {**ASIDE, "GZ_PARTITION": f"{PARTITION}-nowhere"}
OTHER = {"GZ_PARTITION": f"{PARTITION}-other"}
os.environ.update(ROS_DOMAIN_ID=str(DOMAIN), GZ_PARTITION=PARTITION)
rclpy.init()
node = rclpy.create_node("check")
gazebo = GazeboNode()
settings = AsyncParameterClient(node, "controller")
torque_by_hand = node.create_publisher(Float64, "torque", 1)
command_by_hand = node.create_publisher(JointState, "joint_command", 1)

states = {}  # topic: its joint states of the last second of simulated time
commands = []  # from the controller and from this program
asked = [0.0]  # N·m, the torques sent to Gazebo
running = {}  # name: program
interrupted = []  # not empty after Ctrl+C
folder = Path(tempfile.mkdtemp())


# ---- The programs of the lessons


def start(name, command, **environment):
    # setpriv: the program gets Ctrl+C from the system if this test dies before it.
    with open(folder / f"{name}.txt", "w", encoding="utf-8") as file:
        running[name] = subprocess.Popen(
            ["setpriv", "--pdeathsig", "INT", *shlex.split(command)],
            stdout=file,
            stderr=subprocess.STDOUT,
            env={**os.environ, **environment},
            start_new_session=True,
        )


def said(name):
    return (folder / f"{name}.txt").read_text("utf-8")


def reach(program, number):
    """Send a signal to a program and all it started. Return whether any is left."""
    program.poll()
    try:
        os.killpg(program.pid, number)
    except ProcessLookupError:
        return False
    return True


def stop(*names):
    """Press Ctrl+C for these programs and wait until none is left."""
    left = [running.pop(name) for name in names]
    for number in (signal.SIGINT, signal.SIGKILL):
        left = [program for program in left if reach(program, number)]
        limit = time.monotonic() + 15
        while left and time.monotonic() < limit:
            time.sleep(0.05)
            left = [program for program in left if reach(program, 0)]


def stop_part(launched, part):
    """Press Ctrl+C for one program of a launch file, as pkill -INT -f does."""
    number = re.search(rf"\[{part}-\d+\]: .* pid \[(\d+)\]", said(launched))
    os.kill(int(number[1]), signal.SIGINT)
    # "has finished" or, when Python was in the middle of something, "has died".
    ended = rf"\[{part}-\d+\]: process has "
    expect(lambda: re.search(ended, said(launched)), f"{part} ends")


def text_of(name):
    """Wait until a program ends by itself. Return what it printed."""
    expect(lambda: running[name].poll() is not None, f"{name} ends")
    del running[name]
    return said(name)


def control(**request):
    """Ask the world of Gazebo to pause, to run, to make steps or to start again."""
    done, answer = gazebo.request(
        "/world/lab/control", WorldControl(**request), WorldControl, Boolean, 5000
    )
    expect(lambda: done and answer.data, f"Gazebo obeys {request}", 0)


def choose(**values):
    """Do what ros2 param set /controller does."""
    expect(settings.services_are_ready, "the controller can be asked")
    answer = settings.set_parameters(
        [Parameter(name, value=value) for name, value in values.items()]
    )
    expect(answer.done, f"the controller answers to {values}")
    results = answer.result().results
    expect(lambda: all(one.successful for one in results), f"it takes {values}", 0)


# ---- The promises


def expect(kept, promise, patience=PATIENCE):
    # ROS 2 programs share memory. One that ends in the wrong moment can leave a lock
    # behind, and the next sender waits for ever. Then this alarm ends the test.
    faulthandler.dump_traceback_later(patience + 60, exit=True)
    limit = time.monotonic() + patience
    while not kept():
        if interrupted:
            raise SystemExit("Stopped before the end.")
        if time.monotonic() > limit:
            raise SystemExit(f"FAIL {promise}")
        rclpy.spin_once(node, timeout_sec=0.05)
    if promise.startswith("lesson"):
        print("ok  ", promise)


def expect_lines(promise, text, *lines):
    missing = [line for line in lines if line not in text.splitlines()]
    if missing:
        promise = f"{promise}\nThis line is missing: {missing[0]}\n{text}"
    expect(lambda: not missing, promise, 0)


def hear(topic):
    states[topic] = []

    def record(state):
        states[topic].append(state)
        del states[topic][:-51]

    node.create_subscription(JointState, topic, record, 100)


def angles(topic="joint_states"):
    return [state.position[0] for state in states[topic]]


def seconds_of(message):
    return Time.from_msg(message.header.stamp).nanoseconds / 1e9


def now():
    return seconds_of(states["joint_states"][-1])


def rests_at(angle, topic="joint_states"):
    last = states[topic][-11:]
    return len(last) == 11 and all(
        abs(state.position[0] - angle) < 0.00005 and abs(state.velocity[0]) < 0.001
        for state in last
    )


def shows(terminal, angle, torque):
    """Has terminal 1 shown this line, and does the bar really rest there?"""
    line = f"angle={angle:+.4f} rad  asked={torque:+.4f} N·m"
    return rests_at(angle) and line in said(terminal)


def wait(seconds):
    """Let real time go by and go on listening."""
    end = time.monotonic() + seconds
    expect(lambda: time.monotonic() > end, "real time goes by")


def let_pass(seconds):
    """Forget the old states and let this much simulated time go by."""
    for heard in states.values():
        heard.clear()
    expect(angles, "Gazebo tells the angle")
    end = now() + seconds
    expect(lambda: now() > end, "time runs in Gazebo")


# ---- The lessons


def files():
    bar = Path(WORLD).read_text("utf-8").splitlines()
    robot = Path(HERE, "robot.sdf").read_text("utf-8")
    expect_lines("lesson 5: robot.sdf only adds lines to bar.sdf", robot, *bar)
    other = Path(HERE, "other_bar.sdf").read_text("utf-8").splitlines()[1:]
    pairs = zip(bar, other, strict=True)  # without its head
    changed = [new.strip() for old, new in pairs if old != new and "<!--" not in new]
    expect(
        lambda: changed == ['<inertial auto="true"><mass>0.4</mass></inertial>'],
        "lesson 3: other_bar.sdf is bar.sdf with another mass",
        0,
    )
    bridge = yaml.safe_load(Path(HERE, "bridge.yaml").read_text("utf-8"))
    bad = yaml.safe_load(Path(HERE, "bad_bridge.yaml").read_text("utf-8"))
    bad[0]["gz_topic_name"] = ANGLE
    bad[1]["direction"] = "ROS_TO_GZ"
    expect(
        lambda: bad == bridge,
        "lesson 1: two repairs turn bad_bridge.yaml into bridge.yaml",
        0,
    )


def start_trials():
    """Start what can run by itself beside the first lesson."""
    text = Path(HERE, "try_gains.py").read_text("utf-8")
    text = text.replace("HOLD = 1 ", "HOLD = 10 ").replace("(3.0, 0.02)", "(1.5, 0.0)")
    (folder / "slow.py").write_text(text, "utf-8")
    start("hold_1", f"python3 {HERE}/try_gains.py")
    start("hold_10", f"python3 {folder}/slow.py")
    names = "-r joint_states:=trial/joint_states -r joint_command:=trial/joint_command"
    start(
        "trial_simulator",
        f"{SIMULATOR} {names} -r __node:=trial_simulator -r /clock:=trial/clock",
    )
    start(
        "trial_controller",
        f"{CONTROLLER} {names} -r __node:=trial_controller -p kp:=3.0",
    )
    names = (
        "-r joint_states:=nobody/joint_states -r joint_command:=nobody/joint_command"
    )
    start(
        "alone", f"python3 {HERE}/motor.py --ros-args {names} -r torque:=nobody/torque"
    )
    start("typo", f"ros2 launch {HERE}/robot.launch.yaml sim:=mujco", **ASIDE)
    start("mujoco", f"ros2 launch {HERE}/robot.launch.yaml sim:=mujoco", **ASIDE)
    start("no_file", f"ros2 launch {HERE}/gazebo.launch.yaml world:=no.sdf", **NOWHERE)
    start("gazebo_aside", f"gz sim -s {WORLD}", **ASIDE)
    start("gazebo_other", f"gz sim -s -r {HERE}/other_bar.sdf", **OTHER)


def trials():
    expect_lines(
        "lesson 4: try_gains.py, an answer at every step: kp 3 rests at 0.4567 rad",
        text_of("hold_1"),
        " 0.8  0.00   0.3677 rad    0.000 rad",
        " 3.0  0.00   0.4567 rad    0.000 rad",
        " 3.0  0.08   0.4567 rad    0.000 rad",
    )
    expect_lines(
        "lesson 4: HOLD = 10: kp 3 shakes, brake 0.08 or kp 1.5 calms, 0.5 trembles",
        text_of("hold_10"),
        " 3.0  0.00   not in 10 s   0.096 rad",
        " 3.0  0.08   0.4567 rad    0.000 rad",
        " 1.5  0.00   0.4200 rad    0.000 rad",
        " 3.0  0.50   not in 10 s   0.003 rad",
    )
    start("other_angle", "gz model -m bar -l arm", **OTHER)
    last = text_of("other_angle").split()[-2]
    expect(
        lambda: abs(float(last) - 0.257684) < 0.00005,
        f"lessons 1, 3: a bridge for one name, 0.1 N·m, other_bar.sdf rests at {last}",
        0,
    )
    stop("other_push", "gazebo_other")
    start("inside_angle", "gz model -m bar -l arm", **ASIDE)
    last = text_of("inside_angle").split()[-2]
    expect(
        lambda: abs(float(last) - 0.456736) < 0.00005,
        f"lesson 4: kp 3 inside Gazebo, an answer at every step, rests: {last} rad",
        0,
    )
    stop("gazebo_inside")
    line = r"\[simulator-1\] .* angle=\+0.5000 rad  torque=\+0.1411 N·m"
    expect(
        lambda: re.search(line, said("mujoco")) and "gazebo" not in said("mujoco"),
        "lesson 6: sim:=mujoco, +0.5000 rad with +0.1411 N·m without Gazebo",
    )
    no_file = text_of("no_file")
    expect(
        lambda: "Unable to find or download file no.sdf" in no_file,
        "lesson 2: a wrong name behind world:= is told, then everything ends",
        0,
    )
    typo = text_of("typo")
    expect(
        lambda: "Valid options are" in typo and "process started" not in typo,
        "lesson 6: sim:=mujco is an error, nothing starts",
        0,
    )
    stop("mujoco", "alone")
    alone = said("alone")
    expect(
        lambda: "waiting for the angle of the bar" in alone and "t=" not in alone,
        "lesson 2: motor.py says that it hears no bar",
        0,
    )


def lesson_1():
    start("gazebo", f"gz sim -s -r {WORLD}")
    expect(lambda: {ANGLE, FORCE} <= set(gazebo.topic_list()), "Gazebo starts")
    same_name = node.create_publisher(Float64, FORCE, 1)
    expect(
        lambda: (
            node.count_publishers(FORCE) == 1
            and node.count_subscribers(FORCE) == 0
            and count(FORCE) == (0, 1)
        ),
        "lesson 1: the same name on both sides, but the two sides do not meet",
    )

    # The four numbers. This program itself speaks and listens on /torque.
    start("bad", f"{BRIDGE} --ros-args -p config_file:={HERE}/bad_bridge.yaml")
    expect(
        lambda: (
            count(ANGLE) == (1, 0)
            and node.count_publishers("joint_states") == 1
            and count(FORCE) == (0, 2)
            and node.count_publishers("torque") == 2
            and node.count_subscribers("torque") == 1
        ),
        "lesson 1: bad_bridge.yaml, nobody hears the angle, the torque goes backwards",
    )
    stop("bad")
    one_name = f"{FORCE}@std_msgs/msg/Float64]gz.msgs.Double"
    start("other_push", f"{BRIDGE} '{one_name}'", **OTHER)
    timer = node.create_timer(0.5, lambda: same_name.publish(Float64(data=0.1)))

    start("one_line", f"{BRIDGE} '{ANGLE}@sensor_msgs/msg/JointState[gz.msgs.Model'")
    start("file", f"{BRIDGE} --ros-args -p config_file:={HERE}/bridge.yaml")
    same_steps()

    # Now both bridges are there. Push first from Gazebo, then from ROS 2.
    hear(ANGLE)
    expect(lambda: angles(ANGLE), "the one line brings the angle")
    start("push", PUSH)
    control(pause=False)
    expect(
        lambda: rests_at(0.346693, ANGLE) and list(states[ANGLE][-1].effort) == [0.0],
        "lesson 1: one bridge line brings the angle +0.3467 rad, its effort is 0.0",
    )
    stop("push", "one_line")
    expect(
        lambda: (
            count(ANGLE) == count(FORCE) == (1, 1)
            and node.count_subscribers("torque") == 2
            and said("file").count("Creating") == 3
        ),
        "lesson 1: bridge.yaml, three lines, one speaker and one listener each",
    )
    torque_by_hand.publish(Float64(data=0.05))
    expect(
        lambda: rests_at(0.170726),
        "lesson 1: one torque of 0.05 N·m from ROS 2 holds +0.1707 rad",
    )
    torque_by_hand.publish(Float64(data=-0.05))
    expect(
        lambda: rests_at(-0.170726),
        "lesson 1: one torque of -0.05 N·m holds -0.1707 rad",
    )
    timer.destroy()
    stop("gazebo")
    wait(0.5)  # its last messages are still on their way
    states["joint_states"].clear()
    wait(0.5)
    # Mostly one. A bridge that has just ended may be counted for some seconds more.
    expect(
        lambda: (
            count(ANGLE) == (0, 1)
            and node.count_publishers("joint_states") >= 1
            and not angles()
        ),
        "lesson 1: Gazebo has ended, only Gazebo's side counts no speaker",
    )
    stop("file")


def count(topic):
    """Return how many programs speak and how many listen on Gazebo's side."""
    speakers, listeners = gazebo.topic_info(topic)
    return len(speakers), len(listeners)


def same_steps():
    # Beside it the same with a torque that turns the bar to the end of its range.
    text = Path(HERE, "same_steps.py").read_text("utf-8")
    text = text.replace("TORQUE = 0.1 ", "TORQUE = 0.2 ")
    (folder / "far.py").write_text(text, "utf-8")
    start("same", f"python3 {HERE}/same_steps.py")
    start("far", f"python3 {folder}/far.py", **ASIDE)
    rows = table_of("same")
    expect(
        lambda: len(rows) == 11 and all(left == right for _, left, right in rows),
        f"equal rows in {rows}",
        0,
    )
    expect_lines(
        "lesson 3: 500 steps with 0.1 N·m, both bars equal in ten digits",
        said("same"),
        "   50  +0.1015145629   +0.1015145629 rad",
        "  500  +0.3397391577   +0.3397391577 rad",
    )
    expect(angles, "the bridge brings the angle")
    wait(0.5)
    expect(lambda: round(500 * now()) == 550, "afterwards the world stands still", 0)
    rows = table_of("far")
    expect(
        lambda: (
            len(rows) == 11
            and rows[3] == ("150", "+0.8930564155", "+0.8930564155")
            and [round(float(angle), 4) for angle in rows[4][1:]] == [1.0049, 0.9939]
        ),
        "lesson 3: with 0.2 N·m equal up to step 150, apart at the end of the range",
        0,
    )
    stop("gazebo_aside")
    # The controller of the Gazebo course. It answers inside the server at every step.
    text = Path("tutorials/00-gazebo/bar_goal.sdf").read_text("utf-8")
    gains = "<p_gain>3</p_gain><i_gain>0</i_gain><d_gain>0</d_gain>"
    gains += "<initial_position>0.5</initial_position>"  # a goal from the first step on
    (folder / "inside.sdf").write_text(
        text.replace("<p_gain>0.8</p_gain>", gains), "utf-8"
    )
    start("gazebo_inside", f"gz sim -s -r {folder}/inside.sdf", **ASIDE)


def table_of(name):
    """Wait for the table of same_steps.py. Return its rows: steps, MuJoCo, Gazebo."""
    return re.findall(r"^ *(\d+)  (\S+)   (\S+) rad$", text_of(name), re.MULTILINE)


def lessons_2_to_4():
    # The world of the exercise in lesson 2. Its motor may push with 5 N·m.
    world = Path(WORLD).read_text("utf-8")
    weak, strong = "<effort>0.2</effort>", "<effort>5</effort>"
    expect(lambda: weak in world, f"{WORLD} holds {weak}", 0)
    (folder / "strong.sdf").write_text(world.replace(weak, strong), "utf-8")
    start("both", f"ros2 launch {HERE}/both.launch.yaml world:={folder}/strong.sdf")
    compare()
    expect(
        lambda: node.count_publishers("/clock") == 1,
        "lesson 3: two simulators run, one of them sends /clock",
    )

    start("controller", CONTROLLER)
    expect(
        lambda: shows("both", 0.3677, 0.1058),
        "lesson 2: controller.py as it is, +0.3677 rad with +0.1058 N·m",
    )
    choose(kd=0.08, gravity=0.2943)
    expect(
        lambda: shows("both", 0.5, 0.1411),
        "lesson 2: with brake and gravity, +0.5000 rad with +0.1411 N·m",
    )
    control(pause=True)
    before = len(asked)
    wait(1)
    control(pause=False)
    let_pass(0.3)
    expect(
        lambda: 0.0 not in asked[before:] and rests_at(0.5),
        "lesson 2: the time limit counts seconds of the bar, a pause changes nothing",
        0,
    )
    choose(goal=0.9)
    expect(
        lambda: shows("both", 0.9, 0.2305),
        "lesson 2: a motor with 5 N·m in the world file reaches the goal 0.9",
    )

    choose(goal=0.5, kp=3.0, kd=0.0, gravity=0.0)
    let_pass(4)
    for topic, who in (("joint_states", "Gazebo"), ("trial/joint_states", "MuJoCo")):
        swing = max(angles(topic)) - min(angles(topic))
        expect(
            lambda swing=swing: swing > 0.05,
            f"lesson 4: kp 3 without a brake shakes on in {who}",
            0,
        )
    stop("trial_simulator", "trial_controller")
    choose(kd=0.08)
    expect(
        lambda: shows("both", 0.4567, 0.1298),
        "lesson 4: kp 3 with brake 0.08 rests at +0.4567 rad",
    )
    choose(kp=5.0, kd=0.1)
    expect(
        lambda: shows("both", 0.4732, 0.1341),
        "lesson 4: kp 5 with brake 0.1 rests at +0.4732 rad",
    )
    stop("controller")
    expect(lambda: angles()[-1] < 0.472, "without the controller the bar falls")
    fall = now()
    wait(0.5)  # until every command has been heard here, too
    expect(
        lambda: 0.48 < fall - seconds_of(commands[-1]) < 0.7,
        "lesson 2: 0.5 s after the last command the motor goes off, the bar falls",
        0,
    )
    expect(lambda: asked[-1] == 0.0 and abs(angles()[-1]) < 0.1, "it comes down")

    command = JointState(name=["pivot"], effort=[0.1])
    timer = node.create_timer(0.1, lambda: command_by_hand.publish(command))
    expect(
        lambda: rests_at(0.346693) and rests_at(0.346693, "mujoco/joint_states"),
        "lesson 3: 0.1 N·m for both bars holds +0.3467 rad in both",
    )

    # End motor.py and then the sender.
    stop_part("both", "motor")
    timer.destroy()
    let_pass(1.5)
    expect(
        lambda: rests_at(0.346693) and abs(angles("mujoco/joint_states")[-1]) < 0.1,
        "lesson 2: without motor.py nobody switches off, the bar of Gazebo stays",
        0,
    )
    stop("both")


def compare():
    # compare.py starts before the simulators are there and must wait for them.
    # With 0.22 N·m the two bars must differ: only the motor of MuJoCo ends at 0.2.
    text = Path(HERE, "compare.py").read_text("utf-8")
    text = text.replace("TORQUE = 0.1 ", "TORQUE = 0.22 ")
    (folder / "compare.py").write_text(text, "utf-8")
    start("compare", f"python3 {folder}/compare.py")
    text = text_of("compare")
    rows = re.findall(r"^(\S+) s   (\S+)   (\S+)   \S+ rad$", text, re.MULTILINE)
    rows = [[float(number) for number in row] for row in rows]
    # On the way a torque may come late, here by 40 steps at most, but never too early.
    fits = rows[:1] == [[0.0, 0.0, 0.0]] and all(
        pushed(torque, 500 * row[0] - 40) < row[i] < pushed(torque, 500 * row[0] + 1)
        for row in rows[1:3]
        for i, torque in ((1, 0.2), (2, 0.22))
    )
    expect(
        lambda: fits,
        "lesson 3: compare.py starts at rest and tells both angles at equal times"
        + ("" if fits else f"\n{text}"),
        0,
    )
    expect_lines(
        "lesson 3: at the end it tells both resting angles and their difference",
        text,
        "5.0 s   +0.7472   +0.8443   +0.0972 rad",
    )


def pushed(torque, steps):
    """Where a hanging bar is after so many steps with this torque, by MuJoCo alone."""
    model = mujoco.MjModel.from_xml_path(MODEL)
    data = mujoco.MjData(model)
    data.joint("pivot").qfrc_applied[0] = torque
    mujoco.mj_step(model, data, nstep=round(steps))
    return data.joint("pivot").qpos[0]


def lesson_5():
    # Write the load into a copy of the model, at the end of the arm.
    model = Path(MODEL).read_text("utf-8").replace("</body>", LOAD + "</body>", 1)
    (folder / "bar.xml").write_text(model, "utf-8")
    start("robot", f"ros2 launch {HERE}/robot.launch.yaml world:={HERE}/robot.sdf")
    expect(
        lambda: shows("robot", 0.4470, 0.1696),
        "lesson 5: the unknown load pulls the bar down to +0.4470 rad",
    )
    gap = 0.5 - round(angles()[-1], 4)
    push = 0.8 * gap
    sideways = 0.2 * math.sin(0.5 - gap)
    kilograms = push / sideways / 9.81
    numbers = f"{gap:.4f} {push:.4f} {sideways:.4f} {kilograms:.4f}"
    expect(
        lambda: numbers == "0.0530 0.0424 0.0865 0.0500",
        f"lesson 5: gap, push, sideways and the load in kg by hand: {numbers}",
        0,
    )
    start("gz_model", "gz model -m bar -l load")
    truth = text_of("gz_model")
    place = re.search(r"- Pose .*\n +\[(\S+) ", truth)
    expect(
        lambda: (
            "Mass (kg): 0.050000" in truth and abs(float(place[1]) + 0.0865) < 0.001
        ),
        "lesson 5: gz model tells 0.05 kg at x=-0.0865 m",
        0,
    )
    stop_part("robot", "controller")
    start("controller", f"{ANSWERS} --ros-args -p file:={folder}/bar.xml")
    expect(
        lambda: shows("robot", 0.5, 0.1881),
        "lesson 5: with the load in the model, +0.5000 rad with +0.1881 N·m",
    )
    # More than once: the next command of the controller may hide a single one.
    ignored = "ignored: a command needs one effort"
    for efforts in ([], [0.0, 0.0]):
        before = said("robot").count(ignored)
        command = JointState(name=["pivot"], position=[0.5], effort=efforts)
        timer = node.create_timer(0.1, lambda c=command: command_by_hand.publish(c))
        expect(
            lambda n=before: said("robot").count(ignored) > n,
            f"lesson 2: motor.py ignores a command with {len(efforts)} torques",
        )
        timer.destroy()
    let_pass(0.3)
    expect(lambda: rests_at(0.5), "the bar stays", 0)
    stop_part("robot", "gazebo")
    text_of("robot")
    print("ok   lesson 2: when Gazebo ends, the launch file ends the rest")
    stop("controller")


def lesson_6():
    start("all", f"ros2 launch {HERE}/robot.launch.yaml model:={folder}/bar.xml")
    expect(
        lambda: shows("all", 0.5657, 0.1578),
        "lesson 5: a load only in the model lifts the bar to +0.5657 rad",
    )
    stop_part("all", "controller")
    start("controller", ANSWERS)
    expect(
        lambda: shows("all", 0.5, 0.1411),
        "lesson 5: model_controller.py as it is, +0.5000 rad with +0.1411 N·m",
    )
    expect(
        lambda: node.count_publishers("/clock") == 1,
        "lesson 6: one program sends /clock",
    )
    # Listen to /tf only now. The places of the last robot must not count.
    frames = Buffer(node=node)
    listener = TransformListener(frames, node)
    expect(
        lambda: tip_at(frames, -0.0959, 0, 0.1745),
        "lesson 6: the tip of the bar is at x=-0.0959 z=0.1745 m",
    )
    listener.unregister()  # it would complain about the clocks below
    choose(goal=0.9)
    expect(
        lambda: shows("all", 0.7472, 0.3222),
        "lesson 2: the motor with 0.2 N·m ends at +0.7472 rad for the goal 0.9",
    )
    choose(goal=0.5)
    start("second", f"{SIMULATOR} -r joint_states:=mujoco/joint_states")
    expect(
        lambda: node.count_publishers("/clock") == 2, "a second program sends /clock"
    )
    times = []
    ears = node.create_subscription(
        Clock, "/clock", lambda m: times.append(Time.from_msg(m.clock)), 1000
    )
    expect(
        lambda: len(times) > 1 and times[-1] < times[-2],
        "lesson 6: simulator.py brings a second /clock, time jumps back",
    )
    node.destroy_subscription(ears)
    stop("second")
    let_pass(1)
    expect(
        lambda: node.count_publishers("/clock") == 1 and rests_at(0.5),
        "lesson 6: with one /clock again the bar rests at +0.5000 rad",
    )

    control(pause=True, reset={"all": True})
    for number, (angle, torque) in enumerate(steps_of_mujoco()):
        if number > 0:
            control(pause=True, multi_step=10)
        # The world stands still and repeats its state until the answer has arrived.
        expect(
            lambda n=number, a=angle, t=torque: (
                angles()
                and round(now() * 1000) == 20 * n
                and math.dist((angles()[-1], asked[-1]), (a, t)) < 1e-9
            ),
            f"after {number} times ten steps {angle:+.4f} rad, asked {torque:+.4f} N·m",
        )
        wait(0.1)  # until Gazebo has the torque, too
    print("ok   lesson 6: eight times ten typed steps, equal to MuJoCo in nine digits")
    expect(
        lambda: "t=0.16 s  angle=+0.3387 rad  asked=+0.0698 N·m" in said("all"),
        "lesson 6: terminal 1 goes on telling the angle while the world stands still",
    )
    control(pause=False)  # a world at rest repeats its state without a break
    stop("all", "controller")


def tip_at(frames, *place):
    """Does /tf put the end of the bar at this place?"""
    try:
        tip = frames.lookup_transform("base", "tip", Time()).transform.translation
    except TransformException:
        return False
    return math.dist((tip.x, tip.y, tip.z), place) < 0.0001


def steps_of_mujoco():
    """Angle and torque after 0 to 8 times ten steps, with MuJoCo alone."""
    model = mujoco.MjModel.from_xml_path(MODEL)
    data = mujoco.MjData(model)
    pivot = data.joint("pivot")
    rows = []
    for _ in range(9):
        mujoco.mj_forward(model, data)
        angle = pivot.qpos[0]
        torque = 0.8 * (0.5 - angle) - 0.08 * pivot.qvel[0] + pivot.qfrc_bias[0]
        rows.append((angle, torque))
        data.actuator("drive").ctrl[0] = torque
        mujoco.mj_step(model, data, nstep=10)
    expected = "0.0000 0.0105 0.0386 0.0818 0.1355 0.1926 0.2472 0.2963 0.3387"
    found = " ".join(f"{angle:.4f}" for angle, _ in rows)
    expect(lambda: found == expected, f"MuJoCo makes these steps: {found}", 0)
    return rows


def lesson_7():
    # Start everything but the window, which needs RViz2 and a screen: here with
    # other_bar.sdf, aside with bar.sdf and the push that the lesson types.
    launch = yaml.safe_load(Path(HERE, "both_bars.launch.yaml").read_text("utf-8"))
    rviz = launch["launch"].pop(0)["node"]
    (folder / "bars.launch.yaml").write_text(yaml.safe_dump(launch), "utf-8")
    start("bars", f"ros2 launch {folder}/bars.launch.yaml world:={HERE}/other_bar.sdf")
    start("same_bars", f"ros2 launch {folder}/bars.launch.yaml", **ASIDE)
    push = "/joint_command sensor_msgs/msg/JointState '{name: [pivot], effort: [0.1]}'"
    start("same_push", f"ros2 topic pub --rate 10 --print 0 {push}", **ASIDE)

    # The settings of the window are only read.
    window = yaml.safe_load(Path(HERE, "both_bars.rviz").read_text("utf-8"))
    window = window["Visualization Manager"]
    shown = {one["Name"]: one for one in window["Displays"]}
    solid, see_through = shown["Gazebo"], shown["MuJoCo"]
    expect(
        lambda: (
            rviz["args"] == f"-d {HERE}/both_bars.rviz"
            and window["Global Options"]["Fixed Frame"] == "base"
            and window["Views"]["Saved"][0]["Name"] == "Start view"
            and all(one["Value"] is True for one in shown.values())
            and not {"Alpha", "TF Prefix"} & set(solid)
            and 0.2 < see_through["Alpha"] < 0.6
            and "TF Prefix" in see_through
        ),
        "lesson 7: both_bars.rviz shows a solid bar and a see-through one",
        0,
    )
    slow_motion(shown["Slow motion"]["Topic"]["Value"])

    # RViz2 puts a slash between the prefix and the name of a part.
    tip = see_through["TF Prefix"] + "/tip"
    for name, frame in (("same_solid", "tip"), ("same_see_through", tip)):
        start(name, f"ros2 run tf2_ros tf2_echo base {frame} -p 4", **ASIDE)
    command = JointState(name=["pivot"], effort=[0.1])
    timer = node.create_timer(0.1, lambda: command_by_hand.publish(command))
    frames = Buffer()
    listener = TransformListener(frames, node)
    expect(
        lambda: (
            rests_at(0.257684)
            and rests_at(0.346693, "mujoco/joint_states")
            and tip_at(frames, -0.0510, 0, 0.1566)
            and abs(gap_between(frames, "tip", tip) - 17.8) < 0.05
            and all(
                node.count_publishers(one["Description Topic"]["Value"]) == 1
                for one in (solid, see_through)
            )
        ),
        "lesson 7: 0.1 N·m, the tip of other_bar.sdf rests 17.8 mm beside MuJoCo's",
    )
    timer.destroy()
    listener.unregister()
    place = "- Translation: [-0.0680, 0.0000, 0.1619]"
    expect(
        lambda: place in said("same_solid") and place in said("same_see_through"),
        "lesson 7: 0.1 N·m, with bar.sdf both tips rest at x=-0.0680 z=0.1619 m",
    )
    stop("bars", "same_bars", "same_push", "same_solid", "same_see_through")


def gap_between(frames, *names):
    """Distance of two frames in mm. Each is measured from base in its own time."""
    places = []
    for name in names:
        try:
            place = frames.lookup_transform("base", name, Time()).transform.translation
        except TransformException:
            return math.nan
        places.append((place.x, place.y, place.z))
    return 1000 * math.dist(*places)


def bar_of_mujoco():
    """Height of the hinge and length of the bar in m."""
    model = mujoco.MjModel.from_xml_path(MODEL)
    height, tip = model.body("arm").pos[2], model.site("tip").pos[2]
    return round(float(height), 6), round(float(-tip), 6)


def slow_motion(topic):
    """Play both simulators for slow_motion.py and look at the bars that it draws."""
    mujoco = node.create_publisher(JointState, "slow/mujoco", 100)
    gazebo = node.create_publisher(JointState, "slow/gazebo", 100)
    told = {mujoco: 0, gazebo: 500}  # states so far, one for every 0.02 s
    pushes, drawn, sizes = [], [], set()

    def listen():
        """Hear the torque as one simulator does. The program waits for two."""
        return node.create_subscription(JointState, "slow/command", pushes.append, 100)

    listen()
    motor = listen()

    def tell(bar, angle):
        told[bar] += 1
        state = JointState(name=["pivot"], position=[angle])
        state.header.stamp = Time(nanoseconds=20_000_000 * told[bar]).to_msg()
        bar.publish(state)

    def look(picture):
        bars = {bar.ns: bar for bar in picture.markers}
        for name in ("MuJoCo", "Gazebo"):
            hinge, tip = bars[name].points
            angle = math.atan2(hinge.x - tip.x, hinge.z - tip.z)
            drawn.append((name, angle, bars[name].color.a))
            length = math.dist((hinge.x, hinge.z), (tip.x, tip.z))
            sizes.add((round(hinge.z, 6), round(length, 6)))

    node.create_subscription(MarkerArray, topic, look, 100)

    # Five times as fast as for the eye, and the difference nine times as large.
    text = Path(HERE, "slow_motion.py").read_text("utf-8")
    text = text.replace("SLOW = 10 ", "SLOW = 2 ")
    text = text.replace("MAGNIFY = 1 ", "MAGNIFY = 9 ")
    (folder / "slow_motion.py").write_text(text, "utf-8")
    names = "-r mujoco/joint_states:=slow/mujoco -r joint_states:=slow/gazebo"
    names += " -r joint_command:=slow/command"

    def listeners():
        return [bar.get_subscription_count() for bar in told]

    def begin():
        """Start the program and hang still until its push comes."""
        expect(lambda: listeners() == [0, 0], "nobody hears the bars yet")
        pushes.clear()
        start("slow_motion", f"python3 {folder}/slow_motion.py --ros-args {names}")
        expect(lambda: listeners() == [1, 1], "slow_motion.py hears both bars")
        # 50 states are enough. Then one state every second, until the push comes.
        for _ in range(50):
            tell(mujoco, 0.0)
            tell(gazebo, 0.0)
        timer = node.create_timer(1.0, lambda: tell(gazebo, 0.0))
        expect(lambda: pushes, "slow_motion.py pushes")
        timer.destroy()

    # Gazebo tells one state while MuJoCo tells ten.
    def ten_to_one():
        tell(mujoco, 0.0)
        if told[mujoco] % 10 == 0:
            tell(gazebo, 0.0)

    behind = "a simulator has ended or is far behind, start all again"
    for go_on, what in (
        (lambda: None, "both bars fall silent"),
        (ten_to_one, "a bar is ten times slower"),
    ):
        begin()
        timer = node.create_timer(0.02, go_on)
        promise = f"lesson 7: slow_motion.py stops pushing when {what}"
        expect(lambda: behind in said("slow_motion"), promise, 15)
        timer.destroy()
        text_of("slow_motion")

    # The motor of one bar ends. But both bars go on telling their states.
    begin()
    node.destroy_subscription(motor)
    timer = node.create_timer(0.02, lambda: (tell(mujoco, 0.0), tell(gazebo, 0.0)))
    promise = "lesson 7: slow_motion.py stops when a motor ends"
    expect(lambda: behind in said("slow_motion"), promise, 15)
    timer.destroy()
    text_of("slow_motion")
    listen()

    # Behind state 4 one state gets lost, or the same time comes once more.
    uneven = "a state is missing or came twice, start all again"
    for bar, jump, what in (
        (gazebo, 1, "a lost state"),
        (mujoco, -1, "a state that came twice"),
    ):
        begin()
        for number in range(1, 53):
            told[bar] += jump if number == 5 else 0
            tell(mujoco, 0.0)
            tell(gazebo, 0.0)
        promise = f"lesson 7: slow_motion.py notices {what}"
        expect(lambda: uneven in said("slow_motion"), promise, 10)
        text_of("slow_motion")

    # State n after the push is n mrad for the bar of MuJoCo and 2n mrad for Gazebo's.
    # Gazebo is slower here. So the push goes on after the last state of MuJoCo.
    begin()
    for number in range(1, 51):
        tell(mujoco, number / 1000)
    expect(lambda: len(pushes) > 2 * 52, "slow_motion.py waits for the slower bar")
    for number in range(1, 51):
        tell(gazebo, number / 500)
    # So the bars of one picture stand at n mrad and at n + 9 * (2n - n) = 10n mrad.
    expect(
        lambda: {round(1000 * angle) for _, angle, _ in drawn[::2]} == set(range(51)),
        "slow_motion.py draws all states from 0 to 50",
    )
    pairs = list(zip(drawn[::2], drawn[1::2], strict=True))
    expect(
        lambda: (
            all(abs(b[1] - 10 * a[1]) < 1e-9 for a, b in pairs)
            and all(0.2 < a[2] < 0.6 and b[2] == 1 for a, b in pairs)
        ),
        "lesson 7: slow_motion.py draws angles of equal times, their gap enlarged",
        0,
    )
    expect(
        lambda: sizes == {bar_of_mujoco()},
        "slow_motion.py draws the bars as long and as high as in bar_motor.xml",
        0,
    )
    line = "difference up to 0.0500 rad, 10.0 mm at the tip"
    expect(lambda: line in said("slow_motion"), "it tells the largest difference")
    stop("slow_motion")


def main():
    # Ctrl+C or a closed terminal ends the test at its next look, never in between.
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: interrupted.append(True))
    os.environ.update(ROS_LOG_DIR=str(folder), PYTHONUNBUFFERED="1")
    for topic in ("joint_states", "mujoco/joint_states", "trial/joint_states"):
        hear(topic)
    node.create_subscription(JointState, "joint_command", commands.append, 100)
    node.create_subscription(Float64, "torque", lambda m: asked.append(m.data), 100)
    problem = None
    try:
        files()
        start_trials()
        lesson_1()
        trials()
        lessons_2_to_4()
        lesson_5()
        lesson_6()
        lesson_7()
    except SystemExit as end:
        problem = end
        for name in [] if interrupted else running:
            print(f"---- {name} printed\n{said(name)[-6000:]}")
    finally:
        stop(*running)
        shutil.rmtree(folder, ignore_errors=True)
    print(problem or "PASS together", flush=True)
    # Leave at once. Python would tidy up and send a last message to programs that are
    # gone, see expect().
    os._exit(1 if problem else 0)


if __name__ == "__main__":
    main()
