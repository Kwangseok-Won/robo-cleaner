"""Put errors of the real world into a simulated episode, see docs/pilot.md.

A test fixture like bin_layout.py: the controller is not told about it. The errors that
scripts/bin_layout.py draws come on top. Size 0 leaves an episode exactly as it was.

Errors come as names and sizes in turn, as in ("zero", 0.25, "play", 0.25). Each of them
keeps the draw that it has alone, and their order does not matter.
"""

from collections.abc import Callable
from functools import partial
from itertools import batched
from math import ceil
from typing import NamedTuple

import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
from check_scene import ARM_JOINTS, GRIPPER_JOINT
from draw_photos import CAMERAS
from find_blocks import HEIGHT, WIDTH, K
from pick_poc import JAWS

ARM = slice(5)  # the joints without the gripper
GREY = 150  # brightness of the light that a dirty lens spreads
SETUP = bins.pick.CONFIG["evaluation"]
ERRORS = {  # what the size of each error means
    "noise": "standard deviation of the brightness, which goes from 0 to 255",
    "lens": "bend of a webcam lens that nobody straightened, 1 for all of it",
    "zero": "standard deviation of the zero of every arm joint, in degrees",
    "base": "distance of the arm from its place among the desk markers, in metres",
    "soft": "share of the stiffness of the arm servos that is missing",
    "mass": "share by which the carried box is too heavy",
    "worn": "share of the friction of the jaws that is missing",
    "height": "how much too high the whole arm sits, in metres, below 0 for too low",
    "smudge": "strength of a fingerprint on the lens, from 0 to 1",
    "play": "how far the gears of every arm joint turn freely to each side, in degrees",
    "late": "how long every command is on its way to the servo, in milliseconds",
    "push": "force of one horizontal push on the gripper during its work, in newtons",
    "together": "how much of the slightly bad arm of [evaluation.together] in"
    " config/robo_cleaner.toml, 1 for all of it",
    "uneven": "share by which every arm servo is at most softer or stiffer than meant",
}  # the draw depends on the place in this list, so new ones come last
LIMITS = dict.fromkeys(("lens", "soft", "worn", "smudge", "uneven"), (0, 1))  # shares
LIMITS["height"] = (-np.inf, np.inf)


class Faults(NamedTuple):
    """What puts the errors into an episode, at the time when each of them can act."""

    disturb: Callable  # changes the compiled scene before the first photograph
    spoil: Callable | None  # spoils one photograph after another
    rebuild: Callable  # changes the scene before it is compiled
    push: Callable | None  # takes the moves, returns what to call after every step
    rested: bool  # whether the arm settles before the first photograph


def _disturb(model, rng, name, size):
    """Change the compiled scene before the first photograph."""
    gain, bias = model.actuator_gainprm, model.actuator_biasprm
    if name == "zero":
        # A servo that takes a wrong angle for zero stops beside every command.
        bias[ARM, 0] += gain[ARM, 0] * np.deg2rad(size * rng.normal(size=5))
    elif name == "base":
        # Moving the markers instead of the arm keeps the workspace where it is.
        way = rng.uniform(0, 2 * np.pi)
        move = size * np.array([np.cos(way), np.sin(way)])
        if mj.mj_name2id(model, mj.mjtObj.mjOBJ_BODY, "sheet") >= 0:  # plain_desk.py
            model.body("sheet").pos[:2] += move
            return
        for number in bins.pick.DESK_TAGS:
            model.geom(f"marker_{number}").pos[:2] += move
    elif name == "soft":
        gain[ARM, 0] *= 1 - size
        bias[ARM, :2] *= 1 - size  # with a wrong zero, or it would grow
    elif name == "uneven":
        share = 1 + size * rng.uniform(-1, 1, size=(5, 1))
        gain[ARM, :1] *= share
        bias[ARM, :2] *= share
    elif name == "mass":
        model.body("box").mass *= 1 + size
        model.body("box").inertia *= 1 + size
        # How hard a contact pushes back comes from the mass as it was when compiling.
        mj.mj_setConst(model, mj.MjData(model))
    elif name == "worn":
        for jaw in JAWS:
            model.geom_friction[model.geom_bodyid == model.body(jaw).id] *= 1 - size
    elif name == "height":
        model.body("base").pos[2] += size


