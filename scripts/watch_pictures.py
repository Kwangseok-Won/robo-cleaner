"""Find the part of the photographs that lost its sharp edges.

Every episode leaves its photograph in results/runs/. The prints on the desk and on the
bins give hard black and white edges at about the same places in all of them. Dirt on
the lens softens them in one part of the picture, whatever lies there. Tiles divide the
picture, columns A to H and rows 1 to 6. The first twelve pictures give the usual
sharpness of every tile.

BLURRED: two tiles side by side are soft, so it is the lens. Single soft tiles are only
named, because a box may cover the print there or a marker may be dirty. The last
picture decides the exit status: 3 for BLURRED, 0 when it is sharp enough. Any other
status says nothing about the lens. Python itself ends with 1 after an error.
docs/ops_report.md shows an example.

Usage (from the repository root):
    uv run --locked python scripts/watch_pictures.py
    uv run --locked python scripts/watch_pictures.py --usual 13 24 --out results/w.csv
"""

import argparse
import csv
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from eval30 import create, place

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
        summary = json.loads(path.read_text(encoding="utf-8"))
        if summary["episode_id"] != folder.name:
            raise ValueError("the summary is that of another episode")
        return str(summary["seed"])
    except FileNotFoundError:
        pass
    except BROKEN as fault:
        print(f"No seed in {path}: {fault!r}", file=sys.stderr)
    return ""


def load(folder):
    """What the table needs of an episode. None when it ended before a photograph.

    The photograph is that of the folder, whatever the record says.
    """
    record = json.loads((folder / "episode.json").read_text(encoding="utf-8"))
    if record["episode_id"] != folder.name:
        raise ValueError("the record is that of another episode")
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
    """All episodes with a photograph, the oldest one first, and folders without a date.

    A photograph that is lost or from another camera keeps its number, and the row says
    why it is not compared. Otherwise the numbers of --usual would mean other pictures.
    The date of a folder counts as missing when its record is damaged, lost or that of
    another episode, or when two episodes began at the same time.
    """
    rows, undated = [], []
    found = [*root.glob("*/episode.json"), *root.glob(f"*/{PHOTO}")]
    for folder in sorted({path.parent for path in found}):
        if folder.name.startswith("legacy-"):  # moved away by scripts/multi_bin.py
            continue
        try:
            rows.append(load(folder))
        except BROKEN as fault:
            print(f"Left out {folder}: {fault!r}", file=sys.stderr)
            undated.append(folder)
    rows = sorted(filter(None, rows), key=lambda row: row["time"])
    times = Counter(row["time"] for row in rows)
    undated += [root / row["episode_id"] for row in rows if times[row["time"]] > 1]
    size = next((row["size"] for row in reversed(rows) if row["size"]), None)
    for row in rows:
        lost = f"no {PHOTO}" if row["size"] is None else "other size"
        row["lost"] = "" if row["size"] and row["size"] == size else lost
    return rows, undated


def doubt(root, rows, undated):
    """Why nobody knows the last photograph. None when it is that of the last row."""
    if undated:
        where = ", ".join(map(str, undated))
        return (
            f"because nobody knows the date of {where}. Move it away and look at the"
            " usual pictures again"
        )
    if rows[-1]["lost"]:
        return f"{rows[-1]['lost']}: {root / rows[-1]['episode_id'] / PHOTO}"
    try:
        latest = json.loads((root / "latest.json").read_text(encoding="utf-8"))
        folder, start = root / latest["episode_id"], latest["started_at"]
        later = datetime.fromisoformat(start) > rows[-1]["time"]
        photo = latest["photos"]["top"]
    except BROKEN:  # the rows are all there is
        return None
    starts = {row["episode_id"]: row["started_at"] for row in rows}
    if starts.get(folder.name, start) != start:
        return f"because latest.json has another start of {folder}"
    if later and photo is not None:
        return f"because {folder} is not in this list. Run this once more"
    return None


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
        state = "soft" if share[tile] < LOW else ""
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


