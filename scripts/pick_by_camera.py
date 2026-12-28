"""Plan marker-guided grasps and measure tolerance to pose errors in Scene v0.

Run scripts/pick_place.py to pick from a picture. This script's standalone check
perturbs a known pose in the fixed mechanism fixture without using a camera.
"""

import argparse
import contextlib
import io
from itertools import product

import mujoco as mj
import numpy as np
from pick_poc import BLOCK, PAN, execute, plan

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import load_model

READY = np.array(load_config()["posture_rad"]["ready"])
GRASPS = {
    "day6": {},
    "wider": {"opened": 0.70, "closed": 0.10, "shift": 0.008},
}


def joint_targets(arm, spot, long_side, goal, grasp, **placement):
    """Close the jaws on the short side. Take the direction that the wrist can reach."""
    reasons = []
    for turn in (-np.pi / 2, np.pi / 2):
        yaw = (long_side + turn + np.pi) % (2 * np.pi) - np.pi
        try:
            steps = plan(arm, spot, yaw, goal, **GRASPS[grasp], **placement)
            return [("unfold", 1.5, READY), *steps]
        except ValueError as reason:
            reasons.append(str(reason))
    raise ValueError("; ".join(reasons))


def tolerance() -> None:
    """Shift the believed pose of one block and see what works.

    The block lies in the middle of the reach, so that the joints do not end the test.
    """
    model = load_model()
    place = model.jnt_qposadr[model.body(BLOCK).jntadr[0]]
    spot = PAN + np.array([0.147, -0.064])
    yaw = -np.pi / 6  # where the jaws close
    along = np.array([np.cos(yaw), np.sin(yaw)])
    across = np.array([-along[1], along[0]])
    tests = {
        "jaw direction, mm, + to the moving jaw": (range(-12, 9), along / 1000, 0),
        "across it, mm": (range(-30, 31, 6), across / 1000, 0),
        "direction of the block, deg": (range(-36, 37, 3), 0, np.deg2rad(1)),
    }
    for (grasp, values), name in product(GRASPS.items(), tests):
        (steps, move, turn), works = tests[name], []
        for step in steps:
            data = mj.MjData(model)
            mj.mj_resetDataKeyframe(model, data, model.key("ready").id)
            data.qpos[place : place + 2] = spot
            mj.mj_forward(model, data)
            wrong = spot + step * np.asarray(move)
            with (
                contextlib.suppress(RuntimeError, ValueError),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                targets = plan(model, wrong, yaw + step * turn, **values)
                execute(model, data, targets)
                works.append(step)
        print(f"{grasp}, {name}: tried {steps[0]} to {steps[-1]}, works at {works}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tolerance",
        action="store_true",
        help="measure pose error tolerance (default)",
    )
    parser.parse_args()
    tolerance()
