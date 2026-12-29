"""Find the part of the photographs that lost its sharp edges.

Every episode leaves its photograph in results/runs/. The prints on the desk and on the
bins give hard black and white edges at about the same places in all of them. Dirt on
the lens softens them in one part of the picture, whatever lies there. Tiles divide the
picture, columns A to H and rows 1 to 6. The first twelve pictures give the usual
sharpness of every tile.

BLURRED: two tiles side by side are soft, so it is the lens. A single soft tile is only
named, because a box may cover the print there or a marker may be dirty.
docs/ops_report.md shows an example.

Usage (from the repository root):
    uv run --locked python scripts/watch_pictures.py
    uv run --locked python scripts/watch_pictures.py --usual 13 24 --out results/w.csv
"""

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.run import RUNS

WATCH = load_config()["picture_watch"]
TILE, LOW = WATCH["tile_px"], WATCH["alarm_share"]


def sharpness(image):
    """The strength of the sharpest edges in every tile, 1 for black next to white.

    Less light makes every edge weaker, so white is what is white in this picture.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    across, down = (cv2.Sobel(gray, cv2.CV_64F, *way) for way in ((1, 0), (0, 1)))
    rows, columns = (side // TILE for side in gray.shape)
    edges = np.hypot(across, down)[: rows * TILE, : columns * TILE]
    tiles = edges.reshape(rows, TILE, columns, TILE)
    white = max(np.percentile(gray, WATCH["percentile"]), 1)
    return np.percentile(tiles, WATCH["percentile"], axis=(1, 3)) / (4 * white)


def load(folder):
    """The record of an episode with its seed and the sharpness of its photograph."""
    record = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    if not record["photos"]["top"]:
        return None  # it ended before the first photograph
    path = folder.parent / record["photos"]["top"]["path"]
    image = cv2.imread(str(path))
    if image is None:
        raise OSError(f"no picture {path.name}")
    summary = folder / "summary.json"
    known = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
    return record | {
        "seed": known.get("seed", ""),
        "time": datetime.fromisoformat(record["started_at"]),
        "sharpness": sharpness(image),
    }


def episodes(root):
    """All episodes with a photograph, the oldest one first.

    One folder that somebody damaged must not hide the others, so it is only named.
    """
    records = []
    for folder in sorted(path.parent for path in root.glob("*/episode.json")):
        try:
            records.append(load(folder))
        except (OSError, ValueError, LookupError, TypeError) as fault:
            print(f"Left out {folder}: {fault}", file=sys.stderr)
    records = sorted(filter(None, records), key=lambda record: record["time"])
    sizes = [record["sharpness"].shape for record in records]
    for record, size in zip(records, sizes, strict=True):
        if size != sizes[-1]:  # another camera
            print(
                f"Left out {root / record['episode_id']}: other size", file=sys.stderr
            )
    return [r for r, size in zip(records, sizes, strict=True) if size == sizes[-1]]


def compare(values, usual):
    """Shares of the usual sharpness.

    NaN where not every usual picture shows a print. A box covers the floor of a bin
    now and then, and that says nothing about the lens.
    """
    shares = np.full(values.shape, np.nan)
    prints = usual.min(axis=0) >= WATCH["print_min"]
    shares[:, prints] = values[:, prints] / np.median(usual[:, prints], axis=0)
    return shares


def neighbours(rows, columns):
    """All pairs of tiles that share a side, as numbers in reading order."""
    tile = np.arange(rows * columns).reshape(rows, columns)
    beside = zip(tile[:, :-1].flat, tile[:, 1:].flat, strict=True)
    below = zip(tile[:-1].flat, tile[1:].flat, strict=True)
    return np.array([*beside, *below])


def describe(records, shares):
    """One line of the table for every episode, with the share of all its tiles."""
    rows, columns = shares.shape[1:]
    tiles = [f"{chr(65 + c)}{r + 1}" for r in range(rows) for c in range(columns)]
    pairs = neighbours(rows, columns)
    lines = []
    for record, share in zip(records, shares.reshape(len(shares), -1), strict=True):
        both = share[pairs].max(axis=1)  # the sharper one of the two, or NaN
        pair, tile = np.nanargmin(both), np.nanargmin(share)
        state = "one tile" if share[tile] < LOW else ""
        line = {
            "episode_id": record["episode_id"],
            "seed": record["seed"],
            "started_at": record["started_at"],
            "status": record["status"],
            "reason": record["stop_reason"] or "",
            "state": "BLURRED" if both[pair] < LOW else state,
            "pair": "-".join(tiles[number] for number in pairs[pair]),
            "pair_share": f"{both[pair]:.2f}",
            "tile": tiles[tile],
            "tile_share": f"{share[tile]:.2f}",
        }
        for name, value in zip(tiles, share, strict=True):
            line[name] = "" if np.isnan(value) else f"{value:.2f}"
        lines.append(line)
    return lines


def place(names):
    """Where the tiles are in the picture, in pixels."""
    tiles = names.split("-")
    columns = [ord(name[0]) - 65 for name in tiles]
    rows = [int(name[1:]) - 1 for name in tiles]
    x, y = ((TILE * min(side), TILE * (max(side) + 1)) for side in (columns, rows))
    return f"{names} (x {x[0]} to {x[1]}, y {y[0]} to {y[1]})"


def report(lines, shares):
    print("  #  started           seed  episode   status  softest pair")
    for number, line in enumerate(lines, 1):
        state = line["state"]
        if state == "one tile":
            state = f"{line['tile']} {float(line['tile_share']):.0%}"
        print(
            f"{number:3}  {line['started_at'][:16]} {line['seed'] or '-':>5}"
            f"  {line['episode_id'][:8]}  {line['status']:6}"
            f"  {line['pair']} {float(line['pair_share']):4.0%}"
            f"  {state:7}  {line['reason']}".rstrip()
        )
    low = [line["state"] == "BLURRED" for line in lines]
    if any(low):
        print(f"\nMedian of the {sum(low)} blurred pictures. A dot has no print:")
        print(" " * 3 + "".join(f"{chr(65 + c):>6}" for c in range(shares.shape[2])))
        for number, share in enumerate(np.median(shares[low], axis=0), 1):
            cells = ("." if np.isnan(value) else f"{value:.0%}" for value in share)
            print(f"{number:3}" + "".join(f"{cell:>6}" for cell in cells))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="?", default=RUNS)
    parser.add_argument(
        "--usual",
        type=int,
        nargs=2,
        default=(1, 12),
        metavar=("FIRST", "LAST"),
        help="numbers of pictures that were taken through a clean lens",
    )
    parser.add_argument("--out", type=Path, help="CSV file with the share of each tile")
    args = parser.parse_args()
    records, (first, last) = episodes(args.runs), args.usual
    if not 1 <= first <= last <= len(records) or last - first + 1 == len(records):
        parser.error(
            f"--usual {first} {last} needs these pictures and at least one more."
            f" There are {len(records)} in {args.runs}"
        )
    values = np.array([record["sharpness"] for record in records])
    usual = values[first - 1 : last]
    shares = compare(values, usual)
    pairs = neighbours(*shares.shape[1:])
    if np.isnan(shares[0].flat[pairs].max(axis=1)).all():
        dull = first + int((usual >= WATCH["print_min"]).sum(axis=(1, 2)).argmin())
        parser.error(
            f"No two tiles side by side show a print in all pictures {first} to {last}."
            f" Look at number {dull}, {args.runs / records[dull - 1]['episode_id']},"
            " and choose others with --usual"
        )
    lines = describe(records, shares)
    report(lines, shares)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, lines[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(lines)
        print(f"Wrote {args.out}")
    end = lines[-1]
    picture = args.runs / records[-1]["photos"]["top"]["path"]
    if end["state"] == "BLURRED":
        parser.exit(
            1,
            f"BLURRED: the last picture at {place(end['pair'])} of {picture}."
            " Wipe the lens and run the same seed again.\n",
        )
    if end["state"]:
        print(f"One soft tile in the last picture: {place(end['tile'])} of {picture}")


if __name__ == "__main__":
    main()