def pixels(names):
    """Where the tiles are in the picture, in pixels."""
    tiles = names.split("-")
    columns = [ord(name[0]) - 65 for name in tiles]
    rows = [int(name[1:]) - 1 for name in tiles]
    x, y = ((TILE * min(side), TILE * (max(side) + 1)) for side in (columns, rows))
    return f"{names} (x {x[0]} to {x[1]}, y {y[0]} to {y[1]})"


def soft(line, tiles):
    """All tiles below the limit. They are not side by side unless it is BLURRED."""
    return [name for name in tiles if line[name] and float(line[name]) < LOW]


def report(rows, lines, shares, tiles):
    print("  #  started           seed  episode   status  softest pair")
    left = iter(lines)
    for number, row in enumerate(rows, 1):
        start = (
            f"{number:3}  {row['started_at'][:16]} {row['seed'] or '-':>5}"
            f"  {row['episode_id'][:8]}  {row['status']:6}"
        )
        if row["lost"]:
            print(f"{start}  {row['lost']:12}  {'':7}  {row['reason']}".rstrip())
            continue
        line = next(left)
        state = line["state"]
        if state == "soft":
            state = " ".join(f"{t} {float(line[t]):.1%}" for t in soft(line, tiles))
        pair = f"{line['pair']} {float(line['pair_share']):6.1%}"
        print(f"{start}  {pair}  {state:7}  {line['reason']}".rstrip())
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
    try:
        out = args.out and place(args.out, LOGS, RUNS, args.runs)
        if out and os.path.lexists(out):
            raise ValueError(f"{args.out} is there already")
    except ValueError as fault:
        parser.error(f"--out: {fault}")
    (rows, undated), (first, last) = episodes(args.runs), args.usual
    records = [row for row in rows if not row["lost"]]
    # The last picture is compared with the usual ones, so it cannot be one of them.
    if not 1 <= first <= last < len(rows) or last - first + 1 >= len(records):
        parser.error(
            f"--usual {first} {last} needs these pictures and, after them, at least one"
            f" more. There are {len(records)} in {args.runs}"
        )
    for number, row in enumerate(rows[first - 1 : last], first):
        if row["lost"]:
            parser.error(
                f"Number {number} of the usual pictures is missing, {row['lost']} in"
                f" {args.runs / row['episode_id']}. Choose others with --usual"
            )
    values = np.array([record["sharpness"] for record in records])
    start = sum(not row["lost"] for row in rows[: first - 1])
    usual = values[start : start + last - first + 1]
    shares = compare(values, usual)
    pairs = neighbours(*shares.shape[1:])
    if np.isnan(shares[0].flat[pairs].max(axis=1)).all():
        dull = first + int((usual >= WATCH["print_min"]).sum(axis=(1, 2)).argmin())
        parser.error(
            f"No two tiles side by side show a print in all pictures {first} to {last}."
            f" Look at number {dull}, {args.runs / rows[dull - 1]['episode_id']},"
            " and choose others with --usual"
        )
    lines = describe(records, shares)
    tiles = [name for name in lines[0] if name[1:].isdecimal()]
    report(rows, lines, shares, tiles)
    if why := doubt(args.runs, rows, undated):  # so the usual ones may be wrong as well
        parser.exit(2, f"The newest episode could not be judged, {why}\n")
    if out:
        try:
            with create(out, numbered=False) as stream:
                writer = csv.DictWriter(stream, lines[0], lineterminator="\n")
                writer.writeheader()
                writer.writerows(lines)
        except OSError as fault:
            parser.error(f"--out: {fault}")
        print(f"Wrote {args.out}")
    end, picture = lines[-1], args.runs / rows[-1]["episode_id"] / PHOTO
    if end["state"] == "BLURRED":
        parser.exit(
            3,
            f"BLURRED: the last picture at {pixels(end['pair'])} of {picture}."
            " If this episode was safe, wipe the lens and run the same seed again.\n",
        )
    if end["state"]:
        where = ", ".join(pixels(name) for name in soft(end, tiles))
        print(f"Soft tiles in the last picture: {where} of {picture}")


if __name__ == "__main__":
    main()
