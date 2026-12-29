"""Run one episode per seed and count how many of them keep each requirement.

The judge of the episode decides (scripts/bin_motion.py and bin_record.py). This script
reads its verdict from the logs and never changes it. It only compares the chosen bin
with the true positions. docs/eval.md explains the columns.

Usage (from the repository root):
    uv run --locked python scripts/eval30.py                     # C-01, seeds 100-129
    uv run --locked python scripts/eval30.py --condition camera  # C-02
    uv run --locked python scripts/eval30.py --seeds 104 104     # one episode again
    uv run --locked python scripts/eval30.py --error zero 0.5    # docs/pilot.md
"""

import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from functools import cache
from pathlib import Path

import bin_layout
import bin_motion
import numpy as np
from bin_errors import ERRORS
from pick_poc import Workspace

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

CONFIG = load_config()
LIMIT = CONFIG["episode_limit_s"]
TIE = CONFIG["pick_place"]["max_marker_error_m"]
STOPS = ("No empty bin", "No reachable empty bin")  # right when the rule leaves no bin
CHECKS = {  # column: what it checks
    "chosen": "nearest empty bin within reach, or a stop when there is none",
    "settled": "box settled in the chosen bin. Not counted when a stop was right",
    "R-02": "nothing fell off the desk",
    "R-03": f"finished within {LIMIT:.0f} s",
    "R-05": "fingertip stayed in the workspace",
    "R-06": "one result per judged episode. A stop has none",
}


