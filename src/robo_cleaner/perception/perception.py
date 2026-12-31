"""What stands on the desk, from one photograph. Spec: docs/spec/perception.md.

One phone hangs above the desk and one printed mark lies on it. Nobody has to measure
where: the mark tells how the phone hangs over it, and the folded arm in the photograph
tells where both are from the robot. The bins and the box carry no print.
"""

from dataclasses import dataclass, replace

import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.perception import bins, box, mark, own_arm
from robo_cleaner.perception.lens import SETUP, View, resized

CONFIG = load_config()
PHONE = SETUP["phone"]


@dataclass(frozen=True)
class Desk:
    """All places are in metres and radians, in the axes of the robot."""

    camera: np.ndarray  # its pose, see lens.py
    sheet: np.ndarray  # x, y and heading of the middle of the mark
    box: np.ndarray  # x, y and heading of the box to pick
    bins: tuple[bins.Bin, ...]  # from the left, as the robot sees them

    @property
    def empty(self):
        """The numbers of the empty bins, from 1 on."""
        return tuple(n for n, one in enumerate(self.bins, 1) if not one.why)


def look(photo, lens, arm):
    """The photograph in the size in which the desk is measured, with the pose of its
    camera from the robot, and where the sheet lies.

    arm: None before there is a robot. The sheet lies where it should then.
    """
    if photo.dtype != np.uint8 or photo.shape != (lens.height, lens.width, 3):
        raise ValueError("The photograph does not fit its lens")
    square = mark.find(photo)
    told = np.array([*SETUP["mark"]["place_m"], 0.0])
    camera, error = mark.hang(square, lens, told)
    if error > SETUP["mark"]["error_max_px"] * lens.height / PHONE["height_px"]:
        raise ValueError("The printed mark is bent or covered")
    height = camera[2, 3] - mark.DESK
    tilt = np.rad2deg(np.arccos(-camera[2, 2]))
    low, high = PHONE["above_m"]
    if not low <= height <= high:
        raise ValueError(f"The phone hangs {1000 * height:.0f} mm above the desk")
    if tilt > PHONE["tilt_max_deg"]:
        raise ValueError(f"The phone is tilted by {tilt:.0f} degrees")
    factor = PHONE["px_per_m"] * height / lens.focal
    if factor > PHONE["enlarge_max"]:
        raise ValueError("The photograph is too small")
    image, small = resized(photo, lens, factor)
    white = mark.in_daylight(image, (square + 0.5) * small.width / lens.width - 0.5)
    view = View(image, white, small, camera, np.zeros(image.shape[:2], bool))
    if arm is None:
        return view, told
    camera, sheet = own_arm.find_robot(view, told[:2], arm)
    hidden = own_arm.shade(arm(camera, small))
    return view.but(camera=camera, hidden=hidden), own_arm.lies(told, sheet)


def detect(photo, lens, arm, desk, tiers=1):
    """Everything that the robot has to know before it picks the box.

    photo: height x width x 3 bytes, red, green and blue. A real lens is straightened.
    arm: arm(camera, lens) draws how far the surface of the folded arm is, in metres.
        None before there is a robot, see look().
    desk: the lowest and the highest x and y of the desk.
    tiers: how many boxes stand on each other. The upper one is the one to pick.
    A photograph that does not tell enough is a ValueError that says why.
    """
    view, sheet = look(photo, lens, arm)
    found, askew = (
        bins.find(view, desk, way["turn_deg"], way["step_m"])
        for way in (SETUP["bins"]["search"], SETUP["bins"]["search_askew"])
    )
    limit = SETUP["bins"]["askew_max_deg"]
    if arm is None:  # the sheet gives the directions then, and it may lie turned
        limit += SETUP["own_arm"]["search_deg"]
    if any(abs(one.place[2]) > np.deg2rad(limit) for one in (*found, *askew)):
        raise ValueError("A bin is not aligned")
    # A straight one that the other headings led to counts as well
    for one in askew:
        away = (np.linalg.norm(one.place[:2] - other.place[:2]) for other in found)
        if min(away, default=np.inf) > bins.OUTER:
            found.append(one)
    size = np.multiply(CONFIG["pick_place"]["box_size_m"], (1, 1, tiers))
    spot = box.find(view, found, size)
    clear = box.behind(view, spot, size)
    found = [replace(one, why=bins.why_full(clear, one)) for one in found]
    base = CONFIG["safety"]["axis_x_m"]
    found.sort(key=lambda one: -np.arctan2(one.place[1], one.place[0] - base))
    return Desk(view.camera, sheet, spot, tuple(found))
