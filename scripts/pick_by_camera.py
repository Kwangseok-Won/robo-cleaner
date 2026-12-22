"""Pick one red block and put it into the red bin with poses that the camera found.

The motion and the check are those of scripts/pick_poc.py. Only the source of the poses
differs. In every layout the blocks lie somewhere else, and the top camera is up to
20 mm and 2 degrees per axis away from the pose that the scene file gives. After the
calibration somebody knocks the camera by up to 10 mm and 1 degree per axis. Block and
bin come from the picture. The pose of the camera comes from one of three sources:

  scene file    the pose in the scene file, as if the camera hung exactly there
  card once     the marker card, once, before the knock
  desk markers  the markers on the desk, in the same picture as the block

Only layouts that this motion solves with the true poses count. The true poses are what
scripts/pick_poc.py uses. No real robot can read them.

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/pick_by_camera.py
    uv run --locked python scripts/pick_by_camera.py --layouts 20 --zero 0.5
    uv run --locked python scripts/pick_by_camera.py --tolerance
The first two draw pictures, so they need a graphics context (scripts/find_blocks.py).
The last one draws nothing. It gives the fixed layout of the scene file a wrong position
on purpose and prints how much error the grasp survives.
"""

import argparse
import contextlib
import io
from itertools import product

import mujoco as mj
import numpy as np
from check_scene import DEFAULT_SCENE
from find_blocks import (
    BLOCKS,
    PAN,
    SOURCES,
    TAGS,
    World,
    arm_model,
    calibrate,
    find_objects,
    look_again,
    planned_camera,
)
from pick_poc import execute, plan

READY = np.array([0, -0.22, 0.32, 1.47, 0, 1.0])  # jaws down and open, in front
REACH = (
    0.135,
    0.205,
)  # radius where the lift to 480 mm works (docs/mechanism.md), metres
OUT_OF_REACH = "no red block in reach"
GRASPS = {
    "day 6 grasp": {},
    "wider grasp": {"opened": 0.70, "closed": 0.10, "shift": 0.008, "lift": 0.475},
}


def nearest_in_reach(spots):
    """Index of the spot nearest to the arm among those in reach, or None."""
    radius = [np.linalg.norm(spot - PAN) for spot in spots]
    ready = [(r, i) for i, r in enumerate(radius) if REACH[0] <= r <= REACH[1]]
    return min(ready)[1] if ready else None


def joint_targets(arm, spot, long_side, goal):
    """Close the jaws on the short side. Take the direction that the wrist can reach."""
    reasons = []
    for turn in (-np.pi / 2, np.pi / 2):
        yaw = (long_side + turn + np.pi) % (2 * np.pi) - np.pi
        try:
            return [("unfold", 1.5, READY), *plan(arm, spot, yaw, goal)]
        except ValueError as reason:
            reasons.append(str(reason))
    raise ValueError("; ".join(reasons))


def true_red_blocks(world):
    """Name, spot and long side of the red blocks. The camera sources never use them."""
    reds = []
    for name in BLOCKS:
        if name.startswith("block_red"):
            geom = world.data.geom(name)
            x, y = geom.xmat.reshape(3, 3)[:2, 0]
            reds.append((name, geom.xpos[:2].copy(), np.arctan2(y, x)))
    return reds


def attempt(world, arm, choice) -> str:
    """One pick from the folded posture. Returns "ok" or the reason of the failure."""
    if choice is None:
        return OUT_OF_REACH
    spot, long_side, goal = choice
    names, spots, _ = zip(*true_red_blocks(world), strict=True)
    name = names[int(np.argmin([np.linalg.norm(other - spot) for other in spots]))]
    try:
        steps = joint_targets(arm, spot, long_side, goal)
        real = [(stage, time, joints + world.zero) for stage, time, joints in steps]
        with contextlib.redirect_stdout(io.StringIO()):
            execute(world.model, world.data, real, name)
    except (RuntimeError, ValueError) as reason:
        return str(reason).split(" at ")[0].split(": [")[0]
    return "ok"


def with_true_poses(world, arm) -> str:
    _, spots, sides = zip(*true_red_blocks(world), strict=True)
    index = nearest_in_reach(spots)
    goal = world.data.body("bin_red").xpos[:2].copy()
    choice = None if index is None else (spots[index], sides[index], goal)
    return attempt(world, arm, choice)


def with_camera(world, arm, photo, depth, camera) -> str:
    if camera is None:
        return "too few desk markers in the picture"
    blocks, bins = find_objects(photo, depth, camera)
    reds = [block for block in blocks if block.kind == "red"]
    goals = [item.center[:2] for item in bins if item.kind == "red"]
    index = nearest_in_reach([block.center[:2] for block in reds])
    if index is None:
        return OUT_OF_REACH
    if not goals:
        return "no red bin found"
    return attempt(world, arm, (reds[index].center[:2], reds[index].yaw, goals[0]))


def tolerance() -> None:
    """Shift the believed pose of the block in the fixed layout and see what works."""
    model = mj.MjModel.from_xml_path(str(DEFAULT_SCENE))
    spot, yaw = np.array([0.165, -0.055]), -np.pi / 6  # yaw: where the jaws close
    along = np.array([np.cos(yaw), np.sin(yaw)])
    across = np.array([-along[1], along[0]])
    tests = {
        "along the closing direction, mm": (range(-12, 9), along / 1000, 0),
        "across it, mm": (range(-16, 17, 4), across / 1000, 0),
        "direction of the block, deg": (range(-30, 31, 3), 0, np.deg2rad(1)),
    }
    for (grasp, values), name in product(GRASPS.items(), tests):
        (steps, move, turn), works = tests[name], []
        for step in steps:
            data = mj.MjData(model)
            mj.mj_resetDataKeyframe(model, data, model.key("ready").id)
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
    """What happened for every source, or why the true poses do not solve the layout."""
    world = World(seed, args.tag, bump=True, zero_deg=args.zero)
    reason = with_true_poses(world, arm)
    if reason != "ok":
        world.close()
        return reason
    world.start("standby")
    photo, depth = world.photo(), world.distance()
    world.close()
    mounted = World(seed, args.tag, card=True, zero_deg=args.zero)
    camera, desk, _, _ = calibrate(mounted, arm, args.tag)
    mounted.close()
    poses, result = (planned_camera(), camera, look_again(photo, desk, args.tag)), {}
    for source, pose in zip(SOURCES, poses, strict=True):
        world.start("standby")
        result[source] = with_camera(world, arm, photo, depth, pose)
    print(f"layout {seed}: " + ", ".join(f"{k}: {v}" for k, v in result.items()))
    return result


def report(results, strict=True) -> None:
    solved = [result for result in results if isinstance(result, dict)]
    skipped = [result for result in results if isinstance(result, str)]
    for reason in sorted(set(skipped)):
        print(f"not counted, {skipped.count(reason)} layouts, true poses: {reason}")
    score = {s: sum(result[s] == "ok" for result in solved) for s in SOURCES}
    for source in SOURCES:
        print(f"{source:12} {score[source]}/{len(solved)} picked and placed")
    if not strict:
        print("Counted only, because the joints were given a zero error on purpose")
        return
    if score["desk markers"] < len(solved):
        raise RuntimeError("A layout that the true poses solve failed with the camera.")
    print("PASS one red block per layout, seen by the camera only")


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
    parser.add_argument("--zero", type=float, default=0.0, help="joint zero error, deg")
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
