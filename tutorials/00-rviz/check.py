"""Test the files and the programs of the RViz2 lessons without a window.

    bash tutorials/00-rviz/run.sh --check

This reads the messages, the settings files and the pages, starts the programs of the
lessons in ROS domains of their own and listens in the place of RViz2, on the topics
that the settings files name. What arrives must have the numbers of the lessons.
Whether RViz2 draws it is not tested. What the programs print goes to files and appears
only when a promise is broken.
"""

import base64
import faulthandler
import math
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import traceback
from operator import attrgetter
from pathlib import Path

import mujoco
import numpy as np
import rclpy
import yaml
from ament_index_python.packages import get_package_prefix
from geometry_msgs.msg import Point, PointStamped
from rclpy.event_handler import SubscriptionEventCallbacks
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor
from rclpy.parameter import Parameter
from rclpy.parameter_client import AsyncParameterClient
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from rosidl_runtime_py import set_message_fields
from sensor_msgs.msg import CameraInfo, Image, JointState, PointCloud2
from sensor_msgs_py.point_cloud2 import read_points_numpy
from std_msgs.msg import Header, String
from tf2_ros import Buffer, TransformException, TransformListener
from visualization_msgs.msg import Marker, MarkerArray

HERE = "tutorials/00-rviz"
URDF = Path("tutorials/07-rviz/pendulum.urdf").read_text("utf-8").strip()
WEIGHT = 0.3 * 9.81 * 0.1  # N·m, holds the bar level: mass, gravity, distance
SWING = 0.5126  # rad to each side for 0.14 N·m and 4 s, by MuJoCo alone
CAMERAS = ("front", "top")
PATIENCE = 60  # s of real time for one promise on a busy computer

# Colours on the photographs. Another graphics card may draw them a little differently.
RED, BLUE, ARM, WOOD = [213, 40, 27], [40, 94, 227], [38, 95, 171], [196, 164, 128]
TINT = 20

# What the settings files hold, written like the rows of the panels. RViz2 passes over a
# name that it does not know in silence, so every row is compared.
# Displays: how wide the names are, and which rows are unfolded at the start.
# Views: how far away the eye is, where it looks (x, y, z), the size of the disc there
# if it is given, pitch and yaw.
WINDOWS = yaml.safe_load("""
first: &first
  Window: 1200 x 700
  Displays: 0.42, /Global Options1, /Status1
  Views: Start view, 3.2, 0, 0, 0.4, 0.26, 4.8
  Tools: MoveCamera, Interact, FocusCamera, Measure
  Fixed Frame: map
  Grid: true
  Grid > Cell Size: 0.1
  Grid > Plane Cell Count: 20
ball:
  <<: *first
  Marker: true
  Marker > Topic: /ball
riddle:
  <<: *first
  Marker: true
  Marker > Topic: /bal
empty: &empty
  Window: 1200 x 700
  Displays: 0.42, /Global Options1
  Views: Start view, 0.95, 0, 0, 0.14, 0.02, 0.23, 5.05
  Tools: MoveCamera, Interact, FocusCamera, Measure, PublishPoint
  Fixed Frame: base
  Grid: true
  Grid > Cell Size: 0.05
  Grid > Plane Cell Count: 12
  Grid > Reference Frame: base
bar: &bar
  <<: *empty
  RobotModel: true
  RobotModel > Description Topic: /robot_description
  TF: false
  TF > Show Names: true
  TF > Show Arrows: false
  TF > Marker Scale: 0.25
goal:
  <<: *empty
  Bar (RobotModel): true
  Bar (RobotModel) > Description Topic: /robot_description
  Goal bar (RobotModel): true
  Goal bar (RobotModel) > Description Topic: /robot_description
  Goal bar (RobotModel) > TF Prefix: goal
  Goal bar (RobotModel) > Alpha: 0.5
  Board (Marker): true
  Board (Marker) > Topic: /board
  TF: false
  TF > Show Names: true
  TF > Show Arrows: false
  TF > Marker Scale: 0.25
camera: &camera
  <<: *bar
  Displays: "0.42"
  Views: Start view, 2.8, 0.1, -0.35, 0.5, 0.03, 0.3, 5.5
  Tools: MoveCamera, Interact, FocusCamera, Measure
  Grid > Cell Size: 0.1
  Grid > Plane Cell Count: 10
  Grid > Color: 255; 255; 255
  TF: true
  TF > Marker Scale: 0.5
points:
  <<: *camera
  Views: Start view, 0.95, 0, -0.1, 0.08, 0.02, 0.45, 5.4
  Tools: MoveCamera, Interact, FocusCamera, Measure, PublishPoint
  TF: false
  TF > Marker Scale: 0.25
  PointCloud2: true
  PointCloud2 > Topic: /camera/front/points
  PointCloud2 > Style: Flat Squares
  PointCloud2 > Size (m): 0.005
  PointCloud2 > Color Transformer: AxisColor
  PointCloud2 > Axis: Z
  PointCloud2 > Autocompute Value Bounds: false
  PointCloud2 > Autocompute Value Bounds > Min Value: 0
  PointCloud2 > Autocompute Value Bounds > Max Value: 0.05
""")

