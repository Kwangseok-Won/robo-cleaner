"""Put things that are not targets among the blocks and see how sure the robot is.

The robot must leave everything alone that is not a block. The worst case is a thing of
exactly the same colour, so here one block of every layout is replaced by another shape
with the colour of that block. scripts/find_blocks.py then fits the box of the known
size to every outline. The confidence is the share of the 48 directions in which the
outline fits within 1.5 pixels, after an offset of up to one pixel for soft edges. Below
SURE the robot does not pick.

Next to the folded arm the robot compares only the part of the outline that the arm
cannot hide, so the report counts these places apart. A sticky note with the colour of
a bin floor shows whether paper is taken for a bin. No thing stands inside another one.
The robot gets the exact camera pose here, so the numbers belong to the outlines alone.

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
    BINS,
    BLOCKS,
    LIGHTS,
    SIZES,
    SURE,
    World,
    arm_model,
    find_bins,
    find_blocks,
    in_picture,
    take_view,
)

BOX, ROUND = mj.mjtGeom.mjGEOM_BOX, mj.mjtGeom.mjGEOM_CYLINDER
BALL, PEN = mj.mjtGeom.mjGEOM_SPHERE, mj.mjtGeom.mjGEOM_CAPSULE
NOTE = "sticky note, colour of a bin, 76 mm"
# Parts of every thing: shape, half sizes, and the middle seen from the desk, metres.
THINGS = {
    "can, 60 x 90 mm": [(ROUND, (0.030, 0.045, 0), (0, 0, 0.045))],
    "small can on its side, 40 x 60 mm": [(ROUND, (0.020, 0.030, 0), (0, 0, 0.020))],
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
    NOTE: [(BOX, (0.038, 0.038, 0.0005), (0, 0, 0.0005))],
    "cube, 60 mm": [(BOX, (0.030, 0.030, 0.030), (0, 0, 0.030))],
    "cube, 40 mm": [(BOX, (0.020, 0.020, 0.020), (0, 0, 0.020))],
    # A block with another long side or another height, in millimetres.
    "block, 10 mm longer": (10, 0),
    "block, 5 mm longer": (5, 0),
    "block, 10 mm higher": (0, 10),
    "block, 10 mm lower": (0, -10),
}


ALIKE = (  # from above, a camera sees little or nothing of the difference
    "small can on its side, 40 x 60 mm",
    "block, 5 mm longer",
    "block, 10 mm higher",
    "block, 10 mm lower",
)


def replace(spec, name, thing) -> None:
    """Give one block another shape. It keeps its place, direction and colour."""
    geom, parts, color = spec.geom(name), THINGS[thing], name.split("_")[1]
    if thing == NOTE and color in BINS:
        geom.rgba = spec.geom(f"{BINS[color]}_floor").rgba
    half = np.array(geom.size)
    if isinstance(parts, tuple):
        size = half + np.array([parts[0], 0, parts[1]]) / 2000
        parts = [(BOX, size, (0, 0, size[2]))]
    for number, (shape, size, middle) in enumerate(parts):
        part = geom if number == 0 else spec.body(name).add_geom(rgba=geom.rgba)
        part.type, part.size = shape, size
        part.pos = np.array(middle) - [0, 0, half[2]]
        if shape in (PEN, ROUND) and size[0] == middle[2]:  # it lies on its side
            part.quat = [1, 0, 1, 0]


def stands_free(world, name) -> bool:
    """No real thing reaches into a bin, another block or the arm."""
    model, data, line = world.model, world.data, np.zeros(6)
    body = model.body(name).id
    for part in np.flatnonzero(model.geom_bodyid == body):
        away = np.linalg.norm(data.geom_xpos - data.geom_xpos[part], axis=1)
        near = away < model.geom_rbound + model.geom_rbound[part]
        others = (model.geom_bodyid > 0) & (model.geom_bodyid != body)
        for other in np.flatnonzero(near & others):
            if mj.mj_geomDistance(model, data, part, other, 0.01, line) <= 0:
                return False
    return True


def world_with(seed, thing, first):
    """The first block of the layout whose place has room for the thing."""
    for step in range(len(BLOCKS)):
        name = BLOCKS[(first + step) % len(BLOCKS)]
        world = World(seed, extra=lambda spec, n=name: replace(spec, n, thing))
        if stands_free(world, name):
            return world, name
        world.close()
    raise RuntimeError(f"Layout {seed} has no room for this thing: {thing}")


def confidences(world, arm) -> dict:
    """What is found closest to every block: its confidence, and 1 next to the arm."""
    view, camera = take_view(world.photo, "apriltag"), world.camera()
    found = find_blocks(view.picture, camera, arm, world.joints(), SIZES)
    found += find_bins(view.picture, camera)
    sure = {}
    for name in BLOCKS:
        true = in_picture(camera, world.data.body(name).xpos[None])[0]
        gaps = [
            (np.linalg.norm(in_picture(camera, item.center[None])[0] - true), item)
            for item in found
            if item.kind == name.split("_")[1]
        ]
        gap, item = min(gaps, key=lambda pair: pair[0], default=(np.inf, None))
        sure[name] = (item.confidence, item.covered) if gap < 50 else (0.0, False)
    return sure


def summary(values) -> str:
    """Lowest and highest confidence, and how many of them the robot would use."""
    if not len(values):
        return f"{'-':>24}"
    taken = f"{(values >= SURE).sum()} of {len(values)}"
    return f"{values.min():6.2f} -{values.max():5.2f}{taken:>12}"


def report(blocks, things) -> None:
    print(f"{'':36}  away from the arm       next to the folded arm")
    print(f"{'':36}  confidence       used   confidence       used")
    for label, rows in [("blocks", blocks), *things.items()]:
        values, near = np.array(rows, float).T
        print(f"{label:36}{summary(values[near == 0])}{summary(values[near == 1])}")
    taken = [
        thing
        for thing, rows in things.items()
        if thing not in ALIKE and any(sure >= SURE and not near for sure, near in rows)
    ]
    if taken:
        raise RuntimeError(f"The robot would use this, away from the arm: {taken}")
    if min(sure for sure, near in blocks if not near) < SURE:
        raise RuntimeError("The robot would leave a block alone, away from the arm.")
    print(f"PASS away from the arm, {SURE} separates the blocks from other shapes")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=2, help="random layouts to try")
    args, arm = parser.parse_args(), arm_model()
    blocks, things = [], defaultdict(list)
    for seed in range(args.layouts):
        world = World(seed)
        for name, light in LIGHTS.items():
            if (
                not light.sky_color
            ):  # two colours at once: see scripts/compare_lights.py
                world.set_light(name)
                blocks += confidences(world, arm).values()
        world.close()
        for number, thing in enumerate(THINGS):
            world, name = world_with(seed, thing, seed + number)
            things[thing].append(confidences(world, arm)[name])
            world.close()
        print(f"layout {seed}: done")
    report(blocks, things)


if __name__ == "__main__":
    main()