def _spoiler(rng, name, size, shape):
    """A function that spoils one photograph after another, or None.

    shape: width, height and camera matrix of the photographs.
    """
    width, height, matrix = shape
    if name == "noise":

        def spoil(image):
            grains = rng.normal(0, size, image.shape)
            return np.clip(np.rint(image + grains), 0, 255).astype(np.uint8)

        return spoil
    if name == "lens":
        bend = size * np.array(CAMERAS["webcam"].bend)
        pixels = np.stack(np.meshgrid(np.arange(width), np.arange(height)), axis=-1)
        pixels = pixels.reshape(-1, 1, 2).astype(np.float64)
        straight = cv2.undistortPoints(pixels, matrix, bend, P=matrix)
        source = straight.reshape(height, width, 2).astype(np.float32)
        return lambda image: cv2.remap(image, source, None, cv2.INTER_LINEAR)
    if name == "smudge":
        # Its place and its size are given in a picture of 640 x 480
        x, y, radius, blur = (
            number * width / WIDTH
            for number in (*SETUP["smudge_px"], SETUP["smudge_blur_px"])
        )
        across, down = np.meshgrid(np.arange(width), np.arange(height))
        away = np.hypot(across - x, down - y) / radius
        share = size * np.clip(1.5 - away, 0, 1)[..., None]
        haze = SETUP["smudge_haze"]

        def spoil(image):
            soft = cv2.GaussianBlur(image, (0, 0), blur) * (1 - haze) + GREY * haze
            return np.rint(image * (1 - share) + soft * share).astype(np.uint8)

        return spoil
    return None


def _rebuild(spec, play, late):
    """Add what has to be there before the scene is compiled."""
    if play:
        # A second hinge behind each motor. so101.xml describes it, but does not use it.
        kind = spec.find_default("backlash")
        for name in ARM_JOINTS:
            motor = spec.joint(name)
            gears = motor.parent.add_joint(
                kind, name=f"{name}_play", pos=motor.pos, axis=motor.axis
            )
            # A new joint counts in the unit of the scene, not in that of the arm.
            most = play if gears.compiler.degree else np.deg2rad(play)
            gears.range = -most, most
        hinges = [j.name for j in spec.joints if j.type == mj.mjtJoint.mjJNT_HINGE]
        for key in spec.keys:  # a start posture has six angles, whatever their joints
            six = dict(zip((*ARM_JOINTS, GRIPPER_JOINT), key.qpos, strict=True))
            key.qpos = [six.get(name, 0.0) for name in hinges]
    if late:
        for servo in spec.actuators:
            servo.delay = late / 1000
            # A command between two steps of the physics acts from the next one on.
            # Without round() 0.07 / 0.005 would be a little more than 14 whole steps.
            servo.nsample = ceil(round(servo.delay / spec.option.timestep, 6))


class Push(NamedTuple):
    """One push on the gripper. Called after every step of the physics."""

    force: np.ndarray  # in newtons, along x, y and z of the world
    moment: float  # seconds after the start of the episode

    def steps(self, dt):
        """The first step in which it acts, and the first one after it."""
        first = round(self.moment / dt)
        return first, first + max(1, round(SETUP["push_s"] / dt))

    def __call__(self, model, data):
        """Between two steps, so a force that is set here acts in the next one."""
        dt = model.opt.timestep
        first, last = self.steps(dt)
        on = first <= round(data.time / dt) < last
        data.body("gripper").xfrc_applied[:3] = self.force * on


def _pusher(rng, size):
    """Draw one push, and wait for the moves to know when the arm is at work."""
    way, share = rng.uniform(0, 2 * np.pi), rng.uniform()
    force = size * np.array([np.cos(way), np.sin(way), 0])

    def plan(moves):
        stages, durations, _ = zip(*moves, strict=True)
        ends = np.cumsum([0.0, *durations])
        begin = ends[stages.index("approach")]
        end = ends[stages.index("lower") + 1] - SETUP["push_s"]
        return Push(force, begin + share * (end - begin))

    return plan


def check(name, size):
    """Refuse an unknown error and a size that it cannot have."""
    if name not in ERRORS:
        raise ValueError(f"Unknown error: {name}")
    low, high = LIMITS.get(name, (0, np.inf))
    if not (np.isfinite(size) and low <= size <= high):
        raise ValueError(f"Size of {name} is not from {low} to {high}: {size:g}")


def read(words):
    """The words of a command line as an error. A wrong one is refused."""
    error = tuple(float(word) if i % 2 else word for i, word in enumerate(words))
    sizes(error)
    return error