# The block of the window in goal.launch.yaml, word for word. It needs RViz2 and a
# screen, so this test starts a copy without it.
WINDOW = """\
  # The window with its settings file. Without RViz2, launch stops here.
  - node:
      pkg: rviz2
      exec: rviz2
      args: -d tutorials/00-rviz/goal.rviz
      param:
        - name: use_sim_time
          value: true

"""
# The end of the block of goal.py, and what the exercise of lesson 7 adds below it.
GOAL = """\
      cmd: python3 tutorials/00-rviz/goal.py
      output: screen
"""
DRAWING = """
  # Draws the way of the tip, the torque and its number.
  - executable:
      name: drawing
      cmd: python3 tutorials/00-rviz/drawing.py
      output: screen
"""

# What Python raises when a file lacks a part that is read here.
PROBLEMS = (AssertionError, AttributeError, LookupError, OSError, TypeError, ValueError)
PROBLEMS += (yaml.YAMLError,)

# Ctrl+C or a closed terminal ends the test at its next look, never in between.
interrupted = []
for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
    signal.signal(number, lambda *_: interrupted.append(True))

running = {}  # name: program
folder = Path(tempfile.mkdtemp())
os.environ.update(ROS_LOG_DIR=str(folder), TMPDIR=str(folder), PYTHONUNBUFFERED="1")


# ---- The programs of the lessons


class Domain:
    """A ROS domain of its own, so that no two bars meet, with a listener in it."""

    def __init__(self, number):
        # Never 42, where programs of the reader may still run in another terminal.
        self.number = 50 + os.getpid() % 16 * 3 + number
        self.context = rclpy.Context()
        rclpy.init(context=self.context, domain_id=self.number)
        self.node = rclpy.create_node(
            "check", context=self.context, enable_rosout=False
        )
        self.frames = Buffer()
        self.listener = TransformListener(self.frames, self.node)
        self.clients = {}
        self.thread = threading.Thread(target=self.spin, daemon=True)
        self.thread.start()

    def spin(self):
        executor = SingleThreadedExecutor(context=self.context)
        executor.add_node(self.node)
        try:
            executor.spin()
        except ExternalShutdownException:
            self.node.destroy_node()

    def close(self):
        """Say goodbye, so that nothing stays behind in the shared memory."""
        self.context.shutdown()
        self.thread.join(5)

    def start(self, name, command):
        """Type a command of the lessons in a terminal of its own."""
        words = shlex.split(command)
        if words[:2] == ["ros2", "run"]:
            # ros2 run looks for a program and starts it. This does the same faster.
            package, program = words[2:4]
            words[:4] = [f"{get_package_prefix(package)}/lib/{package}/{program}"]
        # setpriv: the program gets Ctrl+C from the system if this test dies before it.
        with open(folder / f"{name}.txt", "w", encoding="utf-8") as file:
            running[name] = subprocess.Popen(
                ["setpriv", "--pdeathsig", "INT", *words],
                stdin=subprocess.DEVNULL,
                stdout=file,
                stderr=subprocess.STDOUT,
                env={**os.environ, "ROS_DOMAIN_ID": str(self.number)},
                start_new_session=True,
            )

    def hear(self, kind, topic, keep=1, qos=None, **more):
        """Listen to a topic. The list that comes back holds the newest messages."""
        heard = []

        def record(message):
            heard.append(message)
            del heard[:-keep]

        self.node.create_subscription(kind, topic, record, qos or keep, **more)
        return heard

    def frame(self, name, measured_from="base"):
        """Return how a frame is turned and where it lies, as RViz2 asks for it."""
        found = self.frames.lookup_transform(measured_from, name, Time()).transform
        turn, place = found.rotation, found.translation
        matrix = np.zeros(9)
        mujoco.mju_quat2Mat(matrix, [turn.w, turn.x, turn.y, turn.z])
        return matrix.reshape(3, 3), np.array([place.x, place.y, place.z])

    def parents(self):
        """Return for every frame the one from which it is measured."""
        frames = yaml.safe_load(self.frames.all_frames_as_yaml()) or {}
        return {name: frame["parent"] for name, frame in frames.items()}

    def choose(self, program, name, value):
        """Do what ros2 param set does. Ask again when no answer comes."""
        if program not in self.clients:
            self.clients[program] = AsyncParameterClient(self.node, program)
        client = self.clients[program]
        wait(f"/{program} can be asked", client.services_are_ready)
        answers = {}  # when it was asked: the answer

        def taken():
            now = time.monotonic()
            if not answers or now > max(answers) + 5:
                answers[now] = client.set_parameters([Parameter(name, value=value)])
            done = [answer for answer in answers.values() if answer.done()]
            return done[0].result().results[0].successful

        wait(f"/{program} takes {name}", taken)


def said(name):
    return (folder / f"{name}.txt").read_text("utf-8")


def has_died(name):
    """Say whether a program has ended with an error, or one of a launch file."""
    launches = "launch" in running[name].args
    return running[name].poll() or (launches and "process has died" in said(name))


def is_left(program):
    """Say whether a program is still there, or one that it has started."""
    program.poll()
    try:
        os.killpg(program.pid, 0)
    except ProcessLookupError:
        return False
    return True


def stop_all():
    """Press Ctrl+C for all programs and wait until none is left."""
    programs = running.values()
    for _ in range(4):
        # launch hands it on to its programs. While it starts it may miss it, so again.
        for program in filter(is_left, programs):
            program.send_signal(signal.SIGINT)
        limit = time.monotonic() + 4
        while any(map(is_left, programs)) and time.monotonic() < limit:
            time.sleep(0.05)
    for program in filter(is_left, programs):
        os.killpg(program.pid, signal.SIGKILL)


