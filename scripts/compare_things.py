"""Put things that are not targets among the blocks and see how sure the robot is.

The robot must leave everything alone that is not a block. The worst case is a thing of
exactly the same colour, so here one block of every layout is replaced by another shape
with the colour of that block. scripts/find_blocks.py then fits the box of the known
size to every outline. The confidence is the share of the 48 directions in which the
outline fits within 1.5 pixels. Below SURE the robot does not pick.

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/compare_things.py
    uv run --locked python scripts/compare_things.py --layouts 10
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from collections import defaultdict

import mujoco as mj
import numpy as np
from find_blocks import (
    BLOCKS,
    LIGHTS,
    SIZES,
    SURE,
    World,
    arm_model,
    find_blocks,
    in_picture,
    take_view,
)

BOX, ROUND = mj.mjtGeom.mjGEOM_BOX, mj.mjtGeom.mjGEOM_CYLINDER
BALL, PEN = mj.mjtGeom.mjGEOM_SPHERE, mj.mjtGeom.mjGEOM_CAPSULE
# Parts of every thing: shape, half sizes, and the middle seen from the desk, metres.
THINGS = {
    "can, 60 x 90 mm": [(ROUND, (0.030, 0.045, 0), (0, 0, 0.045))],
    "lid, 70 x 15 mm": [(ROUND, (0.035, 0.0075, 0), (0, 0, 0.0075))],
    "ball, 60 mm": [(BALL, (0.030, 0, 0), (0, 0, 0.030))],
    "ball, 40 mm": [(BALL, (0.020, 0, 0), (0, 0, 0.020))],
    "mug with a handle": [
        (ROUND, (0.035, 0.030, 0), (0, 0, 0.030)),
        (BOX, (0.012, 0.005, 0.018), (0.045, 0, 0.030)),
    ],
    "pen, 130 mm": [(PEN, (0.010, 0.055, 0), (0, 0, 0.010))],
    "phone, 140 x 70 x 20 mm": [(BOX, (0.070, 0.035, 0.010), (0, 0, 0.010))],
    "L shape": [
        (BOX, (0.030, 0.012, 0.020), (0, 0, 0.020)),
        (BOX, (0.012, 0.025, 0.020), (-0.018, 0.030, 0.020)),
    ],
    "cross": [
        (BOX, (0.035, 0.010, 0.015), (0, 0, 0.015)),
        (BOX, (0.010, 0.035, 0.015), (0, 0, 0.015)),
    ],
    "cube, 60 mm": [(BOX, (0.030, 0.030, 0.030), (0, 0, 0.030))],
    "cube, 40 mm": [(BOX, (0.020, 0.020, 0.020), (0, 0, 0.020))],
    # A block with another long side or another height, in millimetres.
    "block, 10 mm longer": (10, 0),
    "block, 5 mm longer": (5, 0),
    "block, 10 mm higher": (0, 10),
    "block, 10 mm lower": (0, -10),
}


def replace(spec, name, thing) -> None:
    """Give one block another shape. It keeps its place, direction and colour."""
    geom, parts = spec.geom(name), THINGS[thing]
    half = np.array(geom.size)
    if isinstance(parts, tuple):
        size = half + np.array([parts[0], 0, parts[1]]) / 2000
        parts = [(BOX, size, (0, 0, size[2]))]
    for number, (shape, size, middle) in enumerate(parts):
        part = geom if number == 0 else spec.body(name).add_geom(rgba=geom.rgba)
        part.type, part.size = shape, size
        part.pos = np.array(middle) - [0, 0, half[2]]
        if shape == PEN:
            part.quat = [1, 0, 1, 0]


def confidences(world, arm) -> dict:
    """Confidence of the found thing that lies closest to every block of the layout."""
    view, camera = take_view(world.photo, "apriltag"), world.camera()
    found = find_blocks(view.picture, camera, arm, world.joints(), SIZES)
    sure = {}
    for name in BLOCKS:
        true = in_picture(camera, world.data.body(name).xpos[None])[0]
        gaps = [
            (np.linalg.norm(in_picture(camera, item.center[None])[0] - true), item)
            for item in found
            if item.kind == name.split("_")[1]
        ]
        gap, item = min(gaps, key=lambda pair: pair[0], default=(np.inf, None))
        sure[name] = item.confidence if gap < 50 else 0.0
    return sure


def report(blocks, things) -> None:
    print(f"{'':28} seen   lowest  highest confidence   taken for a block")
    for label, values in [("blocks", blocks), *things.items()]:
        values = np.array(values)
        taken = f"{(values >= SURE).sum():3} of {len(values)}"
        numbers = f"{len(values):5}{values.min():9.2f}{values.max():9.2f}"
        print(f"{label:28}{numbers}{taken:>25}")
    if min(blocks) < SURE:
        raise RuntimeError("The robot would leave a real block alone.")
    print(f"PASS every real block is at least {SURE} sure")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=2, help="random layouts to try")
    args, arm = parser.parse_args(), arm_model()
    blocks, things = [], defaultdict(list)
    for seed in range(args.layouts):
        world = World(seed)
        for light in LIGHTS:
            world.set_light(light)
            blocks += confidences(world, arm).values()
        world.close()
        for number, thing in enumerate(THINGS):
            name = BLOCKS[(seed + number) % len(BLOCKS)]
            world = World(seed, extra=lambda spec, n=name, t=thing: replace(spec, n, t))
            things[thing].append(confidences(world, arm)[name])
            world.close()
        print(f"layout {seed}: done")
    report(blocks, things)


if __name__ == "__main__":
    main()
