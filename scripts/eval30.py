"""Run one episode per seed and count how many of them keep each requirement.

The judge of the episode decides (scripts/bin_motion.py and bin_record.py). This script
reads its verdict from the logs and never changes it. It only compares the chosen bin
with the true positions. docs/eval.md explains the columns.

Usage (from the repository root):
    uv run --locked python scripts/eval30.py                     # C-01, seeds 100-129
    uv run --locked python scripts/eval30.py --condition camera  # C-02
    uv run --locked python scripts/eval30.py --seeds 104 104     # one episode again
    uv run --locked python scripts/eval30.py --error zero 0.5    # docs/pilot.md
    uv run --locked python scripts/eval30.py --error zero 0.25 play 0.25 push 10
    uv run --locked python scripts/eval30.py --error together 1 --control steady
    uv run --locked python scripts/eval30.py --marks one --level 1  # docs/one_mark.md
"""

import argparse
import csv
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from contextlib import suppress
from itertools import count
from pathlib import Path

import bin_errors
import bin_layout
import numpy as np

from robo_cleaner import run
from robo_cleaner.config import ROOT, load_config

CONFIG = load_config()
LIMIT = CONFIG["episode_limit_s"]
TIE = CONFIG["pick_place"]["max_marker_error_m"]
CHECKS = {  # column: what it checks
    "chosen": "nearest empty bin, or a stop when there is none",
    "settled": "box settled in the chosen bin. Not counted when a stop was right",
    "R-02": "nothing fell off the desk",
    "R-03": f"finished within {LIMIT:.0f} s",
    "R-05": "fingertip stayed in the workspace",
    "R-06": "one result per judged episode. A stop has none",
}
# The last event of a whole episode. After an error it can be any.
LAST = {"success": "judged", "failure": "judged", "stop": "stopped"}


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


def asked(layout):
    """The bins that the rule allows, by the true positions. None of them means stop.

    The rule is the nearest empty bin within reach. All bins of these layouts are within
    reach, see tests/integration/test_evaluation.py, so the answer does not depend on
    the version of the planner. Two bins are equally near when their distances differ
    by less than the camera may err.
    """
    distances = {
        number: np.linalg.norm(np.subtract(place[:2], layout.tower[:2]))
        for number, place in layout.bins.items()
        if number not in layout.occupied
    }
    reach = min(distances.values(), default=0) + TIE
    return [number for number in distances if distances[number] <= reach]


def own_events(episode, outcome):
    """The events of the episode. Whatever else is in the log does not matter."""
    own = []
    with (run.LOGS / "events.jsonl").open("rb") as stream:
        for line in stream:
            if episode.encode() not in line:
                continue
            try:
                event = json.loads(line)
            except ValueError:  # it broke off while it was written
                continue
            if isinstance(event, dict) and event.get("episode_id") == episode:
                own.append(event)
    numbers = [event.get("seq") for event in own]
    stages = [event.get("stage") for event in own]
    end = own[-1].get("event") if own else None
    if (
        not own
        or numbers != list(range(1, len(own) + 1))
        or not all(isinstance(stage, str) and stage.strip() for stage in stages)
        or end != LAST.get(outcome, end)
    ):
        raise RuntimeError(f"Events of episode {episode} are missing")
    return own


def records(episode, outcome):
    """What the episode left behind: its record, its events and its results."""
    own = run.RUNS / episode / "episode.json"
    record = json.loads(own.read_text(encoding="utf-8"))
    # After a stop nobody asks for results, so a damaged file of them does not matter.
    results = 0 if outcome == "stop" else count_results(episode)
    return record, own_events(episode, outcome), results