def replaced(text, old, new, name):
    """Change a text as the reader does. The old words must stand there once."""
    if text.count(old) != 1:
        raise SystemExit(f"FAIL {name} has {text.count(old)} times: {old.strip()}")
    return text.replace(old, new)


def read(name, *changes):
    text = Path(HERE, name).read_text("utf-8")
    for old, new in changes:
        text = replaced(text, old, new, name)
    return text


def save(name, text):
    (folder / name).write_text(text, "utf-8")
    return folder / name


# ---- The promises


def same(promise, found, wanted, slack=0):
    """Compare what does not change any more."""
    if not fits(found, wanted, slack):
        raise broken(promise, found, wanted)
    go_on(promise)


def wait(promise, look, wanted=True, slack=0):
    """Look until a promise is kept. It must be one that lasts: we may come late."""
    limit = time.monotonic() + PATIENCE
    while True:
        try:
            found = look()
            kept = fits(found, wanted, slack)
        except (LookupError, TransformException) as problem:
            found, kept = f"nothing, {problem}", False
        if kept or interrupted:
            break
        dead = list(filter(has_died, running))
        if dead or time.monotonic() > limit:
            for name in dead or running:
                print(f"---- {name} printed\n{said(name)[-3000 if dead else -600 :]}")
            raise broken(promise, found, wanted)
        time.sleep(0.02)
    go_on(promise)


def go_on(promise):
    if interrupted:
        raise SystemExit("Stopped before the end.")
    if promise.startswith("lesson"):
        print("ok  ", promise)


def fits(found, wanted, slack):
    if slack == 0:
        return found == wanted
    return np.shape(found) == np.shape(wanted) and np.allclose(
        found, wanted, rtol=0, atol=slack
    )


def broken(promise, found, wanted):
    if isinstance(found, dict):  # show only the rows that differ
        rows = [row for row in wanted | found if found.get(row) != wanted.get(row)]
        found = {row: found.get(row) for row in rows}
        wanted = {row: wanted.get(row) for row in rows}
    return SystemExit(f"found  {found}\nwanted {wanted}\nFAIL {promise}")


# ---- The files


def settings_files():
    files = {
        file.stem: yaml.safe_load(file.read_text("utf-8"))
        for file in sorted(Path(HERE).glob("*.rviz"))
    }
    found = {}
    for file, settings in files.items():
        manager, window = settings["Visualization Manager"], settings["Window Geometry"]
        left, right = settings["Panels"]
        tree, view = left["Property Tree Widget"], manager["Views"]["Current"]
        rows = {
            "Window": f"{window['Width']} x {window['Height']}",
            left["Name"]: listed(tree["Splitter Ratio"], *tree.get("Expanded", [])),
            right["Name"]: listed(view["Name"], *as_rows(view, "").values()),
            "Tools": listed(*map(kind, manager["Tools"])),
            "Fixed Frame": manager["Global Options"]["Fixed Frame"],
        }
        for thing in manager["Displays"]:
            name = thing.get("Name", "no name")
            title = name if name == kind(thing) else f"{name} ({kind(thing)})"
            rows |= as_rows(thing, title)
        found |= {f"{file}.rviz: {row}": value for row, value in rows.items()}
    wanted = {
        f"{file}.rviz: {row}": value
        for file, rows in WINDOWS.items()
        for row, value in rows.items()
    }
    same("lessons 1 to 10: the settings files hold what the lessons say", found, wanted)
    for file, settings in files.items():
        views = settings["Visualization Manager"]["Views"]
        same(
            f"{file}.rviz leads back to its first view, its window is like the others",
            [views["Saved"], kind(views["Current"]), settings["Window Geometry"]],
            [[views["Current"]], "Orbit", files["first"]["Window Geometry"]],
        )
    same(
        "lessons 1 to 10: ros.sh lets RViz2 draw through X11, also in WSL 2",
        os.environ.get("QT_QPA_PLATFORM"),
        "xcb",
    )


def kind(thing):
    return thing["Class"].removeprefix("rviz_default_plugins/")


def listed(*values):
    return ", ".join(map(str, values))


def as_rows(settings, title):
    """Write the settings of a display like its rows in the panel."""
    rows = {}
    for name, value in sorted(settings.items()):
        if isinstance(value, dict):
            rows |= as_rows(value, f"{title} > {name}")
        elif name == "Value":
            rows[title] = value
        elif name not in ("Class", "Name"):
            rows[f"{title} > {name}"] = value
    return rows


def messages():
    text = read("ball.yaml")
    same(
        "lesson 2: ball.yaml is an orange ball, 1 m high, 0.2 m wide", made(text), BALL
    )
    *lines, size, color = text.splitlines()
    same(
        "lesson 2: without the lines scale and color it has no size and no colour",
        [size[:6], color[:6], made("\n".join(lines))],
        ["scale:", "color:", [*BALL[:6], *[0] * 7]],
    )
    riddle = read("riddle.yaml", ("mpa", "map"))
    window = yaml.safe_load(read("riddle.rviz", ("/bal", "/ball")))
    same(
        "lesson 2: the riddle is the ball with three faults: /bal, mpa and 200.0",
        [riddle.count("200.0"), made(riddle.replace("200.0", "0.2"))]
        + [window == yaml.safe_load(read("ball.rviz"))],
        [3, BALL, True],
    )
    # The reader's copy: smaller, below tip, and one line more.
    copy = read("ball.yaml", ("frame_id: map", "frame_id: tip"), ("z: 1.0", "z: -0.05"))
    copy = copy.replace("0.2", "0.04") + "frame_locked: true\n"
    same(
        "lesson 3: the copy with frame_locked is a ball of 4 cm, 5 cm below tip",
        made(copy),
        [0, "tip", Marker.SPHERE, 0, 0, -0.05, 0.04, 0.04, 0.04, *BALL[-4:]],
    )


