"""Compare what one plain camera tells, step by step, and what a second view would add.

Every method gets the exact camera poses here, so the errors belong to the method. How a
real robot gets the camera pose is the subject of scripts/find_blocks.py. The steps ask
for less and less knowledge about the blocks:

  marker, height known    a 24 mm marker on each block, and the height of the block
  marker, its size only   the same marker. Its size in the picture gives the distance.
  known sizes             no marker. The outline of the coloured patch gives the place.
  unknown sizes           the outline again. The sides and the height are unknown too.
  camera at the front     unknown sizes, but the only camera looks down at 45 degrees
  both cameras            unknown sizes, one box that fits both pictures

The first four use the camera above the desk (top). The front camera is a trial: it is
not in the scene file, and nobody has decided to buy a second camera.

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/compare_views.py
    uv run --locked python scripts/compare_views.py --layouts 20
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from collections import defaultdict
from functools import partial
from itertools import permutations

import cv2
import mujoco as mj
import numpy as np
from find_blocks import (
    BLOCKS,
    CORNERS,
    DESK_TOP,
    FOVY,
    HUES,
    MARK,
    PAPER,
    SIZES,
    TAGS,
    VIEW,
    K,
    World,
    arm_in_picture,
    arm_model,
    camera_pose,
    find_outlines,
    fit_box,
    on_plane,
    print_marker,
    take_view,
    turn_between,
)

# Beyond the blocks, looking back at the robot. Lower down, blocks hide each other.
FRONT_FROM = np.array([0.61, 0.0, 0.88])  # metres
FRONT_TO = np.array([0.15, 0.0, 0.42])  # the middle of the blocks
SMALL = 0.024  # marker on a block, metres. The narrowest top is 35 mm wide.
FIRST_TAG = 11  # markers on the blocks. The desk markers have the numbers 1 to 4.
MARGIN = 1.25  # white card side by marker side


def add_front_camera(spec) -> None:
    ahead = (FRONT_TO - FRONT_FROM) / np.linalg.norm(FRONT_TO - FRONT_FROM)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    axes, quat = np.column_stack([right, np.cross(right, ahead), -ahead]), np.zeros(4)
    mj.mju_mat2Quat(quat, axes.ravel())
    spec.worldbody.add_camera(name="front", pos=FRONT_FROM, quat=quat, fovy=FOVY)


def add_tags(spec, dictionary) -> None:
    """Stick a marker on the top of every block, along its long side."""
    for tag, name in enumerate(BLOCKS, start=FIRST_TAG):
        print_marker(spec, f"tag{tag}", dictionary, tag, MARGIN)
        half, block = SMALL * MARGIN / 2, spec.geom(name).size
        if half > min(block[:2]):
            raise RuntimeError(f"The marker sticks out over the edge of {name}.")
        spec.body(name).add_geom(
            type=mj.mjtGeom.mjGEOM_BOX,
            size=[half, half, PAPER / 2],
            pos=[0, 0, block[2] + PAPER / 2],
            material=f"tag{tag}",
            mass=0,
            contype=0,
            conaffinity=0,
        )


def true_box(world, name) -> np.ndarray:
    """Place, direction of the long side, two sides and height of a block."""
    geom, half = world.data.geom(name), world.model.geom(name).size
    x, y = geom.xmat.reshape(3, 3)[:2, 0]
    return np.r_[geom.xpos[:2], np.arctan2(y, x), 2 * half]


def errors(truth, boxes) -> tuple:
    """Errors of the nearest box: place (mm), height (mm), direction (deg)."""
    if not len(boxes):
        return np.nan, np.nan, np.nan
    best = min(boxes, key=lambda box: np.linalg.norm(box[:2] - truth[:2]))
    yaw = best[2] if best[3] >= best[4] else best[2] + np.pi / 2
    square = truth[3] == truth[4]
    return (
        1000 * np.linalg.norm(best[:2] - truth[:2]),
        1000 * abs(best[5] - truth[5]),
        np.nan if square else turn_between(yaw, truth[2]),
    )


def with_outlines(seed, arm, table) -> None:
    world = World(seed, moved=False, extra=add_front_camera)
    joints, seen = world.joints(), {}
    for view in (VIEW, "front"):
        camera = camera_pose(world.data, view)
        mask = arm_in_picture(arm, joints, camera)
        picture = take_view(partial(world.photo, view), "apriltag").picture
        seen[view] = find_outlines(picture, camera, mask)
    truth = {name: true_box(world, name) for name in BLOCKS}
    world.close()
    for color in HUES:
        top, front = seen[VIEW][color], seen["front"][color]
        found = {
            "known sizes": [fit_box([patch], SIZES[color])[0] for patch in top],
            "unknown sizes": [fit_box([patch])[0] for patch in top],
            "camera at the front": [fit_box([patch])[0] for patch in front],
            "both cameras": pairs(top, front),
        }
        for method, boxes in found.items():
            for name in BLOCKS:
                if name.split("_")[1] == color:
                    table[method].append(errors(truth[name], boxes))


def pairs(top, front) -> list:
    """Boxes that fit both pictures. For two blocks of one colour, the best pairs."""
    if len(top) != len(front):
        return []
    fits = {
        (i, j): fit_box([a, b]) for i, a in enumerate(top) for j, b in enumerate(front)
    }
    orders = permutations(range(len(front)))
    best = min(orders, key=lambda o: sum(fits[pair][1] for pair in enumerate(o)))
    return [fits[pair][0] for pair in enumerate(best)]


def with_markers(seed, label, table) -> None:
    dictionary = TAGS[label]
    world = World(seed, moved=False, extra=lambda spec: add_tags(spec, dictionary))
    camera, found = world.camera(), take_view(world.photo, label).markers
    for tag, name in enumerate(BLOCKS, start=FIRST_TAG):
        truth, flat, sized = true_box(world, name), [], []
        if tag in found:
            face = DESK_TOP + truth[5] + PAPER
            corners = on_plane(camera, found[tag], face)
            x, y = corners[1, :2] - corners[0, :2]
            middle, yaw = corners[:, :2].mean(axis=0), np.arctan2(y, x)
            flat = [np.r_[middle, yaw, truth[3:]]]
            square = cv2.SOLVEPNP_IPPE_SQUARE
            _, turn, position = cv2.solvePnP(
                CORNERS * SMALL / MARK, found[tag], K, None, flags=square
            )
            x, y = (camera[:3, :3] @ cv2.Rodrigues(turn)[0])[:2, 0]
            middle = camera[:3, :3] @ position.ravel() + camera[:3, 3]
            height = middle[2] - PAPER - DESK_TOP
            sized = [np.r_[middle[:2], np.arctan2(y, x), truth[3:5], height]]
        table[f"marker, height known ({label})"].append(errors(truth, flat))
        table[f"marker, its size only ({label})"].append(errors(truth, sized))
    world.close()


def report(table) -> None:
    print(f"{'':44}place (mm)      height (mm)     direction (deg)")
    print(f"{'method':32} found   median    max   median    max   max")
    for method, rows in sorted(table.items(), key=lambda item: "marker" not in item[0]):
        place, height, turn = np.array(rows).T
        print(
            f"{method:32} {np.isfinite(place).sum():3}/{len(place):<3}"
            f" {np.nanmedian(place):7.2f} {np.nanmax(place):6.2f}"
            f" {np.nanmedian(height):8.2f} {np.nanmax(height):6.2f}"
            f" {np.nanmax(turn):7.2f}"
        )
    print("PASS all methods ran")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=5, help="random layouts to try")
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    args, arm, table = parser.parse_args(), arm_model(), defaultdict(list)
    for seed in range(args.first, args.first + args.layouts):
        for label in TAGS:
            with_markers(seed, label, table)
        with_outlines(seed, arm, table)
    report(table)


if __name__ == "__main__":
    main()
