"""Find the part of the photographs that lost its sharp edges.

Every episode leaves its photograph in results/runs/. The prints on the desk and on the
bins give hard black and white edges at about the same places in all of them. Dirt on
the lens softens them in one part of the picture, whatever lies there. Tiles divide the
picture, columns A to H and rows 1 to 6. The first twelve pictures give the usual
sharpness of every tile.

BLURRED: two tiles side by side are soft, so it is the lens. A single soft tile is only
named, because a box may cover the print there or a marker may be dirty. The last
picture decides the exit status: 1 for BLURRED, 2 when it cannot be judged, else 0.
docs/ops_report.md shows an example.

Usage (from the repository root):
    uv run --locked python scripts/watch_pictures.py
    uv run --locked python scripts/watch_pictures.py --usual 13 24 --out results/w.csv
"""

import argparse
import csv
import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from eval30 import taken

from robo_cleaner.config import load_config
from robo_cleaner.run import LOGS, RUNS

WATCH = load_config()["picture_watch"]
TILE, LOW = WATCH["tile_px"], WATCH["alarm_share"]
PHOTO = "top.png"
# What a damaged record or photograph may raise
BROKEN = OSError, ValueError, LookupError, TypeError, cv2.error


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


def seed_of(folder):
    """Only the table shows the seed, so a damaged summary costs nothing else."""
    path = folder / "summary.json"
    try:
        return str(json.loads(path.read_text(encoding="utf-8"))["seed"])
    except FileNotFoundError:
        pass
    except BROKEN as fault:
        print(f"No seed in {path}: {fault!r}", file=sys.stderr)
    return ""


def load(folder):
    """What the table needs of an episode. None when it ended before a photograph.

    The name and the photograph come from the folder, so a record that points elsewhere
    cannot mix two episodes.
    """
    record = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    if record["photos"]["top"] is None:
        return None
    row = {"started_at": record["started_at"], "status": record["status"]}
    row |= {"episode_id": folder.name, "reason": record["stop_reason"] or ""}
    if not all(isinstance(value, str) for value in row.values()):
        raise TypeError("a field is not text")
    time = datetime.fromisoformat(row["started_at"])
    if time.tzinfo is None:
        raise ValueError("the start has no time zone")
    row |= {"time": time, "seed": seed_of(folder), "size": None}
    image = cv2.imread(str(folder / PHOTO))
    if image is not None:
        row |= {"size": image.shape[:2], "sharpness": sharpness(image)}
    return row


def episodes(root):
    """The episodes to compare, the oldest one first, and what is missing at the end.

    One folder that somebody damaged must not hide the others, so it is only named. But
    an older picture must not speak for the newest episode either.
    """
    rows, damaged = [], []
    for folder in sorted(path.parent for path in root.glob("*/episode.json")):
        try:
            rows.append(load(folder))
        except BROKEN as fault:
            print(f"Left out {folder}: {fault!r}", file=sys.stderr)
            damaged.append(folder.name)
    rows = sorted(filter(None, rows), key=lambda row: row["time"])
    size = next((row["size"] for row in reversed(rows) if row["size"]), None)
    good = []
    for row in rows:
        if row["size"] and row["size"] == size:
            good.append(row)
        else:  # lost, or from another camera
            why = "other size" if row["size"] else f"no {PHOTO}"
            print(f"Left out {root / row['episode_id']}: {why}", file=sys.stderr)
    newest = [row["episode_id"] for row in rows[-1:]]
    try:
        latest = json.loads((root / "latest.json").read_text(encoding="utf-8"))
        if latest["photos"]["top"] is not None:
            newest.append(str(latest["episode_id"]))
    except BROKEN:
        newest += damaged  # any of them may be the newest
    names = {row["episode_id"] for row in good}
    return good, [name for name in newest if name not in names]


def compare(values, usual):
    """Shares of the usual sharpness, as exact as the table shows them.

    NaN where not every usual picture shows a print. A box covers the floor of a bin
    now and then, and that says nothing about the lens.
    """
    shares = np.full(values.shape, np.nan)
    prints = usual.min(axis=0) >= WATCH["print_min"]
    shares[:, prints] = values[:, prints] / np.median(usual[:, prints], axis=0)
    return np.round(shares, 3)  # so the numbers in the table prove every state


def neighbours(rows, columns):
    """All pairs of tiles that share a side, as numbers in reading order."""
    tile = np.arange(rows * columns).reshape(rows, columns)
    beside = zip(tile[:, :-1].flat, tile[:, 1:].flat, strict=True)
    below = zip(tile[:-1].flat, tile[1:].flat, strict=True)
    return np.array([*beside, *below], int).reshape(-1, 2)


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
            "reason": record["reason"],
            "state": "BLURRED" if both[pair] < LOW else state,
            "pair": "-".join(tiles[number] for number in pairs[pair]),
            "pair_share": f"{both[pair]:.3f}",
            "tile": tiles[tile],
            "tile_share": f"{share[tile]:.3f}",
        }
        for name, value in zip(tiles, share, strict=True):
            line[name] = "" if np.isnan(value) else f"{value:.3f}"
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
            state = f"{line['tile']} {float(line['tile_share']):.1%}"
        print(
            f"{number:3}  {line['started_at'][:16]} {line['seed'] or '-':>5}"
            f"  {line['episode_id'][:8]}  {line['status']:6}"
            f"  {line['pair']} {float(line['pair_share']):6.1%}"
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
    parser.add_argument(
        "--out", type=Path, help="new CSV file with the share of each tile"
    )
    args = parser.parse_args()
    if args.out and (reason := taken(args.out, LOGS, RUNS, args.runs)):
        parser.error(f"--out: {reason}")
    (records, missed), (first, last) = episodes(args.runs), args.usual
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
    if args.out:
        try:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, lines[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(lines)
        except OSError as fault:  # it is there already, or the disk is full
            parser.error(f"--out: {fault}")
        print(f"Wrote {args.out}")
    report(lines, shares)
    if missed:
        where = ", ".join(str(args.runs / name) for name in missed)
        parser.exit(2, f"The newest episode could not be judged. Look at {where}\n")
    end, picture = lines[-1], args.runs / records[-1]["episode_id"] / PHOTO
    if end["state"] == "BLURRED":
        parser.exit(
            1,
            f"BLURRED: the last picture at {place(end['pair'])} of {picture}."
            " Wipe the lens and run the same seed again.\n",
        )
    if end["state"]:
        print(f"One soft tile in the last picture: {place(end['tile'])} of {picture}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(2)  # Python would end with 1, which is the alarm