def broke_off(verdict, events, results):
    """The stage in which the episode ended early. Empty after a success.

    The arm goes on after a fault that only the judge saw, so its stage comes first.
    FINISH after an error: the arm was done, but not the judge or the record. A stored
    result shows it, even when the event after it was lost.
    """
    if verdict["outcome"] == "success":
        return ""
    if verdict["outcome"] == "error":
        return "FINISH" if results else events[-1]["stage"]
    last = [event["stage"] for event in events if event["stage"] != "FINISH"][-1]
    return events[-1].get("fault_stage") or last


def count_results(episode):
    path = run.LOGS / "results.csv"
    if not path.exists():
        return 0
    with path.open(encoding="utf-8", newline="") as stream:
        return sum(row["episode_id"] == episode for row in csv.DictReader(stream))


def check(verdict, event, results, goals):
    """Which requirements the episode kept. A column that says nothing is left out."""
    if verdict["outcome"] == "stop":
        right = not goals and verdict["reason"] == "No empty bin"
        kept = dict.fromkeys(("R-02", "R-03", "R-05"), True)  # nothing moved
        return {"chosen": right, **kept} | ({} if right else {"settled": False})
    logged = {"R-06": results == 1}
    if verdict["outcome"] == "error":  # it broke off, so nothing else is known
        return logged
    timeout = verdict["reason"] == "Episode timeout"
    return logged | {
        # With one mark the robot counts the bins by itself
        "chosen": verdict.get("layout_bin", verdict["bin_id"]) in goals,
        "settled": verdict["outcome"] == "success",
        "R-02": not event["fallen"],
        "R-03": verdict["elapsed_s"] <= LIMIT and not timeout,
        "R-05": verdict["safety"] == "clear",
    }


