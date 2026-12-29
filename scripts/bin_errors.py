"""Put one error of the real world into a simulated episode, see docs/pilot.md.

A test fixture like bin_layout.py: the controller is not told about it. The errors that
scripts/bin_layout.py draws come on top. Size 0 leaves an episode exactly as it was.
"""

from functools import partial

import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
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
}
LIMITS = dict.fromkeys(("lens", "soft", "worn", "smudge"), (0, 1))  # shares
LIMITS["height"] = (-np.inf, np.inf)


def _disturb(model, rng, name, size):
    """Change the compiled scene before the first photograph."""
    gain, bias = model.actuator_gainprm, model.actuator_biasprm
    if name == "zero":
        # A servo that takes a wrong angle for zero stops beside every command.
        bias[ARM, 0] += gain[ARM, 0] * np.deg2rad(size * rng.normal(size=5))
    elif name == "base":
        # Moving the markers instead of the arm keeps the workspace where it is.
        way = rng.uniform(0, 2 * np.pi)
        for number in bins.pick.DESK_TAGS:
            place = model.geom(f"marker_{number}").pos
            place[:2] += size * np.array([np.cos(way), np.sin(way)])
    elif name == "soft":
        gain[ARM, 0] *= 1 - size
        bias[ARM, 1] *= 1 - size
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


def _spoiler(rng, name, size):
    """A function that spoils one photograph after another, or None."""
    if name == "noise":

        def spoil(image):
            grains = rng.normal(0, size, image.shape)
            return np.clip(np.rint(image + grains), 0, 255).astype(np.uint8)

        return spoil
    if name == "lens":
        bend = size * np.array(CAMERAS["webcam"].bend)
        pixels = np.stack(np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT)), axis=-1)
        pixels = pixels.reshape(-1, 1, 2).astype(np.float64)
        straight = cv2.undistortPoints(pixels, K, bend, P=K)
        source = straight.reshape(HEIGHT, WIDTH, 2).astype(np.float32)
        return lambda image: cv2.remap(image, source, None, cv2.INTER_LINEAR)
    if name == "smudge":
        x, y, radius = SETUP["smudge_px"]
        across, down = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT))
        away = np.hypot(across - x, down - y) / radius
        share = size * np.clip(1.5 - away, 0, 1)[..., None]
        blur, haze = SETUP["smudge_blur_px"], SETUP["smudge_haze"]

        def spoil(image):
            soft = cv2.GaussianBlur(image, (0, 0), blur) * (1 - haze) + GREY * haze
            return np.rint(image * (1 - share) + soft * share).astype(np.uint8)

        return spoil
    return None


def check(name, size):
    """Refuse an unknown error and a size that it cannot have."""
    if name not in ERRORS:
        raise ValueError(f"Unknown error: {name}")
    low, high = LIMITS.get(name, (0, np.inf))
    if not (np.isfinite(size) and low <= size <= high):
        raise ValueError(f"Size of {name} is not from {low} to {high}: {size:g}")


def prepare(seed, name, size):
    """Two functions: one changes the scene, the other spoils the photographs or None.

    The same seed gives the same draw, so a larger error only goes further.
    """
    check(name, size)
    rng = np.random.default_rng((seed, list(ERRORS).index(name)))
    disturb = partial(_disturb, rng=rng, name=name, size=size)
    return disturb, _spoiler(rng, name, size)