def label(error):
    """The words that read() takes, as they stand in the tables. No digit gets lost."""
    return " ".join(
        f"{name} {np.format_float_positional(size, trim='-')}"
        for name, size in batched(error, 2, strict=True)
    )


def sizes(error):
    """The size of every single error. A mixture stands for all its parts."""
    if len(error) % 2:
        raise ValueError("Every error needs a name and a size")
    found = {}
    for name, size in batched(error, 2, strict=True):
        check(name, size)
        parts = {name: size}
        if name == "together":
            parts = {part: size * full for part, full in SETUP[name].items()}
        for part, own in parts.items():
            check(part, own)
            if part in found:
                raise ValueError(f"The same error twice: {part}")
            found[part] = own
    if found.get("soft") == 1 and found.get("zero"):
        # The wrong zero is kept as a torque, and that needs a servo with some stiffness
        raise ValueError("soft 1 leaves no servo whose zero could be wrong")
    return found


def prepare(seed, *error, shape=None):
    """What puts these errors into one episode.

    The same seed gives the same draw, so a larger error only goes further.
    shape: width, height and camera matrix of the photographs, those of the desk with
    markers if nothing is given.
    """
    shape = shape or (WIDTH, HEIGHT, K)  # not in the head: compare_marks.py swaps them
    size = sizes(error)
    names = list(ERRORS)
    draws = {n: np.random.default_rng((seed, names.index(n))) for n in names}
    found = [name for name in names if name in size]  # always in the same order
    # The light passes the lens and what is on it before the chip adds its noise.
    spoilers = [
        _spoiler(draws[name], name, size[name], shape)
        for name in ("lens", "smudge", "noise")
        if name in size
    ]

    def disturb(model):
        for name in found:
            _disturb(model, draws[name], name, size[name])

    def spoil(image):
        for spoiler in spoilers:
            image = spoiler(image)
        return image

    play, late, force = (size.get(name, 0) for name in ("play", "late", "push"))
    # Otherwise the first readings show a wrong zero, see multi_bin.start(). Only zero
    # alone goes on without a rest, or docs/demo/day14/ could not be repeated.
    active = [name for name in found if size[name]]
    rested = "play" in active or ("zero" in active and len(active) > 1)
    return Faults(
        disturb,
        spoil if spoilers else None,
        partial(_rebuild, play=play, late=late),
        _pusher(draws["push"], force) if force else None,
        rested,
    )


def read_angle(angle, gain, shift):
    """What the encoder of a servo reports for this angle, in radians. Any shape."""
    wrong = np.divide(shift, gain, out=np.zeros(np.shape(gain)), where=gain != 0)
    step = 2 * np.pi / SETUP["encoder_steps"]
    return np.rint((angle - wrong) / step) * step


def read_load(reading, command, gain, limit):
    """What the load register of a servo reports, from -1 to 1. Any shape."""
    share = np.clip(gain * (command - reading) / limit, -1, 1)
    return np.rint(share / SETUP["load_step"]) * SETUP["load_step"]


def encoder(model, data):
    """The six joint angles that the servos of a real arm would report, in radians.

    Assumed: a servo measures beside its motor, in front of the gears. So the angle has
    the wrong zero in it and does not tell where the play has let the arm go. It comes
    in whole steps. The servo itself compares its command with this angle.
    A controller may read this and the load of the motors, but never data.qpos.
    """
    joints = model.actuator_trnid[:, 0]
    gain, shift = model.actuator_gainprm[:, 0], model.actuator_biasprm[:, 0]
    return read_angle(data.qpos[model.jnt_qposadr[joints]], gain, shift)


def load(model, data):
    """The share of its full torque that every servo of a real arm would report.

    Assumed: the register of an STS3215 gives the duty cycle in steps of 0.1 %, and the
    servo makes it from its command and its own encoder. So it tells how hard a servo
    answers to an error, but no small force that the encoder does not show. The torque
    in data.actuator_force would.

    It is the load for the last command that was sent. A controller reads it one control
    cycle after that, so a servo to which commands take longer (--error late over 20)
    still follows an older one and would report another load. This stays as it is: the
    weights in models/correction/ were learned with it.
    """
    gain, limit = model.actuator_gainprm[:, 0], model.actuator_forcerange[:, 1]
    return read_load(encoder(model, data), data.ctrl.copy(), gain, limit)
