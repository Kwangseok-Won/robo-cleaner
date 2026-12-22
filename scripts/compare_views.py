"""Compare ways to turn pictures into positions: depth, two views, markers on objects.

Every method gets the exact camera poses here, so the errors belong to the method. How a
real robot gets the camera pose is the subject of scripts/find_blocks.py.

  depth, one view         scripts/find_blocks.py: colour, and depth keeps the top face
  one view, known height  the centre of the coloured patch at half the block's height
  two views, patches      triangulate the centres of the same patch in both pictures
  marker, one view        pose of a 24 mm marker on the block from its corners (PnP)
  marker, two views       triangulate the same four corners in both pictures

The second camera stands in front of the arm, 0.46 m above the desk, and looks at the
blocks. The blocks lie at random (docs/scene.md).

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/compare_views.py
    uv run --locked python scripts/compare_views.py --layouts 10
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from collections import defaultdict
from itertools import permutations

import cv2
import mujoco as mj
import numpy as np
from find_blocks import (
    BLOCKS,
    CORNERS,
    FOVY,
    HUES,
    MARK,
    MIN_PIXELS,
    K,
    World,
    find_markers,
    find_objects,
    print_marker,
)

SIDE_FROM = np.array([0.56, 0.0, 0.86])  # second camera, metres
SIDE_TO = np.array([0.17, 0.0, 0.42])
SMALL = 0.024  # marker on a block, metres. The narrowest top is 35 mm wide.
FIRST_TAG = 11  # markers on the blocks. The desk markers have the numbers 1 to 4.
MARGIN = 1.25  # white card side by marker side
DICTIONARIES = {
    "ArUco 4x4_50": cv2.aruco.DICT_4X4_50,
    "AprilTag 36h11": cv2.aruco.DICT_APRILTAG_36h11,
}


def add_side_camera(spec) -> None:
    ahead = (SIDE_TO - SIDE_FROM) / np.linalg.norm(SIDE_TO - SIDE_FROM)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    axes, quat = np.column_stack([right, np.cross(right, ahead), -ahead]), np.zeros(4)
    mj.mju_mat2Quat(quat, axes.ravel())
    spec.worldbody.add_camera(name="side", pos=SIDE_FROM, quat=quat, fovy=FOVY)


def add_tags(spec, dictionary) -> None:
    add_side_camera(spec)
    for tag, name in enumerate(BLOCKS, start=FIRST_TAG):
        print_marker(spec, f"tag{tag}", dictionary, tag, MARGIN)
        half = SMALL * MARGIN / 2
        spec.body(name).add_geom(
            type=mj.mjtGeom.mjGEOM_BOX,
            size=[half, half, 0.0002],
            pos=[0, 0, spec.geom(name).size[2]],
            material=f"tag{tag}",
            mass=0,
            contype=0,
            conaffinity=0,
        )


def patches(photo) -> dict:
    """Centres in pixels of the coloured patches, sides of the blocks included."""
    hue, saturation, value = cv2.split(cv2.cvtColor(photo, cv2.COLOR_RGB2HSV))
    centers = {}
    for name, ranges in HUES.items():
        tint = np.logical_or.reduce([(hue >= a) & (hue <= b) for a, b in ranges])
        mask = (tint & (saturation >= 140) & (value >= 30)).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5)))
        _, _, stats, middle = cv2.connectedComponentsWithStats(mask)
        large = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= MIN_PIXELS) + 1
        centers[name] = middle[large]
    return centers


def on_plane(camera, pixel, height):
    """Where the line of sight of a pixel meets a level plane."""
    ray = camera[:3, :3] @ np.linalg.solve(K, [*pixel, 1])
    return camera[:3, 3] + ray * (height - camera[2, 3]) / ray[2]


def triangulate(cameras, pixels):
    """The point that both lines of sight agree on best."""
    rows = []
    for camera, (u, v) in zip(cameras, pixels, strict=True):
        view = K @ np.linalg.inv(camera)[:3]
        rows += [u * view[2] - view[0], v * view[2] - view[1]]
    point = np.linalg.svd(np.array(rows))[2][-1]
    return point[:3] / point[3]


def without_markers(seed, errors) -> None:
    world = World(seed, moved=False, extra=add_side_camera)
    cameras = world.camera("top"), world.camera("side")
    truth = {name: world.data.geom(name).xpos.copy() for name in BLOCKS}
    top, side = patches(world.photo("top")), patches(world.photo("side"))
    blocks, _ = find_objects(world.photo(), world.distance(), cameras[0])
    world.close()
    for color in HUES:
        same = [name for name in BLOCKS if name.split("_")[1] == color]
        found = [block.center for block in blocks if block.kind == color]
        if len(top[color]) == len(same):
            plane = truth[same[0]][2]
            single = [on_plane(cameras[0], pixel, plane) for pixel in top[color]]
        else:
            single = []
        pairs = []
        if len(top[color]) == len(side[color]) == len(same):
            # Two red blocks: take the pairing whose lines of sight meet at desk height.
            options = [
                [
                    triangulate(cameras, (top[color][i], side[color][j]))
                    for i, j in enumerate(order)
                ]
                for order in permutations(range(len(same)))
            ]
            pairs = min(
                options, key=lambda points: sum(abs(p[2] - 0.42) for p in points)
            )
        for method, points in (
            ("depth, one view", found),
            ("one view, known height", single),
            ("two views, patches", pairs),
        ):
            for name in same:
                errors[method].append(nearest(points, truth[name]))


def nearest(points, truth):
    """Level and vertical error in mm of the nearest point, NaN when there is none."""
    if not len(points):
        return np.nan, np.nan
    best = min(points, key=lambda point: np.linalg.norm(point[:2] - truth[:2]))
    return 1000 * np.linalg.norm(best[:2] - truth[:2]), 1000 * abs(best[2] - truth[2])


def with_markers(seed, label, errors) -> None:
    dictionary = DICTIONARIES[label]
    world = World(seed, moved=False, extra=lambda spec: add_tags(spec, dictionary))
    cameras = world.camera("top"), world.camera("side")
    top = find_markers(world.photo("top"), dictionary)
    side = find_markers(world.photo("side"), dictionary)
    for tag, name in enumerate(BLOCKS, start=FIRST_TAG):
        face = world.data.geom(name).xpos.copy()
        face[2] += world.model.geom(name).size[2]
        one = two = []
        if tag in top:
            corners, square = CORNERS * SMALL / MARK, cv2.SOLVEPNP_IPPE_SQUARE
            _, _, position = cv2.solvePnP(corners, top[tag], K, None, flags=square)
            one = [cameras[0][:3, :3] @ position.ravel() + cameras[0][:3, 3]]
        if tag in top and tag in side:
            corners = zip(top[tag], side[tag], strict=True)
            two = [np.mean([triangulate(cameras, pair) for pair in corners], axis=0)]
        errors[f"{label}, one view"].append(nearest(one, face))
        errors[f"{label}, two views"].append(nearest(two, face))
    world.close()


def one_layout(seed, errors) -> None:
    without_markers(seed, errors)
    for label in DICTIONARIES:
        with_markers(seed, label, errors)


def report(errors) -> None:
    print(
        "method                       found    level error (mm)   vertical error (mm)"
    )
    print("                                       median     max      median     max")
    for method, rows in errors.items():
        level, vertical = np.array(rows).T
        print(
            f"{method:26} {np.isfinite(level).sum():3}/{len(level):<3}"
            f" {np.nanmedian(level):8.2f} {np.nanmax(level):8.2f}"
            f" {np.nanmedian(vertical):10.2f} {np.nanmax(vertical):8.2f}"
        )
    print("PASS all methods ran")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=5, help="random layouts to try")
    args, errors = parser.parse_args(), defaultdict(list)
    for seed in range(args.layouts):
        one_layout(seed, errors)
    report(errors)


if __name__ == "__main__":
    main()