def made(text):
    """Make a Marker of a file as ros2 topic pub does it."""
    marker = Marker()
    fields = yaml.safe_load(text)
    set_message_fields(marker, fields, expand_header_auto=True, expand_time_now=True)
    return looks(marker)


def looks(marker):
    """Return time, frame and shape of a marker, then its place, size and colour."""
    place, size, color = marker.pose.position, marker.scale, marker.color
    numbers = [place.x, place.y, place.z, size.x, size.y, size.z]
    numbers += [color.r, color.g, color.b, color.a]
    numbers = [round(number, 4) for number in numbers]
    return [seconds(marker), marker.header.frame_id, marker.type, *numbers]


def seconds(heard):
    return Time.from_msg(heard.header.stamp).nanoseconds / 1e9


def table_and_pages(model, data):
    same(
        "lesson 8: a red block on the right, 6 x 4 x 4 cm, a blue one on the left, "
        "5 x 5 x 3 cm, on a table at height 0",
        [
            [*block.pos, *block.size, *block.rgba]
            for block in (model.geom("red"), model.geom("blue"))
        ]
        + [[*model.geom("table").pos, *[0] * 7]],
        [
            [0.15, -0.15, 0.02, 0.03, 0.02, 0.02, 0.8, 0.15, 0.1, 1],
            [-0.15, -0.15, 0.015, 0.025, 0.025, 0.015, 0.15, 0.35, 0.85, 1],
            [0] * 10,
        ],
        1e-6,
    )
    page = read("pixel.html")
    block = r'name: "(\w+)", from: ([-\d.]+), to: ([-\d.]+), height: ([\w.]+)'
    same(
        "lesson 10: pixel.html knows camera top and both blocks",
        re.findall(block, page)
        + [constant(page, name) for name in ("RED", "CAMERA", "FOCAL", "MIDDLE")],
        [("red", "0.12", "0.18", "RED"), ("blue", "-0.175", "-0.125", "0.03")]
        + [0.04, 0.8, 120, 79.5],
    )
    # MuJoCo unpacks the photograph of the page, as if it were a wallpaper.
    code = re.search(r'data:image/png;base64,([^"]+)"', page)[1]
    wall = '<mujoco><asset><texture type="2d" file="p.png"/></asset></mujoco>'
    shown = mujoco.MjModel.from_xml_string(wall, {"p.png": base64.b64decode(code)})
    shown = shown.tex_data.reshape(120, 160, 3).astype(int)
    with mujoco.Renderer(model, 120, 160) as renderer:
        renderer.update_scene(data, "top")
        gap = np.abs(renderer.render() - shown).max(axis=2)
    alike = gap < 8  # a light and a dark tile differ by 14
    same(
        "lesson 10: the photograph in pixel.html is one of desk.xml",
        [np.mean(alike) > 0.98, *alike[83, [56, 80, 103]]],
        [True] * 4,
    )
    page = read("frames.html")
    same(
        "lesson 3: frames.html has the bar of pendulum.urdf and the swing of swing.py",
        [constant(page, name) for name in ("HINGE", "LENGTH", "SWING", "PERIOD")],
        [0.35, 0.2, SWING, 4],
        0.001,
    )


def constant(page, name):
    return float(re.search(rf"\b{name} = ([-\d.]+)", page)[1])


# ---- Lessons 1, 2, 4 and row.py. Nothing moves by itself here


def start_point():
    pub = "ros2 topic pub --once /place geometry_msgs/msg/PointStamped"
    quiet.start("point", f"{pub} '{{header: {{frame_id: map}}, point: {{z: 1.0}}}}'")


def start_quiet():
    start_point()
    ball = f"visualization_msgs/msg/Marker {shlex.quote(read('ball.yaml'))}"
    quiet.start("ball", f"ros2 topic pub --rate 5 --print 0 /ball {ball}")
    robot = "ros2 run robot_state_publisher robot_state_publisher --ros-args -p"
    quiet.start("robot", f"{robot} robot_description:={shlex.quote(URDF)}")
    together = read("row.py", ("TOGETHER = False ", "TOGETHER = True "))
    quiet.start("row", f"python3 {HERE}/row.py")
    quiet.start("row_together", f"python3 {save('row_together.py', together)}")
    quiet.start("depth", f"python3 {HERE}/depth.py")


def lessons_1_and_2():
    waiting = "Waiting for at least 1 matching subscription(s)..."
    wait("ros2 topic pub waits", lambda: waiting in said("point"))
    points = quiet.hear(PointStamped, "place")
    # The program ends 0.1 s after its only message. A busy computer can lose it. Then
    # send it once more.
    for _ in range(2):
        wait("ros2 topic pub ends", lambda: running["point"].poll(), 0)
        time.sleep(0.5)
        if not points:
            start_point()
    wait(
        "lesson 1: ros2 topic pub --once waits for a listener, sends a point and ends",
        lambda: [points[0].header.frame_id, points[0].point.z, running["point"].poll()],
        ["map", 1, 0],
    )
    balls = quiet.hear(Marker, WINDOWS["ball"]["Marker > Topic"])
    wait(
        "lesson 2: ros2 topic pub --rate 5 --print 0 sends ball.yaml in silence",
        lambda: [*looks(balls[0]), "publishing" in said("ball")],
        [*BALL, False],
    )


