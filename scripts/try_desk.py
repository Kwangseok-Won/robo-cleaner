"""Look at the same layouts while one thing changes, see docs/one_mark.md.

One photograph of every layout and case: a tower beside three bins, some of them full.
What the robot tells is compared with the true places. Nothing moves.

  height  how high the phone hangs. It hangs right above its place, and nobody looks at
          its screen. So what does not fit into the photograph is missing.
  light   lamps of other sizes, and the sun beside the lamp of the room.
  thing   something that somebody left in every bin without a box.

In the last two a person hangs the phone and lays the sheet as in an episode.

A bin is found when it is told near its true place, otherwise it stands elsewhere. The
column wrong counts what must never happen: a bin that is called empty although it holds
a box or stands elsewhere.

Usage (from the repository root):
    uv run --locked python scripts/try_desk.py height
    uv run --locked python scripts/try_desk.py light --seeds 1000 1009 --workers 2
"""

import argparse
import csv
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from itertools import groupby
from pathlib import Path

import bin_layout
import compare_marks as marks
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
import plain_desk
from bin_errors import encoder

from robo_cleaner.io.sim import ArmView
from robo_cleaner.perception import perception

SETUP = pick.CONFIG["try_desk"]
RESULTS = Path("results/try_desk")
MIDDLE = np.array([plain_desk.PHONE["ahead_m"], 0, pick.DESK])  # of what the phone sees


def cases(kind):
    """The name of every case, and what is different in it."""
    if kind == "height":
        return [(f"{100 * high:.0f} cm", {"above": high}) for high in SETUP["height_m"]]
    if kind == "thing":
        things = SETUP["thing"]
        return [
            (f"{name}, gray {gray:g}", {"thing": (name, gray)}) for name, gray in things
        ]
    lamps = [(f"lamp {100 * wide:.0f} cm", {"lamp": wide}) for wide in SETUP["lamp_m"]]
    for way, high, share in SETUP["sun"]:
        name = f"sun from {way} deg, {high} deg high, {share:g} of the lamp"
        lamps.append((name, {"sun": (way, high, share)}))
    return lamps


# --- World: from here to the robot the code may use the truth. ---


def raise_phone(model, above):
    """The phone right above its place, at another height. A neck that is too short for
    that is left out of the scene."""
    view = model.camera("top")
    view.pos[2] = pick.DESK + above
    if plain_desk.neck(model) is None:
        model.body("phone").pos[:] = view.pos
        for name in plain_desk.NECK:
            model.geom(name).rgba[3] = 0
    else:
        plain_desk.hold_phone(model)


def furnish(seed, above=None, thing=None):
    """The compiled scene of a layout, and the layout itself."""
    layout, desk = bin_layout.draw(seed), plain_desk.PlainDesk()

    def leave(spec):
        for number in bins.BIN_IDS if thing else ():
            marks.add_thing(spec, number, *thing)

    model = bins.build(
        "apriltag", bins.BIN_IDS, True, False, layout.occupied, leave, desk
    )
    plain_desk.hang_phone(model)
    bin_layout.arrange(model, layout)
    if above:
        raise_phone(model, above)
    plain_desk.by_eye(model, layout, seed, phone=not above)
    if thing:
        marks.Study.place(model, layout)
    return model, layout


def add_sun(renderer, picture, way, high, share):
    """The picture with the sun beside the lamp. All of its light comes from one side,
    so its shadows end like a cut.

    way: where it stands, in degrees from the front of the robot to its left.
    high: how high, in degrees. share: how bright it is on the desk beside the lamp.
    """
    scene, (turn, up) = renderer.scene, np.deg2rad((way, high))
    there = np.array([np.cos(turn) * np.cos(up), np.sin(turn) * np.cos(up), np.sin(up)])
    for light in scene.lights[: scene.nlight]:
        light.diffuse[:] = light.ambient[:] = 0
    sun = next(one for one in scene.lights[: scene.nlight] if not one.headlight)
    sun.type = mj.mjtLightType.mjLIGHT_DIRECTIONAL
    sun.pos[:], sun.dir[:] = MIDDLE + SETUP["sun_away_m"] * there, -there
    sun.diffuse[:], sun.attenuation[:] = 1 / np.sin(up), (1, 0, 0)

    def bright(image):
        return np.percentile(image.max(axis=2), 75)

    alone, usual = renderer.render().astype(np.float32), bright(picture)
    both = picture + share * usual / max(bright(alone), 1) * alone
    return both * usual / bright(both)  # the phone shortens its exposure


