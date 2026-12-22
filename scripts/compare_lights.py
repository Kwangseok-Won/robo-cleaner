"""Change the light of the room after the calibration and see what is still found.

The calibration of scripts/find_blocks.py runs once per layout, under the lamp of the
scene file. Then somebody knocks the camera, the light changes, and the robot looks
again in two ways:

  one picture   the exposure and the colours stay as they were at the calibration
  adjusted      exposure, white balance and a longer picture for the shade. The white
                paper of the markers decides them (take_view in scripts/find_blocks.py).

The lights are in LIGHTS of scripts/find_blocks.py. Their brightness goes from 5 to 400
percent of the lamp. They also have the colour of a warm bulb or of a cold sky, a low
window at the side, and a shadow that covers half of the desk.

Usage (from the repository root, after scripts/fetch_model.py):
    uv run --locked python scripts/compare_lights.py
    uv run --locked python scripts/compare_lights.py --layouts 20
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from collections import defaultdict

import numpy as np
from find_blocks import (
    BLOCKS,
    LIGHTS,
    MAX_ERROR,
    SIZES,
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
    """Position error in mm of every object (NaN if missed), then two counts.

    The counts are the invented objects and the lowest confidence of a block.
    """
    missed = np.r_[np.full(len(BLOCKS) + 2, np.nan), 0, np.nan]
    if sum(number in desk for number in markers) < 2:
        return missed
    camera = look_again(markers, desk)
    blocks = find_blocks(picture, camera, arm, world.joints(), SIZES)
    rows, extra = compare(world, blocks, find_bins(picture, camera))
    return np.r_[rows[:, 0], extra, min((b.confidence for b in blocks), default=np.nan)]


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
    """Print what was found in every light, and stop if the adjusted way fails."""
    print(f"{'light':20}{'way':14} blocks   max mm    bins   max mm  confidence")
    wrong = []
    for (name, way), rows in table.items():
        rows, cut = np.array(rows), len(BLOCKS)
        blocks, bins, extra = rows[:, :cut], rows[:, cut:-2], int(rows[:, -2].sum())
        found = [f"{np.isfinite(x).sum():3}/{x.size:<3}" for x in (blocks, bins)]
        sure = np.nanmin(rows[:, -1]) if np.isfinite(rows[:, -1]).any() else 0
        print(
            f"{name if way == WAYS[0] else '':20}{way:14}{found[0]}{largest(blocks)}"
            f"  {found[1]}{largest(bins)}{sure:12.2f}"
            + (f"  {extra} invented" if extra else "")
        )
        errors = rows[:, :-2]
        bad = extra or np.isnan(errors).any() or np.nanmax(errors) > 1000 * MAX_ERROR
        if way == WAYS[1] and bad:
            wrong.append(name)
    if wrong:
        raise RuntimeError(f"Something is missed or wrong in this light: {wrong}")
    print("PASS every object within 5 mm in every light")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--layouts", type=int, default=3, help="random layouts to try")
    parser.add_argument("--first", type=int, default=0, help="seed of the first layout")
    args, arm, table = parser.parse_args(), arm_model(), defaultdict(list)
    for seed in range(args.first, args.first + args.layouts):
        one_layout(seed, arm, table)
    report(table)


if __name__ == "__main__":
    main()