def lesson_4():
    kept = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
    topic = WINDOWS["bar"]["RobotModel > Description Topic"]
    shapes = quiet.hear(String, topic, qos=kept)
    wait(
        "lesson 4: without an angle only tip has a place, below arm. base has none",
        lambda: [shapes[0].data.split(), quiet.parents()],
        [URDF.split(), {"tip": "arm"}],
    )
    angles = quiet.node.create_publisher(JointState, "joint_states", 1)

    def turn():
        now = Header(stamp=quiet.node.get_clock().now().to_msg())
        angles.publish(JointState(header=now, name=["pivot"], position=[0.5]))

    quiet.node.create_timer(0.1, turn)
    tip_is("lesson 4: with an angle of 0.5 rad", -0.0959, 0.1745)
    urdf = replaced(URDF, "0.02 0.02 0.2", "0.02 0.02 0.3", "pendulum.urdf")
    urdf = replaced(urdf, 'xyz="0 0 -0.1"', 'xyz="0 0 -0.15"', "pendulum.urdf")
    quiet.choose("robot_state_publisher", "robot_description", urdf)
    wait("the longer box is told", lambda: shapes[0].data, urdf)
    tip_is("lesson 4: a longer box by ros2 param set changes nothing,", -0.0959, 0.1745)
    urdf = replaced(urdf, 'xyz="0 0 -0.2"', 'xyz="0 0 -0.3"', "pendulum.urdf")
    quiet.choose("robot_state_publisher", "robot_description", urdf)
    tip_is("lesson 4: a lower joint by ros2 param set does,", -0.1438, 0.0867)


def tip_is(promise, x, z):
    where = f"{promise} tip is at x={x} z={z} m"
    wait(where, lambda: quiet.frame("tip")[1], [x, 0, z], 0.0001)


def row_of_balls():
    # Each has a number of its own. Of two with the same one RViz2 draws only the last.
    balls = [
        [number, 0, "base", Marker.SPHERE, round(0.04 * number - 0.22, 2), 0, 0.1]
        + [0.03, 0.03, 0.03, 1, 0.45, 0, 1]
        for number in range(12)
    ]
    wait(
        "lesson 5: row.py sends twelve balls, one by one or together",
        lambda: sorted(
            [[ball.id, *looks(ball)] for ball in row.markers] for row in rows_of_balls
        ),
        sorted([balls, *([ball] for ball in balls)]),
    )


# ---- Lesson 3: the bar that swings


def start_swing():
    swing.start("swing", f"ros2 launch {HERE}/swing.launch.yaml")
    world = "ros2 run tf2_ros static_transform_publisher --x 0.2"
    swing.start("world", f"{world} --frame-id world --child-frame-id base")
    swing.node.create_subscription(JointState, "joint_states", record_swing, 100)


def record_swing(state):
    try:
        x = swing.frame("tip", measured_from="world")[1][0]
    except TransformException:
        return
    swings.append((state.position[0], x, seconds(state)))
    del swings[:-201]  # 4 s


def lesson_3():
    def ends():
        angles, places, times = np.array(swings).T
        half = abs(times[angles.argmax()] - times[angles.argmin()])
        return [angles.min(), angles.max(), places.min(), places.max(), half / 20]

    wait(
        "lesson 3: swing.launch.yaml, 0.51 rad to each side, 2 s from end to end. "
        "Measured from world x of tip goes from 0.10 to 0.30 m",
        ends,
        [-SWING, SWING, 0.1019, 0.2981, 2 / 20],
        0.006,
    )


# ---- Lessons 5 to 10: the bar, its goal bar and the cameras


def start_bar():
    launch = read("goal.launch.yaml", (WINDOW, ""), (GOAL, GOAL + DRAWING))
    # Keep 4 s of the way instead of 20, so that the end of the list comes sooner.
    drawing = save("drawing.py", read("drawing.py", ("MOST = 1000 ", "MOST = 200 ")))
    launch = launch.replace(f"{HERE}/drawing.py", str(drawing))
    bar.start("goal", f"ros2 launch {save('goal.launch.yaml', launch)}")
    bar.start("arrow", f"python3 {HERE}/arrow.py")
    # The camera programs as they are, and as the exercises want them.
    top = 'CAMERA = "front"', 'CAMERA = "top"'
    only_once = "SEND_AGAIN = True ", "SEND_AGAIN = False "
    camera = save("camera.py", read("camera.py", top, only_once))
    points = save("points.py", read("points.py", top))
    bar.start("camera", f"python3 {HERE}/camera.py")
    bar.start("camera_top", f"python3 {camera}")
    bar.start("points", f"python3 {HERE}/points.py")
    bar.start("points_top", f"python3 {points}")
    place = "ros2 run tf2_ros static_transform_publisher --frame-id base"
    front = "--y -0.6 --z 0.6 --roll 3.927 --child-frame-id camera_front"
    top = "--z 0.8 --roll 3.1416 --child-frame-id camera_top"
    bar.start("place", f"{place} {front}")
    bar.start("place_top", f"{place} {top}")
    echo = "ros2 run tf2_ros tf2_echo arm goal/arm -p 4"
    bar.start("echo", f"{echo} --ros-args -p use_sim_time:=true")


def rests(angle, torque, slack=0.0001):
    """Wait until the bar has stood at an angle for 0.2 s."""

    def now():
        moves = any(abs(state.velocity[0]) > 10 * slack for state in states)
        if moves or len(states) < 11:
            raise LookupError("the bar moves")
        return [states[-1].position[0], states[-1].effort[0]]

    wait(f"the bar rests at {angle:+.4f} rad", now, [angle, torque], slack)