def photograph(seed, sun=None, lamp=None, **change):
    """What the phone sees of a layout, what the joints tell, and the truth."""
    before = plain_desk.LAMP["side_m"]
    plain_desk.LAMP["side_m"] = lamp or before
    try:
        model, layout = furnish(seed, **change)
        data = bins.start(model)
        with mj.Renderer(model, *plain_desk.PlainDesk.size) as renderer:
            renderer.update_scene(data, camera="top")
            picture, gain = plain_desk.expose(renderer)
            if sun:
                picture = add_sun(renderer, picture, *sun)
        return plain_desk.as_photo(picture, gain), encoder(model, data), layout
    finally:
        plain_desk.LAMP["side_m"] = before


def compare(desk, layout):
    """How often the robot was right about the bins, by their true places."""
    row, off = Counter(), []
    for number, one in enumerate(desk.bins, 1):
        away = {
            true: np.linalg.norm(one.place[:2] - place[:2])
            for true, place in layout.bins.items()
        }
        true = min(away, key=away.get)
        off.append(away[true])
        near = away[true] <= SETUP["near_m"]
        row["found" if near else "elsewhere"] += 1
        if number in desk.empty:
            row["as_empty" if near and true not in layout.stored else "wrong"] += 1
    box = np.linalg.norm(desk.box[:2] - layout.tower[:2])
    row["bins_mm"], row["box_mm"] = 1000 * max(off, default=0), 1000 * box
    return row


# --- The robot: the photograph, the joints and what it knows of itself. ---


@cache
def own_view():
    """Its drawing of the arm. It needs a graphics context, so every process has one."""
    return ArmView()


def tell(photo, joints):
    area = plain_desk.default_workspace()
    edges = area.lower[:2], area.upper[:2]
    return perception.detect(photo, plain_desk.LENS, own_view().bend(joints), edges, 2)


# --- Results. ---

COUNTS = ["bins", "found", "elsewhere", "without_box", "as_empty", "wrong"]
COLUMNS = ["case", "seed", *COUNTS, "bins_mm", "box_mm", "reason"]


def look(job):
    """One row of the table."""
    name, change, seed = job
    photo, joints, layout = photograph(seed, **change)
    every, full = len(layout.bins), len(layout.stored)
    row = {"case": name, "seed": seed} | dict.fromkeys(COUNTS, 0)
    row |= {"bins": every, "without_box": every - full}
    try:
        told = compare(tell(photo, joints), layout)
    except ValueError as reason:  # the robot stops before it moves
        return row | {"reason": str(reason)}
    for name in ("bins_mm", "box_mm"):
        told[name] = f"{told[name]:.2f}"
    return row | told


def summary(rows):
    """One line for every case, in the order of the table."""
    lines = []
    for name, own in groupby(rows, key=lambda row: row["case"]):
        own = list(own)
        total = {column: sum(int(row[column]) for row in own) for column in COUNTS}
        far = max(
            (float(row["bins_mm"]) for row in own if row.get("bins_mm")), default=0
        )
        stops = Counter(row["reason"] for row in own if row.get("reason"))
        words = [
            f"{name:44}",
            f"looked {len(own) - stops.total()}/{len(own)}",
            f"found {total['found']}/{total['bins']}",
            f"called empty {total['as_empty']}/{total['without_box']}",
            f"wrongly empty {total['wrong']}",
            f"elsewhere {total['elsewhere']}",
            f"farthest {far:.1f} mm",
        ]
        lines.append("  ".join(words))
        lines += [f"    {count} x {reason}" for reason, count in stops.most_common()]
    return lines


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("kind", choices=("height", "light", "thing"))
    parser.add_argument("--seeds", type=int, nargs=2, default=SETUP["seeds"])
    parser.add_argument("--workers", type=int, default=os.process_cpu_count())
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    first, last = args.seeds
    jobs = [
        (name, change, seed)
        for name, change in cases(args.kind)
        for seed in range(first, last + 1)
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = list(pool.map(look, jobs))
    args.out.mkdir(parents=True, exist_ok=True)
    table = args.out / f"{args.kind}.csv"
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("\n".join(summary(rows)))
    print(f"table: {table}")


if __name__ == "__main__":
    main()