def code_version():
    """The commit that ran. A plus sign marks changes that were not committed."""

    def git(*words):
        return subprocess.run(
            ["git", *words], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip()

    try:
        changed = git("status", "--porcelain", "--untracked-files=no")
        return git("rev-parse", "--short=7", "HEAD") + "+" * bool(changed)
    except OSError, subprocess.CalledProcessError:  # not a checkout, as in Docker
        return "unknown"


@cache
def workspace():
    scene = bin_layout.bins.pick.load_spec(ROOT / "scenes" / "top_box.xml")
    return Workspace.from_model(scene.compile())


def asked(layout):
    """The bins that the rule allows, by the true positions. None of them means stop.

    The rule is the nearest empty bin to which the arm can plan a path. Two bins are
    equally near when their distances differ by less than the camera may err.
    """
    spot, yaw = np.array(layout.tower[:2]), np.pi / 2 + layout.tower[2]
    distances = {}
    for number, (x, y, _) in layout.bins.items():
        if number in layout.occupied:
            continue
        goal = np.array([x, y])
        try:
            bin_motion._moves(spot, yaw, goal, True, workspace())
        except ValueError, np.linalg.LinAlgError:
            continue
        distances[number] = np.linalg.norm(goal - spot)
    reach = min(distances.values(), default=0) + TIE
    return [number for number in distances if distances[number] <= reach]


def latest():
    path = run.RUNS / "latest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def last_event(episode):
    lines = (run.LOGS / "events.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[-1])
    if event["episode_id"] != episode:
        raise RuntimeError(f"No last event for episode {episode}")
    return event


def count_results(episode):
    path = run.LOGS / "results.csv"
    if not path.exists():
        return 0
    with path.open(encoding="utf-8", newline="") as stream:
        return sum(row["episode_id"] == episode for row in csv.DictReader(stream))


def check(verdict, event, results, goals):
    """Which requirements the episode kept. A column that says nothing is left out."""
    if verdict["outcome"] == "stop":
        right = not goals and verdict["reason"] in STOPS
        kept = dict.fromkeys(("R-02", "R-03", "R-05"), True)  # nothing moved
        return {"chosen": right, **kept} | ({} if right else {"settled": False})
    logged = {"R-06": results == 1}
    if verdict["outcome"] == "error":  # it broke off, so nothing else is known
        return logged
    timeout = verdict["reason"] == "Episode timeout"
    return logged | {
        "chosen": verdict["bin_id"] in goals,
        "settled": verdict["outcome"] == "success",
        "R-02": not event["fallen"],
        "R-03": verdict["elapsed_s"] <= LIMIT and not timeout,
        "R-05": verdict["safety"] == "clear",
    }


def evaluate(seed, condition, error=None):
    """Run one episode. Returns a line of the table."""
    layout = bin_layout.draw(seed, condition)
    goals = asked(layout)
    before = latest()
    try:
        verdict = run.main(seed, condition=condition, error=error)
    except Exception as fault:
        if latest() == before:  # no episode began, so this is not a result
            raise
        broken = {"outcome": "error", "reason": str(fault) or type(fault).__name__}
        verdict = broken | {"bin_id": None, "elapsed_s": ""}
    record = latest()
    episode = record["episode_id"]
    event = last_event(episode)
    passed = check(verdict, event, count_results(episode), goals)
    measured = record["result"] or {}
    return {
        "seed": seed,
        "condition": condition,
        "error": "{} {:g}".format(*error) if error else "",
        "code": code_version(),
        "episode_id": episode,
        "full_bins": " ".join(map(str, layout.occupied)),
        "asked": " ".join(map(str, goals)),
        "bin": verdict["bin_id"] or "",
        "outcome": verdict["outcome"],
        "reason": verdict["reason"],
        "elapsed_s": verdict["elapsed_s"],
        "attempts": event["attempt"],
        "center_error_mm": measured.get("max_error_mm", ""),
        "wall_gap_mm": measured.get("min_gap_mm", ""),
        "lower_box_shift_mm": measured.get("support_shift_mm", ""),
        **{name: int(passed[name]) if name in passed else "" for name in CHECKS},
        "all": int(verdict["outcome"] != "error" and all(passed.values())),
    }


def kind(row):
    """The same fault has the same name, whatever numbers and parts it mentions."""
    if row["outcome"] == "success":  # settled, but not as asked
        return ", ".join(name for name in CHECKS if row[name] == 0)
    return re.sub(r" [\d.]+ mm$", "", row["reason"].split(":")[0])


def report(rows):
    total, first = len(rows), rows[0]
    setting = f"{first['condition']} {first['error']}".strip()
    print(f"\n{total} episodes, code {first['code']}, condition {setting}")
    for name, meaning in {**CHECKS, "all": "every line above"}.items():
        counted = [row[name] for row in rows if row[name] != ""]
        print(f"  {name:8} {sum(counted):3}/{len(counted)}  {meaning}")
    good = [row for row in rows if row["outcome"] == "success"]
    if good:
        times = [row["elapsed_s"] for row in good]
        worst = max(row["center_error_mm"] for row in good)
        print(
            f"  settled after {min(times):.1f} to {max(times):.1f} s,"
            f" at most {worst:.2f} mm from the middle of the bin"
        )
    faults = defaultdict(list)
    for row in rows:
        if not row["all"]:
            faults[kind(row)].append(row["seed"])
    for name, seeds in sorted(faults.items(), key=lambda item: -len(item[1])):
        print(f"  FAIL {len(seeds)} x {name}: seeds {', '.join(map(str, seeds))}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds", type=int, nargs=2, default=(100, 129), metavar=("FIRST", "LAST")
    )
    parser.add_argument("--condition", choices=bin_layout.CONDITIONS, default="layout")
    parser.add_argument(
        "--error",
        nargs=2,
        metavar=("NAME", "SIZE"),
        help="; ".join(f"{name}: {size}" for name, size in ERRORS.items()),
    )
    parser.add_argument("--out", type=Path, help="CSV file, default results/eval/")
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    error = args.error and (args.error[0], float(args.error[1]))
    name = "_".join([args.condition, str(first), str(last), *(args.error or [])])
    path = args.out or Path(f"results/eval/{name}.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with path.open("w", encoding="utf-8", newline="") as stream:
        for seed in range(first, last + 1):
            row = evaluate(seed, args.condition, error)
            if not rows:
                writer = csv.DictWriter(stream, row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            stream.flush()  # a long evaluation may be interrupted
            rows.append(row)
            print(
                f"seed {seed}  bin {row['bin'] or '-'}  {row['outcome']:8}"
                f" {row['elapsed_s'] or 0:5.1f} s  {row['reason']}",
                flush=True,
            )
    report(rows)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