def from_base(points, frame):
    """Turn points that are measured from a frame into points measured from base."""
    matrix, place = bar.frame(frame)
    return np.asarray(points) @ matrix.T + place


def drawn(name):
    return next(marker for marker in drawings[-1].markers if marker.ns == name)


def markers():
    line, arrow = Marker.LINE_STRIP, Marker.ARROW
    text, cube = Marker.TEXT_VIEW_FACING, Marker.CUBE
    yellow = [0, "arm", arrow, 0, 0, 0, 0.008, 0.02, 0, 1, 0.85, 0, 1]
    way = [0, "base", line, 0, 0, 0, 0.008, 0.008, 0.008, 1, 0.45, 0.05, 1]
    number = [0, "base", text, 0, 0, 0.42, 0.01, 0, 0.03, 1, 1, 1, 1]
    board = [0, "base", cube, 0, 0, 0.25, 0.5, 0.001, 0.3, 1, 1, 1, 0.1]
    wait("lesson 5: arrow.py sends a yellow arrow", lambda: looks(arrows[-1]), yellow)
    wait(
        "lesson 5: drawing.py sends way, torque and number in one message",
        lambda: [[marker.ns, *looks(marker)] for marker in drawings[-1].markers],
        [["way", *way], ["torque", *yellow], ["number", *number]],
    )
    wait(
        "lesson 5: the number tells the torque, +0.1411 Nm",
        lambda: re.sub(r"^t=\d+ s", "t", drawn("number").text),
        "t  torque=+0.1411 Nm",
    )
    wait(
        "lesson 6: the board is 50 cm wide, 30 cm high, thin and nearly invisible",
        lambda: looks(boards[-1]),
        board,
    )


def arrow_is(torque, x, z, words):
    """The arrow begins at tip, across the bar, and is as long as the torque says."""
    turn = math.asin(torque / WEIGHT)
    end = [x - torque * math.cos(turn), z + torque * math.sin(turn)]

    def drawings_agree():
        corners = []
        for marker in (arrows[-1], drawn("torque"), drawn("way")):
            points = [(point.x, point.y, point.z) for point in marker.points[-2:]]
            corners += [*from_base(points, marker.header.frame_id)[:, [0, 2]]]
        return corners

    wait(
        f"lesson 5: {torque:+.4f} N·m, the arrow {words}",
        drawings_agree,
        [[x, z], end, [x, z], end, [x, z], [x, z]],
        0.0005,
    )


def photographs_come():
    about = attrgetter("height", "width", "encoding", "step", "header.frame_id")
    wait(
        "lesson 8: a photograph has 240 rows of 320 pixels, three numbers for each",
        lambda: about(photographs["front"][-1]),
        (240, 320, "rgb8", 960, "camera_front"),
    )
    wait(
        "lesson 8: the red block is on the right, the blue one and the bar on the left",
        lambda: colours("front", (210, 146), (110, 148), (142, 54), (177, 54)),
        [RED, BLUE, ARM, WOOD],
        TINT,
    )
    warning = "requesting incompatible QoS. No messages will be sent to it. "
    warning += "Last incompatible policy: RELIABILITY"

    def who_hears():
        heard = photographs["front"], content, photographs["top"], insisting
        return [
            *map(promise_of, CAMERAS),
            *map(len, heard),
            warning in said("camera_top"),
        ]

    wait(
        "lesson 8: camera.py sends again, the copy with SEND_AGAIN = False does not, "
        "and who insists on it hears nothing from the copy",
        who_hears,
        ["RELIABLE", "BEST_EFFORT", 1, 1, 1, 0, True],
    )


def colours(camera, *pixels):
    """Return the colours of a photograph at some places: column, row."""
    photograph = photographs[camera][-1]
    picture = np.frombuffer(photograph.data, np.uint8)
    picture = picture.reshape(photograph.height, photograph.width, 3)
    return [picture[row, column].tolist() for column, row in pixels]


def promise_of(camera):
    senders = bar.node.get_publishers_info_by_topic(f"/camera/{camera}/image_raw")
    return senders[0].qos_profile.reliability.name


def camera_places(model, data):
    for name in CAMERAS:
        # A camera of ROS 2 looks along its z axis, one of MuJoCo looks the other way.
        turn = data.camera(name).xmat.reshape(3, 3) * [1, -1, -1]
        wait(
            f"lesson 9: the command of terminal 3 puts camera_{name} where it is",
            lambda name=name: np.vstack(bar.frame(f"camera_{name}")),
            np.vstack([turn, data.camera(name).xpos]),
            0.0001,
        )
    angles = [math.radians(model.camera(name).fovy[0]) for name in CAMERAS]
    same(
        "lesson 9: at a distance of 1 m both cameras see 1 m from top to bottom",
        [2 * math.tan(angle / 2) for angle in angles],
        [1, 1],
        0.0001,
    )

    def lens():
        info = infos["front"][-1]
        return [info.width, info.height, info.header.frame_id, [*info.k], [*info.p]]

    wait(
        "lesson 9: camera_info tells the focal length 240 and the middle 159.5, 119.5",
        lens,
        [320, 240, "camera_front", [240, 0, 159.5, 0, 240, 119.5, 0, 0, 1]]
        + [[240, 0, 159.5, 0, 0, 240, 119.5, 0, 0, 0, 1, 0]],
    )
    red, blue = ((0.15, -0.15, 0.04), "base"), ((-0.15, -0.15, 0.03), "base")
    tip = (0, -0.01, -0.19), "arm"
    for name in CAMERAS:
        wait(
            f"lesson 9: drawn over the photograph of {name}, blocks and bar cover it",
            lambda name=name: colours(
                name, *(pixel(name, *x) for x in (red, blue, tip))
            ),
            [RED, BLUE, ARM],
            TINT,
        )

    def told_wrong():
        right, wrong = pixel("front", *tip), pixel("front", *tip, aside=0.03)
        return [wrong[0] - right[0], fits(colours("front", wrong), [WOOD], TINT)]

    wait(
        "lesson 9: a camera that is told 3 cm too far to the right draws the bar 10 "
        "pixels too far to the left, on the table",
        told_wrong,
        [-10, True],
    )


