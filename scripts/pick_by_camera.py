"""Pick one red block and put it into the red bin with poses that the camera found.

The motion and the check are those of scripts/pick_poc.py. Only the source of the poses
differs. In every layout blocks and bins lie somewhere else, and the camera is up to
20 mm and 2 degrees per axis away from the pose that the scene file gives. After the
calibration somebody knocks the camera by up to 10 mm and 1 degree per axis. Block and
bin come from one look of the camera (pictures with three exposures).
scripts/find_blocks.py explains the four ways to read it:

  scene file      the camera pose in the scene file, as if it hung exactly there
  card once       the camera pose from the marker card, once, before the knock
  desk markers    the camera pose from the markers on the desk, in the same look
  unknown sizes   the same, but nobody told the robot how large the blocks are

Only layouts that this motion solves with the true poses count. The true poses are what
scripts/pick_poc.py uses. No real robot can read them.

Usage (from the repository root):
    uv run --locked python scripts/pick_by_camera.py
    uv run --locked python scripts/pick_by_camera.py --layouts 20 --grasp wider
    uv run --locked python scripts/pick_by_camera.py --tolerance
The first two draw pictures, so they need a graphics context (scripts/find_blocks.py).
The last one draws nothing. It gives a block a wrong position on purpose and prints how
much error each grasp survives.
"""

import argparse
import contextlib
import io
from itertools import product

import mujoco as mj
import numpy as np
from find_blocks import (
    BLOCKS,
    LIGHTS,
    MAIN,
    PAN,
    SURE,
    TAGS,
    WAYS,
    World,
    arm_model,
    calibrate,
    find_bins,
    find_blocks,
    look_again,
    planned_camera,
    take_view,
)
from pick_poc import Workspace, execute, plan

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


def true_red_blocks(world) -> dict:
    """Spot and long side of the red blocks. Only the truth and the check use it.

    A pick that starts from a picture needs it for one thing: to know which block the
    check has to watch.
    """
    reds = {}
    for name in BLOCKS:
        if name.startswith("block_red"):
            geom = world.data.geom(name)
            x, y = geom.xmat.reshape(3, 3)[:2, 0]
            reds[name] = geom.xpos[:2].copy(), np.arctan2(y, x)
    return reds


def attempt(world, arm, reds, goal, grasp) -> str:
    """Pick the nearest red block in reach. Returns "ok" or what went wrong."""
    workspace = Workspace.from_model(world.model)
    for spot, long_side in sorted(reds, key=lambda red: np.linalg.norm(red[0] - PAN)):
        with contextlib.suppress(ValueError):
            steps = joint_targets(
                arm, spot, long_side, goal, grasp, workspace=workspace
            )
            break
    else:
        return "no red block in reach"
    true = true_red_blocks(world)
    name = min(true, key=lambda name: np.linalg.norm(true[name][0] - spot))
    real = [(stage, time, joints + world.zero) for stage, time, joints in steps]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            execute(world.model, world.data, real, name)
    except (RuntimeError, ValueError) as reason:
        return str(reason).split(" at ")[0].split(": [")[0]
    return "ok"


def with_true_poses(world, arm, grasp) -> str:
    goal = world.data.body("bin_red").xpos[:2].copy()
    return attempt(world, arm, true_red_blocks(world).values(), goal, grasp)


def with_camera(world, arm, blocks, bins, grasp) -> str:
    seen = [block for block in blocks if block.kind == "red"]
    reds = [(b.center[:2], b.yaw) for b in seen if b.confidence >= SURE]
    goals = [b.center[:2] for b in bins if b.kind == "red" and b.confidence >= SURE]
    if not goals:
        return "not sure about any red bin"
    if seen and not reds:
        return "not sure about any red block"
    return attempt(world, arm, reds, goals[0], grasp)


def tolerance() -> None:
    """Shift the believed pose of one block and see what works.

    The block lies in the middle of the reach, so that the joints do not end the test.
    """
    model = load_model()
    place = model.jnt_qposadr[model.body("block_red_1").jntadr[0]]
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


def one_layout(seed, arm, args):
    """What happened for every way, or why the true poses do not solve the layout."""
    kind = {"zero_deg": args.zero, "light": args.light}
    world = World(seed, args.tag, bump=True, **kind)
    reason = with_true_poses(world, arm, args.grasp)
    if reason != "ok":
        world.close()
        return reason
    world.start("standby")
    view, joints = take_view(world.photo, args.tag), world.joints()
    world.close()
    shown = World(seed, args.tag, card=True, **kind)
    mounted, desk, _, _ = calibrate(
        shown.move, shown.photo, shown.joints, arm, args.tag
    )
    shown.close()
    poses, result = {"scene file": planned_camera(), "card once": mounted}, {}
    poses["desk markers"] = look_again(view.markers, desk)
    for way, (source, sizes) in WAYS.items():
        blocks = find_blocks(view.picture, poses[source], arm, joints, sizes)
        bins = find_bins(view.picture, poses[source])
        world.start("standby")
        result[way] = with_camera(world, arm, blocks, bins, args.grasp)
    print(f"layout {seed}: " + "; ".join(f"{w}: {end}" for w, end in result.items()))
    return result


def report(results, strict=True) -> None:
    solved = [result for result in results if isinstance(result, dict)]
    skipped = [result for result in results if isinstance(result, str)]
    for reason in sorted(set(skipped)):
        print(f"not counted, {skipped.count(reason)} layouts, true poses: {reason}")
    score = {way: sum(result[way] == "ok" for result in solved) for way in WAYS}
    for way in WAYS:
        print(f"{way:27} {score[way]}/{len(solved)} picked and placed")
    if not strict:
        print("Counted only, because the joints were given a zero error on purpose")
        return
    if score[MAIN] < len(solved):
        raise RuntimeError("A layout that the true poses solve failed with the camera.")
    print("PASS one red block per layout, seen by one plain camera")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--layouts",
        type=int,
        default=5,
        help="layouts to try that this motion can solve",
    )
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    parser.add_argument("--tag", choices=TAGS, default="apriltag")
    parser.add_argument("--grasp", choices=GRASPS, default="day6")
    parser.add_argument("--light", choices=LIGHTS, default="lamp")
    parser.add_argument(
        "--zero", type=float, default=0.0, help="joint zero errors, std dev in deg"
    )
    parser.add_argument(
        "--tolerance", action="store_true", help="wrong poses on purpose"
    )
    args = parser.parse_args()
    if args.tolerance:
        tolerance()
        return
    arm, seed, results = arm_model(READY), args.first, []
    while sum(isinstance(result, dict) for result in results) < args.layouts:
        results.append(one_layout(seed, arm, args))
        seed += 1
    report(results, strict=args.zero == 0)


if __name__ == "__main__":
    main()
