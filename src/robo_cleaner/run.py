"""Run one camera-guided episode and publish its measured state changes."""

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from robo_cleaner.config import ROOT

LOGS = Path("logs")
RUNS = Path("results/runs")


def _experiment():
    """Load the existing sibling experiments without relying on the caller's cwd."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import compare_episodes
        import multi_bin
    finally:
        sys.path.pop(0)
    return multi_bin, compare_episodes


def _publish(seed, trace):
    """Preserve the per-episode file before atomically updating the seed shortcut."""
    name = f"run_{seed}.csv"
    copy = trace.photos.directory / name
    with copy.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("t_s", "state"))
        writer.writerows(trace.transitions)
    with TemporaryDirectory(dir=LOGS) as tmp:
        ready = Path(tmp) / name
        ready.write_bytes(copy.read_bytes())
        ready.replace(LOGS / name)


def main(seed: int = 0, *, record: bool = False) -> dict:
    """Choose the fixture only. All bin decisions come from the current image."""
    if type(seed) is not int or seed < 0:
        raise ValueError("Expected a non-negative integer seed")
    occupied = random.Random(seed).choice([(), (6,), (6, 8)])
    bins, replay = _experiment()
    frames = []
    trace = model = None

    def sample(stage, active, data):
        nonlocal model
        model = active
        frames.append(replay.snapshot(stage, active, data))

    def capture(photos, *, sample):
        nonlocal trace
        trace = bins.BinRecord(photos, sample=sample)
        return trace

    try:
        model, _, metrics = bins.run(
            tower=True,
            occupied=occupied,
            out=RUNS,
            log=True,
            sample=sample if record else None,
            record_factory=capture,
        )
    except bins.MotionError:
        # A failed move can still have an authoritative, logged verdict.
        if trace is None or trace.result is None:
            raise
    else:
        if "unconfirmed" in metrics:
            raise RuntimeError(metrics["unconfirmed"])
    if trace is None or trace.result is None:
        raise RuntimeError("Missing finish decision")
    summary = {"seed": seed, "bin_id": trace.bin_id, **trace.result}
    directory = trace.photos.directory
    if record:
        replay.save_frames(directory, model, frames)
    (directory / "summary.json").write_text(
        json.dumps(summary, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )
    _publish(seed, trace)
    return summary


def cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="Non-negative layout seed")
    parser.add_argument("--record", action="store_true", help="Save model and poses")
    args = parser.parse_args()
    if args.seed < 0:
        parser.error("--seed must be non-negative")
    try:
        result = main(args.seed, record=args.record)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"Episode error: {exc}\n")
    print(json.dumps(result, allow_nan=False))
    return 0 if result["outcome"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(cli())