def pixel(camera, point, frame, aside=0.0):
    """Return column and row over which RViz2 draws a point.

    aside: the camera is told to stand so many metres further to the right.
    """
    info = infos[camera][-1]
    matrix, place = bar.frame(info.header.frame_id)
    x, y, z = (from_base([point], frame)[0] - place - [aside, 0, 0]) @ matrix
    return round(info.p[0] * x / z + info.p[2]), round(info.p[5] * y / z + info.p[6])


def point_clouds():
    wait(
        "lesson 10: depth.py measures 0.770, 0.800 and 0.760 m",
        # A graphics driver may print something, too.
        lambda: [row for row in said("depth").splitlines() if row.startswith("row")],
        [
            "row 83, column 56   blue block  0.770 m",
            "row 83, column 80   table       0.800 m",
            "row 83, column 103  red block   0.760 m",
        ],
    )
    for name in CAMERAS:
        wait(
            f"lesson 10: 19200 points from {name}, table 0.0000 m, blocks 0.0400 and "
            "0.0300 m high, and some lie on the bar",
            lambda name=name: heights(name),
            [19200, 0, 0.04, 0.03, True],
            0.0002,
        )
    wait(
        "lesson 10: first and last point from top lie in two corners of what it sees",
        lambda: cloud("top")[[0, -1]],
        [[-0.53, 0.3967, 0], [0.53, -0.3967, 0]],
        0.0002,
    )


def cloud(camera):
    """Return the points of a Point Cloud, measured from base."""
    heard = clouds[camera][-1]
    return from_base(read_points_numpy(heard), heard.header.frame_id)


def heights(camera):
    """Return how many points there are, how high things lie, and whether the bar is."""
    points = cloud(camera)
    found = [len(points)]
    for x, y in ((0.03, -0.28), (0.15, -0.15), (-0.15, -0.15)):
        near = np.hypot(points[:, 0] - x, points[:, 1] - y) < 0.015
        found.append(np.median(points[near, 2]))
    edge = from_base([(-0.01, -0.01, -0.19)], "arm")
    return [*found, np.linalg.norm(points - edge, axis=1).min() < 0.01]


def times():
    same(
        "camera.py wants to send every 0.1 s, points.py every 0.2 s",
        [
            [constant(text, "PERIOD"), text.count("create_timer(PERIOD, ")]
            for text in map(read, ("camera.py", "points.py"))
        ],
        [[0.1, 1], [0.2, 1]],
    )

    # A busy computer cannot keep up. After 10 s take what it reaches, and tell it.
    begin = time.monotonic()

    def gaps():
        heard = infos["front"], clouds["front"]
        return [(seconds(new[-1]) - seconds(new[-11])) / 10 for new in heard]

    def in_time():
        photograph, cloud = gaps()
        most = 1.3 if time.monotonic() < begin + 10 else 10
        return [0.05 < photograph < 0.1 * most, 0.1 < cloud < 0.2 * most]

    wait("photographs and Point Clouds come in time", in_time, [True] * 2)
    photograph, cloud = gaps()
    go_on(
        f"lessons 8 and 10: here a photograph comes every {photograph:.2f} s, "
        f"a Point Cloud every {cloud:.2f} s"
    )
    # On a busy computer they come late, or before the state whose time they carry.
    copies = goals, photographs["front"], infos["front"], clouds["front"]
    wait(
        "lessons 7 to 10: goal, photograph, camera_info and points carry the time of a "
        "state",
        lambda: [abs(seconds(states[-1]) - seconds(c[-1])) < 3 for c in copies],
        [True] * 4,
    )
    lines = {
        "row": "waiting until RViz2 listens to /row\nsent 12 balls\n",
        "camera": "camera ready\n",
        "points": "points ready\n",
    }
    wait(
        "lessons 5, 8 and 10: row.py, camera.py and points.py print how far they are",
        lambda: [name for name in lines if lines[name] in said(name)],
        [*lines],
    )


def goal_bar(promise, angle, more=lambda: True):
    """Wait until the goal bar is turned so far against the bar, in rad."""

    def turned():
        matrix, _ = bar.frame("goal/arm", measured_from="arm")
        return [math.atan2(matrix[0, 2], matrix[2, 2]), more()]

    wait(f"lesson 7: {promise}", turned, [angle, True], 0.0002)


