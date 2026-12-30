"""Change the light of the room after the calibration and see what is still found.

The calibration of scripts/find_blocks.py runs once per layout, under the lamp of the
scene file. Then somebody knocks the camera, the light changes, and the robot looks
again in two ways. It uses only what it is sure about (SURE) and leaves the rest alone.

  one picture   the exposure and the colours stay as they were at the calibration
  adjusted      three exposures and the white balance. The white paper of the markers
                decides them (take_view in scripts/find_blocks.py).

The lights are in LIGHTS of scripts/find_blocks.py. Their brightness goes from 5 to 400
percent of the lamp. They also have the colour of a warm bulb or of a cold sky, a low
window at the side, a shadow that covers half of the desk, and sun that falls only on
the blocks. In the last two, the shade has another colour than the light. There some
things are left alone. The same happens to a block when the folded arm may hide more
than a quarter of its outline. The robot would have to look again from another posture.

Usage (from the repository root):
    uv run --locked python scripts/compare_lights.py
    uv run --locked python scripts/compare_lights.py --layouts 20
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from collections import defaultdict

import numpy as np
from find_blocks import (
    BINS,
    BLOCKS,
    LIGHTS,
    MAX_ERROR,
    SIZES,
    SURE,
    TAGS,
    World,
    arm_model,
    calibrate,
    choose_exposure,
    compare,
    find_bins,
    find_blocks,
    find_markers,
    look_again,
    take_view,
)

WAYS = "one picture", "adjusted"
TAG = "apriltag"


def look(world, desk, arm, picture, markers) -> np.ndarray:
    """Position error in mm of every object that the robot uses, then three counts.

    An object that it misses or is not sure about is NaN. The counts are the things that
    it uses although nothing is there, the things that it leaves alone, and the blocks
    among them that lie next to the arm.
    """
    if sum(number in desk for number in markers) < 2:
        return np.r_[np.full(len(BLOCKS) + len(BINS), np.nan), 0, 0, 0]
    camera = look_again(markers, desk)
    blocks = find_blocks(picture, camera, arm, world.joints(), SIZES)
    bins = find_bins(picture, camera)
    unsure = sum(item.confidence < SURE for item in blocks + bins)
    hidden = sum(item.confidence < SURE and item.covered for item in blocks)
    rows, extra = compare(
        world,
        [item for item in blocks if item.confidence >= SURE],
        [item for item in bins if item.confidence >= SURE],
        near=0.05,  # two blocks are at least 100 mm apart
    )
    return np.r_[rows[:, 0], extra, unsure, hidden]


def one_layout(seed, arm, table) -> None:
    shown = World(seed, card=True)
    _, desk, _, _ = calibrate(shown.move, shown.photo, shown.joints, arm, TAG)
    shown.close()
    world = World(seed, bump=True)
    usual, _, _ = choose_exposure(world.photo, TAG)
    for name in LIGHTS:
        world.set_light(name)
        picture = world.photo(exposure=usual)
        markers = find_markers(picture, TAGS[TAG])
        table[name, WAYS[0]].append(look(world, desk, arm, picture, markers))
        view = take_view(world.photo, TAG)
        rows = look(world, desk, arm, view.picture, view.markers)
        table[name, WAYS[1]].append(rows)
    world.close()
    print(f"layout {seed}: done")


def largest(values) -> str:
    return f"{np.nanmax(values):7.1f}" if np.isfinite(values).any() else "      -"


def report(table) -> None:
    """Print what was used in every light, and stop if the adjusted way fails."""
    print(f"{'light':24}{'way':14} blocks   max mm    bins   max mm  left alone")
    bad = []
    for (name, way), rows in table.items():
        rows, cut = np.array(rows), len(BLOCKS)
        blocks, bins = rows[:, :cut], rows[:, cut:-3]
        extra, alone, hidden = rows[:, -3:].sum(axis=0).astype(int)
        found = [f"{np.isfinite(x).sum():3}/{x.size:<3}" for x in (blocks, bins)]
        print(
            f"{name if way == WAYS[0] else '':24}{way:14}{found[0]}{largest(blocks)}"
            f"  {found[1]}{largest(bins)}{alone:12}"
            + (f"  {extra} invented" if extra else "")
        )
        missed = np.isnan(blocks).sum() > hidden or np.isnan(bins).any()
        missed = missed and not LIGHTS[name].sky_color
        wrong = extra or np.nanmax(rows[:, :-3]) > 1000 * MAX_ERROR
        if way == WAYS[1] and (wrong or missed):
            bad.append(name)
    if bad:
        raise RuntimeError(f"Something is missed or wrong in this light: {bad}")
    print("PASS everything that the robot uses is within 5 mm in every light")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=3, help="random layouts to try")
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    args = parser.parse_args()
    if args.layouts < 1:
        parser.error("--layouts must be at least 1")
    arm, table = arm_model(), defaultdict(list)
    for seed in range(args.first, args.first + args.layouts):
        one_layout(seed, arm, table)
    report(table)


if __name__ == "__main__":
    main()
