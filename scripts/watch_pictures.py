"""Find the part of the photographs that lost its sharp edges.

Every episode leaves its photograph in results/runs/. The prints on the desk and on the
bins give hard black and white edges at about the same places in all of them. Dirt on
the lens softens them in one part of the picture, whatever lies there. The columns of
tiles are called A to H and the rows 1 to 6. docs/ops_report.md shows an example.

Usage (from the repository root):
    uv run --locked python scripts/watch_pictures.py
    uv run --locked python scripts/watch_pictures.py --first 6 --out results/watch.csv
"""

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np

from robo_cleaner.config import load_config
from robo_cleaner.run import RUNS

WATCH = load_config()["picture_watch"]
TILE = WATCH["tile_px"]


def sharpness(image):
    """The strength of the sharpest edges in every tile."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    across, down = (cv2.Sobel(gray, cv2.CV_64F, *way) for way in ((1, 0), (0, 1)))
    rows, columns = (side // TILE for side in gray.shape)
    edges = np.hypot(across, down)[: rows * TILE, : columns * TILE]
    tiles = edges.reshape(rows, TILE, columns, TILE)
    return np.percentile(tiles, WATCH["percentile"], axis=(1, 3))


def episodes(root):
    """The records of all episodes with a photograph, the oldest one first."""
    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in root.glob("*/episode.json")
    ]
    records = [record for record in records if record["photos"]["top"]]
    return sorted(records, key=lambda record: record["started_at"])


def compare(values, first):
    """Shares of the usual sharpness, which the first episodes give.

    NaN where not every one of them showed a print. A box covers the floor of a bin
    now and then, and that says nothing about the lens.
    """
    usual = values[:first]
    shares = np.full(values.shape, np.nan)
    prints = usual.min(axis=0) >= WATCH["print_min"]
    shares[:, prints] = values[:, prints] / np.median(usual[:, prints], axis=0)
    return shares


def describe(records, shares):
    """One line of the table for every episode, with the share of all its tiles."""
    rows, columns = shares.shape[1:]
    tiles = [f"{chr(65 + c)}{r + 1}" for r in range(rows) for c in range(columns)]
    lines = []
    for record, share in zip(records, shares.reshape(len(shares), -1), strict=True):
        line = {
            "episode_id": record["episode_id"],
            "started_at": record["started_at"],
            "status": record["status"],
            "reason": record["stop_reason"] or "",
            "weakest": tiles[np.nanargmin(share)],
            "share": f"{np.nanmin(share):.2f}",
        }
        for tile, value in zip(tiles, share, strict=True):
            line[tile] = "" if np.isnan(value) else f"{value:.2f}"
        lines.append(line)
    return lines


def report(lines, shares, low):
    for number, (line, blurred) in enumerate(zip(lines, low, strict=True), 1):
        print(
            f"{number:3}  {line['started_at'][:16]}  {line['status']:5}"
            f"  {line['weakest']} {float(line['share']):4.0%}"
            f"  {'BLURRED' if blurred else '':7}  {line['reason']}".rstrip()
        )
    if low.any():
        print(f"\nMedian of the {low.sum()} blurred pictures. A dot has no print:")
        print(" " * 3 + "".join(f"{chr(65 + c):>6}" for c in range(shares.shape[2])))
        for number, share in enumerate(np.median(shares[low], axis=0), 1):
            cells = ("." if np.isnan(value) else f"{value:.0%}" for value in share)
            print(f"{number:3}" + "".join(f"{cell:>6}" for cell in cells))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="?", default=RUNS)
    parser.add_argument("--first", type=int, default=12, help="episodes that are usual")
    parser.add_argument("--out", type=Path, help="CSV file with the share of each tile")
    args = parser.parse_args()
    records = episodes(args.runs)
    if not 1 <= args.first < len(records):
        parser.error(f"--first {args.first} needs more than {len(records)} episodes")
    pictures = (
        cv2.imread(str(args.runs / record["photos"]["top"]["path"]))
        for record in records
    )
    shares = compare(np.array(list(map(sharpness, pictures))), args.first)
    lines = describe(records, shares)
    low = np.nanmin(shares, axis=(1, 2)) < WATCH["alarm_share"]
    report(lines, shares, low)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, lines[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(lines)
        print(f"Wrote {args.out}")
    if low[-1]:
        parser.exit(1, "BLURRED: the last picture. Wipe the lens and run again.\n")


if __name__ == "__main__":
    main()