def goals_and_clicks():
    wait(
        "lessons 7 and 9: each part and each camera has a frame, the goal bar its own",
        bar.parents,
        {"arm": "base", "tip": "arm", "goal/base": "base", "goal/arm": "goal/base"}
        | {"goal/tip": "goal/arm", "camera_front": "base", "camera_top": "base"},
    )
    goal_bar("the goal bar lies in the bar, arm to goal/arm 0.0000 rad", 0)
    bar.choose("controller", "gravity", 0.0)
    rests(0.3677, 0.1058)
    line = "- Rotation: in RPY (radian) [0.0000, 0.1323, 0.0000]"
    goal_bar(
        "gravity 0.0, the bar sinks to +0.3677 rad, the goal bar does not. "
        "tf2_echo arm goal/arm tells 0.1323 rad",
        0.1323,
        lambda: line in said("echo"),
    )
    bar.choose("controller", "gravity", 0.2943)
    bar.choose("controller", "goal", -0.5)
    rests(-0.5, -0.1411)
    arrow_is(-0.1411, 0.0959, 0.1745, "points to the right and up")
    wait(
        "lesson 8: now the photographed bar is on the right, too",
        lambda: colours("front", (177, 54), (142, 54)),
        [ARM, WOOD],
        TINT,
    )
    bar.choose("controller", "goal", 0.0)
    rests(0.0, 0.0)
    arrow_is(0.0, 0.0, 0.15, "has no length")
    bar.choose("controller", "goal", 0.9)
    rests(0.7472, 0.2, 0.0005)
    arrow_is(0.2, -0.1359, 0.2033, "is as long as the bar, 0.2 m, at +0.7472 rad")
    click(-0.1, 0.2, 0.5880, 0.5880, 0.1632)
    click(0.2, 0.32, -1.0, -0.7472, -0.2, 0.0005)
    goal_bar("the bar stops at -0.7472 rad, 0.2528 rad before the goal bar", -0.2528)
    bar.choose("controller", "goal", -0.3)
    rests(-0.3, -0.0870)
    goal_bar("ros2 param set moves the bar to -0.3 rad, but not the goal bar", -0.7)
    same(
        "lesson 5: the way has forgotten its first points",
        len(drawn("way").points),
        200,
    )


def click(x, z, goal, *rest):
    """Click on the board, as the tool Publish Point does, until the bar is there."""
    place = PointStamped(header=Header(frame_id="base"), point=Point(x=x, z=z))
    timer = bar.node.create_timer(0.5, lambda: clicks.publish(place))
    line = f"[goal-4] goal={goal:+.4f} rad"
    wait(
        f"lesson 6: a click at x={x} z={z} m becomes the goal {goal:+.4f} rad",
        lambda: [goals[-1].position[0], line in said("goal")],
        [goal, True],
        0.0001,
    )
    rests(*rest)
    bar.node.destroy_timer(timer)


# ---- What is heard in the three domains

BALL = [0, "map", Marker.SPHERE, 0, 0, 1, 0.2, 0.2, 0.2, 1, 0.45, 0.05, 1]

bar, swing, quiet = Domain(0), Domain(1), Domain(2)
swings = []  # angle, x of tip measured from world, time: the last 4 s
rows_of_balls = quiet.hear(MarkerArray, "row", keep=100)
states = bar.hear(JointState, "joint_states", keep=11)
goals = bar.hear(JointState, "goal/joint_states")
clicks = bar.node.create_publisher(PointStamped, "clicked_point", 1)
arrows = bar.hear(Marker, "arrow")
drawings = bar.hear(MarkerArray, "drawing")
boards = bar.hear(Marker, WINDOWS["goal"]["Board (Marker) > Topic"])
clouds = {
    "front": bar.hear(PointCloud2, WINDOWS["points"]["PointCloud2 > Topic"], keep=11),
    "top": bar.hear(PointCloud2, "camera/top/points"),
}
infos = {
    name: bar.hear(CameraInfo, f"camera/{name}/camera_info", keep=11)
    for name in CAMERAS
}
# Two that are content with photographs that are sent once, and two that insist on more.
once = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
content = bar.hear(Image, "camera/front/image_raw", qos=once)
photographs = {
    "front": bar.hear(Image, "camera/front/image_raw"),
    "top": bar.hear(Image, "camera/top/image_raw", qos=once),
}
silent = SubscriptionEventCallbacks(incompatible_qos=lambda _: None)
insisting = bar.hear(Image, "camera/top/image_raw", event_callbacks=silent)


def main():
    # ROS 2 programs share memory. One that ends in the wrong moment can leave a lock
    # behind, and the next sender waits for ever. Then this alarm ends the test.
    faulthandler.dump_traceback_later(300, exit=True)
    problem = None
    try:
        start_bar()
        start_swing()
        start_quiet()
        settings_files()
        messages()
        model = mujoco.MjModel.from_xml_path(f"{HERE}/desk.xml")
        data = mujoco.MjData(model)
        mujoco.mj_forward(model, data)
        table_and_pages(model, data)
        lessons_1_and_2()
        lesson_4()
        row_of_balls()
        rests(0.5, 0.1411)
        markers()
        arrow_is(0.1411, -0.0959, 0.1745, "points to the left and up")
        photographs_come()
        camera_places(model, data)
        point_clouds()
        times()
        goals_and_clicks()
        lesson_3()
    except SystemExit as end:
        problem = end
    except PROBLEMS as error:
        traceback.print_exc()
        problem = f"FAIL {type(error).__name__}: {error}"
    finally:
        stop_all()
        shutil.rmtree(folder, ignore_errors=True)
    try:
        print(problem or "PASS rviz", flush=True)
    finally:
        for domain in (bar, swing, quiet):
            domain.close()
        os._exit(1 if problem else 0)


if __name__ == "__main__":
    main()
