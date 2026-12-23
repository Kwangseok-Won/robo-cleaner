"""Test the worlds of the Gazebo lessons without a window.

    bash tutorials/00-gazebo/run.sh --check

Every experiment of the lessons gets a Gazebo server of its own. The server starts a
copy of the world file, receives what the lesson sends and must give the numbers of the
lesson. It runs in a partition of its own and with an empty home folder, so it neither
hears nor changes any other Gazebo on this computer.
"""

import math
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path
from xml.etree import ElementTree

import mujoco
from gz.msgs.boolean_pb2 import Boolean
from gz.msgs.model_pb2 import Model
from gz.msgs.world_control_pb2 import WorldControl
from gz.msgs.world_stats_pb2 import WorldStatistics
from gz.msgs.wrench_pb2 import Wrench
from gz.transport import Node, NodeOptions

HERE = Path("tutorials/00-gazebo")
AT_ONCE = 3  # servers that run at the same time
STEP = 0.002  # s of simulated time for one step in our worlds
PATIENCE = 60.0  # s of real time for one answer on a busy computer
SLACK = 0.00005  # numbers must agree to four decimals

FORCE = "/model/bar/joint/pivot/cmd_force"
GOAL = "/model/bar/joint/pivot/0/cmd_pos"
STATE = "/world/lab/model/bar/joint_state"
TORQUE = "/torque_sensor"
CAR = "/model/vehicle_blue/cmd_vel"
CARS = Path("/opt/ros/lyrical/opt/gz_sim_vendor/share/gz/gz-sim/worlds/diff_drive.sdf")

# The three faults of broken.sdf beside the right words of bar.sdf.
FAULTS = {"Systems::": "systems::", "pivto": "pivot", "<mass>3<": "<mass>0.3<"}

# The things with one shape only: to be seen or to be touched.
ONE_SHAPE = {"only_look": ["look"], "only_solid": ["solid"], "base": ["look"]}

experiments = []
servers = []
numbers = count()
stopped = threading.Event()


class MismatchError(Exception):
    """Something differs from the lessons."""


# What Python raises when a file or an answer lacks a part that is read here.
PROBLEMS = (AttributeError, LookupError, SyntaxError, TypeError, ValueError)


def must(fact, problem):
    if not fact:
        raise MismatchError(problem)


def wait_until(ready, problem):
    limit = time.monotonic() + PATIENCE
    while not ready():
        must(time.monotonic() < limit and not stopped.is_set(), problem)
        time.sleep(0.01)


def gz(*words, environment=None):
    """Run a gz command and return all it prints. Its exit code says nothing."""
    must(not stopped.is_set(), "The test was stopped.")
    done = subprocess.run(
        ["gz", *words], env=environment, capture_output=True, text=True, check=False
    )
    return done.stdout + done.stderr


def plugin(name):
    """Return the pattern of a whole plugin element."""
    return rf'<plugin[^<>]*::{name}"(?:/>|>.*?</plugin>)'


def more(line, lines):
    """Return the change that writes more lines below a line."""
    return line, rf"\g<0>{lines}"


def changed(name, changes):
    """Return the text of a world file after some changes: pattern, new text."""
    file = CARS if name == CARS.stem else HERE / f"{name}.sdf"
    text = file.read_text("utf-8")
    for pattern, new in changes:
        text, found = re.subn(pattern, new, text, flags=re.DOTALL)
        must(found == 1, f"{name}.sdf has {pattern} {found} times.")
    # The numbers do not depend on real time, so the server need not wait for it.
    if "<real_time_factor>" not in text:
        end = "</max_step_size>"
        text = text.replace(end, end + "<real_time_factor>0</real_time_factor>")
    return text


