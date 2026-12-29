"""Run one episode per seed and count how many of them keep each requirement.

The judge of the episode decides (scripts/bin_motion.py and bin_record.py). This script
reads its verdict from the logs and never changes it. docs/eval.md explains the columns.

Usage (from the repository root):
    uv run --locked python scripts/eval30.py                     # C-01, seeds 100-129
    uv run --locked python scripts/eval30.py --condition camera  # C-02
    uv run --locked python scripts/eval30.py --seeds 104 104     # one episode again
"""

import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

import bin_layout

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

LIMIT = load_config()["episode_limit_s"]
FULL = "No empty bin"  # the only reason that may stop an episode when all bins are full
CHECKS = {  # column: what it checks
    "chosen": "an empty bin, or a stop when all are full",
    "settled": "box settled in that bin. Not counted when all are full",
    "R-02": "nothing fell off the desk",
    "R-03": f"finished within {LIMIT:.0f} s",
    "R-05": "fingertip stayed in the workspace",
    "R-06": "one result per judged episode",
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


def count_results(episode):
    path = run.LOGS / "results.csv"
    if not path.exists():
        return 0
    with path.open(encoding="utf-8", newline="") as stream:
        return sum(row["episode_id"] == episode for row in csv.DictReader(stream))


def last_event(episode):
    lines = (run.LOGS / "events.jsonl").read_text(encoding="utf-8").splitlines()
    event = json.loads(lines[-1])
    if event["episode_id"] != episode:
        raise RuntimeError(f"No last event for episode {episode}")
    return event


def evaluate(seed, condition):
    """Run one episode. Returns a line of the table."""
    layout = bin_layout.draw(seed, condition)
    wanted = layout.nearest_empty()
    try:
        verdict = run.main(seed, condition=condition)
    except ValueError as reason:  # it stopped before the first move
        verdict = {"outcome": "stop", "reason": str(reason), "elapsed_s": 0.0}
    record = json.loads((run.RUNS / "latest.json").read_text(encoding="utf-8"))
    episode = record["episode_id"]
    event = last_event(episode)
    measured = record["result"] or {}
    stopped = verdict["outcome"] == "stop"
    if stopped:
        refused = event["event"] == "stopped" and event["attempt"] == 0
        right = wanted is None and refused and verdict["reason"] == FULL
        settled = False
    else:
        right = verdict["bin_id"] not in layout.occupied
        settled = right and verdict["outcome"] == "success"
    passed = {
        "chosen": right,
        "settled": settled,
        "R-02": not event.get("fallen"),
        "R-03": verdict["elapsed_s"] <= LIMIT,
        "R-05": stopped or verdict["safety"] == "clear",
        "R-06": count_results(episode) == (not stopped),
    }
    if wanted is None:  # nothing to settle
        del passed["settled"]
    return {
        "seed": seed,
        "condition": condition,
        "code": code_version(),
        "episode_id": episode,
        "full_bins": " ".join(map(str, layout.occupied)),
        "nearest_empty": wanted or "",
        "bin": verdict.get("bin_id", ""),
        "outcome": verdict["outcome"],
        "reason": verdict["reason"],
        "elapsed_s": verdict["elapsed_s"],
        "attempts": event["attempt"],
        "center_error_mm": measured.get("max_error_mm", ""),
        "wall_gap_mm": measured.get("min_gap_mm", ""),
        "lower_box_shift_mm": measured.get("support_shift_mm", ""),
        **{name: int(passed[name]) if name in passed else "" for name in CHECKS},
        "all": int(all(passed.values())),
    }


def kind(reason):
    """The same fault has the same name, whatever numbers and parts it mentions."""
    return re.sub(r" [\d.]+ mm$", "", reason.split(":")[0])


def report(rows):
    total, first = len(rows), rows[0]
    print(f"\n{total} episodes, code {first['code']}, condition {first['condition']}")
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
    farther = [r["seed"] for r in rows if r["bin"] and r["bin"] != r["nearest_empty"]]
    if farther:
        print(f"  not the nearest empty bin: seeds {', '.join(map(str, farther))}")
    faults = defaultdict(list)
    for row in rows:
        if not row["all"]:
            faults[kind(row["reason"])].append(row["seed"])
    for name, seeds in sorted(faults.items(), key=lambda item: -len(item[1])):
        print(f"  FAIL {len(seeds)} x {name}: seeds {', '.join(map(str, seeds))}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds", type=int, nargs=2, default=(100, 129), metavar=("FIRST", "LAST")
    )
    parser.add_argument("--condition", choices=bin_layout.CONDITIONS, default="layout")
    parser.add_argument("--out", type=Path, help="CSV file, default results/eval/")
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    path = args.out or Path(f"results/eval/{args.condition}_{first}_{last}.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed in range(first, last + 1):
        rows.append(evaluate(seed, args.condition))
        row = rows[-1]
        print(
            f"seed {seed}  bin {row['bin'] or '-'}  {row['outcome']:13}"
            f" {row['elapsed_s']:5.1f} s  {row['reason']}",
            flush=True,
        )
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report(rows)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