def evaluate(seed, condition, error=None, control=None, marks="all", level=5):
    """Run one episode. Returns a line of the table.

    Only what is not as in v0.9.1 gets a column, so the lines of v0.9.1 stay as they
    are in docs/demo/. The bins have the numbers of the layout, whatever the robot calls
    them.
    """
    layout = bin_layout.draw(seed, condition)
    if marks == "one":
        layout = bin_layout.of_level(layout, level)
    goals = asked(layout)
    case = {"condition": condition, "error": error, "control": control}
    try:
        verdict = run.main(seed, **case, marks=marks, level=level)
        episode = verdict["episode_id"]
        record, events, results = records(episode, verdict["outcome"])
    except Exception as fault:
        episode = getattr(fault, "episode_id", None)
        if episode is None:  # none began, so this is not a result
            raise
        try:
            record, events, results = records(episode, "error")
        except Exception:  # noqa: BLE001
            raise fault from None  # it left nothing that can be counted
        broken = {"outcome": "error", "reason": str(fault) or type(fault).__name__}
        verdict = broken | {"bin_id": None, "elapsed_s": ""}
    passed = check(verdict, events[-1], results, goals)
    measured = record["result"] or {}
    return {
        "seed": seed,
        "condition": condition,
        "error": bin_errors.label(error or ()),
        **({"control": " ".join(control)} if control else {}),
        **({"marks": marks, "level": level} if marks != "all" else {}),
        "code": code_version(),
        "episode_id": episode,
        "full_bins": " ".join(map(str, layout.occupied)),
        "asked": " ".join(map(str, goals)),
        "bin": verdict.get("layout_bin", verdict["bin_id"]) or "",
        "outcome": verdict["outcome"],
        "reason": verdict["reason"],
        "stage": broke_off(verdict, events, results),
        "elapsed_s": verdict["elapsed_s"],
        "attempts": events[-1]["attempt"],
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
    if "control" in first:
        setting += f", control {first['control']}"
    if "marks" in first:
        setting += f", marks {first['marks']}, level {first['level']}"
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
    ends = Counter(row["stage"] or "the end" for row in rows if not row["all"])
    for stage, times in ends.most_common():
        print(f"  FAIL {times} x in {stage}")


def place(path, *folders):
    """Where a new table goes: not among the files of the episodes, nor in their way.

    The path has no "..", because every missing folder on it is made, even one in the
    place of a log.
    """
    path = path.parent.resolve() / path.name
    real = path.resolve()
    for own in (*folders, Path("MUJOCO_LOG.TXT")):  # MuJoCo adds its warnings to it
        if real.is_relative_to(own.resolve()) or own.resolve().is_relative_to(real):
            raise ValueError(f"every episode writes to {own.as_posix()}")
    return path


def create(path, numbered):
    """Open a new file. Older tables and those of other runs are never overwritten.

    numbered: take the next free name, as in layout_100_129_2.csv.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    for number in count(1):
        new = path if number == 1 else path.with_stem(f"{path.stem}_{number}")
        try:
            return new.open("x", encoding="utf-8", newline="")
        except FileExistsError:
            if not numbered:
                raise


def fill(stream, rows):
    """Write a line after every episode. A long evaluation may be interrupted."""
    done = []
    for row in rows:
        if not done:
            writer = csv.DictWriter(stream, row, lineterminator="\n")
            writer.writeheader()
        writer.writerow(row)
        stream.flush()
        done.append(row)
        print(
            f"seed {row['seed']}  bin {row['bin'] or '-'}  {row['outcome']:8}"
            f" {row['elapsed_s'] or 0:5.1f} s  {row['reason']}",
            flush=True,
        )
    return done


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--seeds", type=int, nargs=2, default=(100, 129), metavar=("FIRST", "LAST")
    )
    parser.add_argument("--condition", choices=bin_layout.CONDITIONS, default="layout")
    parser.add_argument(
        "--error",
        nargs="+",
        action="extend",
        metavar="NAME SIZE",
        help="; ".join(f"{name}: {size}" for name, size in bin_errors.ERRORS.items()),
    )
    parser.add_argument(
        "--control",
        nargs="+",
        action="extend",
        metavar="NAME",
        help=f"instead of v0.9.1: {', '.join(run.CONTROLS)}. Its parts may follow",
    )
    parser.add_argument("--marks", choices=run.MARKS, default="all")
    parser.add_argument(
        "--level",
        type=int,
        choices=run.LEVELS,
        default=5,
        help="with --marks one, from 1 (one box and one bin) to 5 (a tower and three)",
    )
    parser.add_argument(
        "--out", type=Path, help="new CSV file, default one in results/eval/"
    )
    args = parser.parse_args()
    first, last = args.seeds
    if not 0 <= first <= last:
        parser.error("--seeds needs two numbers, the smaller one first")
    error = None
    if args.error:
        try:
            error = bin_errors.read(args.error)
        except ValueError as fault:
            parser.error(f"--error: {fault}")
    try:
        run.controller(args.control)
    except ValueError as fault:
        parser.error(f"--control: {fault}")
    if args.marks == "all" and args.level < 5:
        parser.error("--level needs --marks one")
    words = [args.condition, str(first), str(last)]
    if args.marks != "all":
        words = [f"{args.marks}_mark", f"level{args.level}", *words]
    name = "_".join([*words, *(args.error or []), *(args.control or [])])
    path = Path(f"results/eval/{name}.csv")
    try:  # before the first episode runs
        if args.out:
            path = place(args.out, run.LOGS, run.RUNS)
        stream = create(path, numbered=args.out is None)
    except (OSError, ValueError) as fault:
        parser.error(f"--out: {fault}")
    seeds = range(first, last + 1)
    own = os.fstat(stream.fileno())
    setting = args.condition, error, args.control, args.marks, args.level
    try:
        with stream:
            rows = fill(stream, (evaluate(seed, *setting) for seed in seeds))
    except BaseException:
        with suppress(OSError):  # it stays, and the first error is still the one to see
            made = Path(stream.name)
            there = made.stat()
            if os.path.samestat(own, there) and not there.st_size:
                made.unlink()  # not even one episode ended
        raise
    report(rows)
    print(f"Wrote {stream.name}")


if __name__ == "__main__":
    main()