class World:
    """One server, either with a changed copy or with a world that Gazebo brings."""

    def __init__(self, name, changes):
        number = next(numbers)
        home = Path(os.environ["HOME"], str(number))
        home.mkdir()
        self.name = name if name == CARS.stem else "lab"
        if name == CARS.stem and not changes:
            self.file = CARS.name  # found by its name alone, as in lesson 8
        else:
            self.file = home / f"{name}.sdf"
            self.file.write_text(changed(name, changes), "utf-8")

        partition = f"check-{os.getpid()}-{number}"
        self.environment = {**os.environ, "HOME": str(home), "GZ_PARTITION": partition}
        self.output = home / "output.txt"
        with open(self.output, "w", encoding="utf-8") as output:
            self.server = subprocess.Popen(
                ["gz", "sim", "-s", self.file],
                env=self.environment,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
        servers.append(self.server)

        self.step = 0
        self.paused = True
        self.heard = {}
        options = NodeOptions()
        options.partition = partition
        self.node = Node(options)
        self.node.subscribe(WorldStatistics, "/stats", self.note_step)

    def note_step(self, statistics):
        self.step, self.paused = statistics.iterations, statistics.paused

    def is_ready(self):
        """Say whether the models are there. Earlier steps would pass without them."""
        must(self.server.poll() is None, "The server ended by itself.")
        return f"/world/{self.name}/state" in self.node.service_list()

    def said(self):
        return self.output.read_text("utf-8")

    def gz(self, *words):
        return gz(*words, environment=self.environment)

    def control(self, **request):
        """Do what gz service -s /world/lab/control --req '...' does."""
        message = WorldControl(**request)
        name = f"/world/{self.name}/control"
        self.node.request(name, message, WorldControl, Boolean, 5000)

    def go_to(self, step):
        """Run up to this step, counted from the start of the world."""
        self.control(pause=True, multi_step=step - self.step)
        problem = f"Step {step} does not come."
        wait_until(lambda: self.step == step and self.paused, problem)

    def reset(self):
        self.control(pause=True, reset={"all": True})
        problem = "The world does not go back to its start."
        wait_until(lambda: self.step == 0 and self.paused, problem)

    def send(self, topic, number):
        self.gz("topic", "-t", topic, "-m", "gz.msgs.Double", "-p", f"data: {number}")

    def listen(self, topic, kind):
        self.heard[topic] = []
        self.node.subscribe(kind, topic, self.heard[topic].append)

    def last(self, topic):
        """Return the message of this step. It arrives a little later than the step."""

        def has_come():
            if not self.heard[topic]:
                return False
            stamp = self.heard[topic][-1].header.stamp
            return round((stamp.sec + stamp.nsec * 1e-9) / STEP) == self.step

        wait_until(has_come, f"Nobody speaks on {topic} at step {self.step}.")
        return self.heard[topic][-1]

    def model(self, *words):
        """Return the rows of three numbers that gz model -m NAME ... prints."""
        text = self.gz("model", "-m", *words)
        rows = re.findall(r"\[([-\d.]+) ([-\d.]+) ([-\d.]+)\]", text)
        must(rows, text)
        return [[float(number) for number in row] for row in rows]

    def height(self, name):
        return self.model(name, "-p")[0][2]

    def tilt(self, name):
        return self.model(name, "-p")[1][1]

    def angle(self):
        return self.model("bar", "-l", "arm")[-1][1]

    def mass(self):
        text = self.gz("model", "-m", "bar", "-l", "arm")
        return float(re.search(r"Mass \(kg\): (\S+)", text)[1])

    def topics(self):
        return self.gz("topic", "-l").split()


def experiment(title, name=None, *changes):
    """Mark a function that drives a world and yields pairs: measured, promised."""

    def add(function):
        experiments.append((title, name, changes, function))
        return function

    return add


@experiment("gz sdf -k says Valid. and nothing else")
def files_are_valid(_):
    for file in sorted(HERE.glob("*.sdf")):
        said = gz("sdf", "-k", file).strip()
        must(said == "Valid.", f"{file.name}: {said}")


@experiment(
    "bar_goal, bar_sensor and broken repeat bar.sdf, gravity, step and looks agree"
)
def files_agree(_):
    files = {file.stem: file.read_text("utf-8") for file in HERE.glob("*.sdf")}
    bar = files["bar"]
    motor = r" *<!-- Hears[^\n]*\n *" + plugin("ApplyJointForce") + "\n"
    rest = re.sub(motor, "", bar, flags=re.DOTALL)
    for name, text in (("bar_sensor", bar), ("bar_goal", rest)):
        lines = iter(files[name].splitlines())
        for line in text.splitlines():
            must(line in lines, f"{name}.sdf lacks a line of bar.sdf: {line}")

    first, repaired = files["broken"].split("\n", 1)
    must("Something is wrong here." in first, f"broken.sdf begins with {first}")
    for fault, right in FAULTS.items():
        must(repaired.count(fault) == 1, f"broken.sdf should have {fault} once.")
        repaired = repaired.replace(fault, right)
    must(repaired == bar, "broken.sdf differs from bar.sdf in more than its faults.")

    del files["floor"]
    shared = set()
    for text in files.values():
        rules = re.search("<gravity>.*?</physics>", text, re.DOTALL)[0]
        looks = re.sub("<camera_pose>.*", "", text.partition("Looks only")[2])
        shared.add(re.sub(" *<!--.*?-->", "", rules) + looks)
    must(len(shared) == 1, "The worlds differ in gravity, step or looks.")
    must((HERE / "tiles.png").exists(), "tiles.png is missing.")


@experiment("what is seen is what touches, except in only_look, only_solid and base")
def shapes_agree(_):
    for file in sorted(HERE.glob("*.sdf")):
        for model in ElementTree.parse(file).iter("model"):
            for link in model.iter("link"):
                name = link.get("name")
                if name == "link":
                    name = model.get("name")
                shapes = {}
                for part in [*link.iter("collision"), *link.iter("visual")]:
                    if part.get("name") != "tip":
                        form = ElementTree.tostring(part.find("geometry"), "unicode")
                        shapes[part.get("name")] = part.findtext("pose"), form.strip()
                must(
                    list(shapes) == ONE_SHAPE.get(name, ["solid", "look"])
                    and len(set(shapes.values())) == 1,
                    f"{file.name}, {name}: {shapes}",
                )


@experiment("lesson 1, height of the ball at the start and at rest, m", "first")
def ball_falls(world):
    yield world.height("ball"), 1.0
    world.go_to(2500)
    yield world.height("ball"), 0.1


@experiment(
    "lesson 1, height of the ball with <static>, m",
    "first",
    more('<model name="ball">', "<static>true</static>"),
)
def ball_hangs(world):
    world.go_to(500)
    yield world.height("ball"), 1.0


@experiment(
    "lesson 2, height after 1, 50, 200, 225, 226, 500 steps and a reset, m", "fall"
)
def ball_without_floor(world):
    for step, height in (
        (1, 0.999961),
        (50, 0.949969),
        (200, 0.211276),
        (225, 0.002323),
        (226, -0.006545),
        (500, -3.914810),
    ):
        world.go_to(step)
        yield world.height("ball"), height
    world.reset()
    yield world.height("ball"), 1.0


@experiment(
    "lesson 2, height after 0.4 s in slow motion, m",
    "first",
    more("</max_step_size>", "<real_time_factor>0.1</real_time_factor>"),
)
def ball_in_slow_motion(world):
    start = time.monotonic()
    world.go_to(200)
    seconds = time.monotonic() - start
    must(seconds > 3, f"It took {seconds:.1f} s only.")
    yield world.height("ball"), 0.211276


@experiment(
    "lesson 2, height after 0.5 and 1 s, gravity and step not written, m",
    "fall",
    ("<gravity>.*?</gravity>", ""),
    ("<physics.*?</physics>", ""),
)
def ball_with_defaults(world):
    for step, height in ((500, -0.227450), (1000, -3.904900)):
        world.go_to(step)
        yield world.height("ball"), height


@experiment("lesson 3, height of only_look, both, only_solid after 5 s, m", "parts")
def three_balls(world):
    world.go_to(2500)
    yield world.height("only_look"), -122.174
    yield world.height("both"), 0.1
    yield world.height("only_solid"), 0.1


@experiment("lesson 3, moments of inertia, then tilt of auto_cube, rad", "cube")
def easy_cube(world):
    yield world.model("auto_cube", "-l")[2][0], 0.001667, 0.000001
    yield world.model("mass_cube", "-l")[2][0], 1.0
    for step, tilt in ((100, 0.5), (150, -0.014), (500, 0.0)):
        world.go_to(step)
        yield world.tilt("auto_cube"), tilt, 0.02


@experiment("lesson 3, tilt of mass_cube after 0.3, 1, 2, 3 s, rad", "cube")
def stubborn_cube(world):
    for step, tilt in ((150, 0.496), (500, 0.403), (1000, 0.031), (1500, -0.354)):
        world.go_to(step)
        yield world.tilt("mass_cube"), tilt, 0.02


SHELF = """
    <model name="shelf">
      <static>true</static>
      <pose>0 0 0.19 0 0 0</pose>
      <link name="link">
        <collision name="solid">
          <geometry><box><size>0.3 0.3 0.02</size></box></geometry>
        </collision>
      </link>
    </model>"""


@experiment(
    "lesson 3, height of both on the shelf, m",
    "parts",
    more("(?<=</model>)(?=[^<]*<!-- Looks)", SHELF),
)
def ball_on_the_shelf(world):
    world.go_to(2500)
    yield world.height("both"), 0.3


@experiment("lesson 4, height of the four bars, m, turn of hinge_bar, rad", "joints")
def four_bars(world):
    world.go_to(100)
    yield world.height("fixed_bar"), 0.5
    yield world.height("hinge_bar"), 0.401731
    yield world.height("slide_bar"), 0.5
    yield world.height("free_bar"), 0.301838
    yield world.tilt("hinge_bar"), 1.384470


@experiment(
    "lesson 4, hinge_bar with the hinge in its middle, height in m, turn in rad",
    "joints",
    ("<pose>-0.1 0 0 0 0 0</pose>", ""),
)
def hinge_in_the_middle(world):
    world.go_to(100)
    yield world.height("hinge_bar"), 0.5
    yield world.tilt("hinge_bar"), 0.0


@experiment(
    "lesson 4, turn of hinge_bar with the hinge 1 cm beside its middle, rad",
    "joints",
    ("<pose>-0.1 0 0 0 0 0</pose>", "<pose>-0.01 0 0 0 0 0</pose>"),
)
def hinge_beside_the_middle(world):
    world.go_to(100)
    yield world.tilt("hinge_bar"), 0.565497


@experiment(
    "lesson 4, hinge_bar with a range of 60 degrees, height in m, turn in rad",
    "joints",
    more(
        "<xyz>0 1 0</xyz>",
        "<limit><lower>-1.0472</lower><upper>1.0472</upper></limit>",
    ),
)
def range_of_the_hinge(world):
    for step in (100, 200):
        world.go_to(step)
        yield world.height("hinge_bar"), 0.413397
    yield world.tilt("hinge_bar"), 1.0472


@experiment(
    "lesson 4, height of the door, the lift and the bar that is held, m",
    "joints",
    ("(revolute.*?<xyz>)0 1 0", r"\g<1>0 0 1"),
    (
        "(prismatic.*?<xyz>)1 0 0</xyz>",
        r"\g<1>0 0 1</xyz><limit><lower>-0.1</lower><upper>0</upper></limit>",
    ),
    more(
        '(?<="free_bar">)',
        '<joint name="fixed" type="fixed">'
        "<parent>world</parent><child>link</child></joint>",
    ),
)
def door_and_lift(world):
    world.go_to(100)
    yield world.height("hinge_bar"), 0.5
    yield world.height("slide_bar"), 0.4
    yield world.height("free_bar"), 0.5


@experiment("lesson 5, bar.sdf is the bar of the MuJoCo lessons, kg", "bar")
def same_bar(world):
    model = mujoco.MjModel.from_xml_path("tutorials/00-mujoco/bar_motor.xml")
    arm, shape, pivot = model.body("arm"), model.geom("bar"), model.joint("pivot")
    support, tip = model.geom("support"), model.site("tip")
    motor = model.actuator("drive")

    def same(part, path, wanted):
        """Compare the first numbers of an element of the file with MuJoCo."""
        wanted = [float(number) for number in wanted]
        found = [float(word) for word in part.findtext(path).split()][: len(wanted)]
        equal = all(abs(a - b) < 1e-6 for a, b in zip(found, wanted, strict=True))
        must(equal, f"{path}: {found} in Gazebo, {wanted} in MuJoCo.")

    bar = ElementTree.parse(HERE / "bar.sdf").find("world/model")
    same(bar, "pose", arm.pos)
    look = bar.find("link[@name='arm']/visual[@name='look']")
    same(look, "geometry/box/size", 2 * shape.size)
    same(look, "pose", shape.pos)
    same(look, "material/diffuse", shape.rgba)
    end = bar.find("link/visual[@name='tip']")
    same(end, "geometry/sphere/radius", tip.size[:1])
    same(end, "pose", tip.pos)
    same(end, "material/diffuse", tip.rgba)
    base = bar.find("link[@name='base']/visual")
    same(base, "geometry/box/size", 2 * support.size)
    same(base, "pose", support.pos - arm.pos)
    same(base, "material/diffuse", support.rgba)
    axis = bar.find("joint[@name='pivot']/axis")
    same(axis, "xyz", pivot.axis)
    same(axis, "limit/lower", pivot.range[:1])
    same(axis, "limit/upper", pivot.range[1:])
    same(axis, "limit/effort", motor.ctrlrange[1:])
    same(axis, "dynamics/damping", pivot.damping)

    # Mass, centre and inertia as the running server uses them.
    yield world.mass(), arm.mass[0]
    centre, _, *inertia, _, _ = world.model("bar", "-l", "arm")
    for i in range(3):
        must(abs(centre[i] - arm.ipos[i]) < 1e-6, f"centre of mass: {centre}")
        must(abs(inertia[i][i] - arm.inertia[i]) < 1e-6, f"inertia: {inertia}")


@experiment("lesson 5, angle at 0.1 N·m, 10 s later, at 5, 0, ±0.1411, rad", "bar")
def torques(world):
    for torque, step, angle in (
        (0.1, 2500, 0.346693),
        (None, 7500, 0.346693),
        (5.0, 10000, 0.747190),
        (0.0, 12500, 0.0),
        (0.1411, 15000, 0.500021),
        (-0.1411, 17500, -0.500021),
    ):
        if torque is not None:
            world.send(FORCE, torque)
        world.go_to(step)
        yield world.angle(), angle


@experiment(
    "lesson 5, angle at 5 N·m without <effort>, after a reset, rad",
    "bar",
    ("<effort>.*?</effort>", ""),
)
def no_effort(world):
    world.send(FORCE, 5.0)
    world.go_to(2500)
    yield world.angle(), 1.0
    world.reset()
    world.go_to(2500)
    yield world.angle(), 0.0


@experiment("lesson 6, the angle comes every 0.02 s, rad", "bar")
def angle_is_told(world):
    names = [name for name in world.topics() if "bar" in name]
    must(sorted(names) == [FORCE, STATE], f"The topics of the bar: {names}")
    world.listen(STATE, Model)
    world.send(FORCE, 0.1)
    world.go_to(2500)
    yield world.last(STATE).joint[0].axis1.position, 0.346693
    stamps = {state.header.stamp.nsec for state in world.heard[STATE]}
    must(all(nsec % 20_000_000 == 0 for nsec in stamps), f"It came at {stamps} ns.")
    must(len(stamps) > 40, f"It came at {stamps} ns only.")


@experiment("lesson 6, no plugin, no angle", "bar", (plugin("JointStatePublisher"), ""))
def plugin_missing(world):
    names = world.topics()
    must(FORCE in names and STATE not in names, f"The topics are {names}")


@experiment(
    "lesson 6, only the server names the misspelt plugin",
    "bar",
    ("::systems::JointState", "::Systems::JointState"),
)
def plugin_misspelt(world):
    plugin_missing(world)
    must(gz("sdf", "-k", world.file).strip() == "Valid.", "gz sdf -k complains.")
    said = world.said().strip()
    must("[error]" in said, "The server prints no [error].")
    must(said.endswith("gz::sim::systems::JointStatePublisher"), "No right name.")


@experiment("lesson 6, the three faults of broken.sdf, mass in kg", "broken")
def three_faults(world):
    must("[gz::sim::Systems::JointStatePublisher]" in world.said(), "No [error].")
    names = [name for name in world.topics() if "bar" in name]
    must(names == [FORCE.replace("pivot", "pivto")], f"The topics of the bar: {names}")
    yield world.mass(), 3.0


@experiment("lesson 7, goal 0.5 after 4, 10 and 30 s, rad", "bar_goal")
def goal_creeps(world):
    gain = "JointPositionController.lab.bar.pivot.i_gain"
    said = world.gz("param", "-r", "world/lab", "-g", "-n", gain)
    must("data: 0.1\n" in said, f"gz param says {said}")
    world.send(GOAL, 0.5)
    for step, angle in ((2000, 0.4102), (5000, 0.4489), (15000, 0.4923)):
        world.go_to(step)
        yield world.angle(), angle


@experiment(
    "lesson 7, goal 0.5 with i_gain 0 and d_gain 0, rad",
    "bar_goal",
    more("</p_gain>", "<i_gain>0</i_gain><d_gain>0</d_gain>"),
)
def goal_missed(world):
    world.send(GOAL, 0.5)
    world.go_to(2500)
    yield world.angle(), 0.367745


@experiment(
    "lesson 7, i_gain 1, goal 0.5 after 4 and 10 s, goal 0.9, back at 0.5, rad",
    "bar_goal",
    more("</p_gain>", "<i_gain>1</i_gain><d_gain>0</d_gain>"),
)
def goal_reached(world):
    for goal, step, angle in (
        (0.5, 2000, 0.4975),
        (0.5, 5000, 0.5),
        (0.9, 7500, 0.7472),
        (0.5, 8500, 0.7472),  # for two seconds nothing happens
        (0.5, 12500, 0.5),
    ):
        world.send(GOAL, goal)
        world.go_to(step)
        yield world.angle(), angle, 0.001


@experiment(
    "lesson 7, goal 0.5 as in chapter 06, turn in 0.2 s, then after 1 s, rad",
    "bar_goal",
    more(
        "</p_gain>",
        "<use_velocity_commands>true</use_velocity_commands><cmd_max>1</cmd_max>",
    ),
)
def goal_by_velocity(world):
    world.send(GOAL, 0.5)
    world.go_to(100)
    start = world.angle()
    world.go_to(200)
    yield world.angle() - start, 0.2
    world.go_to(500)
    yield world.angle(), 0.5


@experiment("lesson 8, no plugin, no torque", "bar_sensor", (plugin("ForceTorque"), ""))
def sensor_silent(world):
    world.listen(TORQUE, Wrench)
    world.go_to(500)
    time.sleep(1)
    must(not world.heard[TORQUE], "The sensor speaks.")


@experiment("lesson 8, torque for 0.1 and 5 N·m, weight, N·m and N", "bar_sensor")
def sensor_speaks(world):
    world.listen(TORQUE, Wrench)
    for torque, step, measured in ((0.1, 2500, 0.1), (5.0, 5000, 0.2)):
        world.send(FORCE, torque)
        world.go_to(step)
        yield world.last(TORQUE).torque.y, measured
    force = world.last(TORQUE).force
    yield math.hypot(force.x, force.y, force.z), 0.3 * 9.81


@experiment("lesson 8, way of the car in 5 s, 1 m/s asked, m", "diff_drive")
def car_drives(world):
    ask = "linear: {x: 1.0}"
    world.gz("topic", "-t", CAR, "-m", "gz.msgs.Twist", "-p", ask)
    world.go_to(5000)
    yield world.model("vehicle_blue", "-p")[0][0], 2.374750


@experiment(
    "lesson 8, way of the car that may drive 1 m/s, m",
    "diff_drive",
    ("<max_linear_velocity>0.5(?=.*<max_linear_velocity>)", "<max_linear_velocity>1"),
    ("<real_time_factor>1.0<", "<real_time_factor>0<"),
)
def car_drives_faster(world):
    ask = "linear: {x: 1.0}"
    world.gz("topic", "-t", CAR, "-m", "gz.msgs.Twist", "-p", ask)
    world.go_to(5000)
    yield world.model("vehicle_blue", "-p")[0][0], 4.4995


def run(task):
    """Do one experiment. Return its line for the screen, and whether it went well."""
    title, name, changes, drive = task
    line = f"{title}:"
    world = None
    try:
        if name:
            world = World(name, changes)
            wait_until(world.is_ready, "The server does not start.")
        for value, promised, *slack in drive(world) or ():
            line += f" {value:.4f}"
            allowed = slack[0] if slack else SLACK
            must(abs(value - promised) <= allowed, f"It should be {promised:.6f}.")
        if world and drive not in (plugin_misspelt, three_faults):
            must(not world.said(), "The server should print nothing.")
    except (MismatchError, *PROBLEMS) as problem:
        said = world.said() if world else ""
        return f"FAIL {line}\n{type(problem).__name__}: {problem}\n{said}", False
    finally:
        if world:
            world.server.kill()
            world.server.wait()
    return f"ok  {line.removesuffix(':')}", True


def main():
    # End the servers as well when this program is stopped from outside.
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, signal.default_int_handler)
    failed = 0
    with tempfile.TemporaryDirectory() as home:
        os.environ["HOME"] = home
        pool = ThreadPoolExecutor(AT_ONCE)
        try:
            for line, good in pool.map(run, experiments):
                print(line)
                failed += not good
        except KeyboardInterrupt:
            raise SystemExit("Stopped before the end.") from None
        finally:
            stopped.set()
            pool.shutdown(cancel_futures=True)
            for server in servers:
                server.kill()
    if failed:
        raise SystemExit(f"FAIL {failed} of {len(experiments)}")
    print("PASS gazebo")


if __name__ == "__main__":
    main()
