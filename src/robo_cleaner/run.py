"""Run one camera-guided episode and publish its measured state changes."""

import argparse
import csv
import json
import random
import sys
from contextlib import contextmanager
from functools import partial
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

from robo_cleaner.config import ROOT

LOGS = Path("logs")
RUNS = Path("results/runs")
# The fixed layout of day 11, then the conditions of scripts/bin_layout.py.
CONDITIONS = ("fixed", "layout", "camera", "warm", "cold", "dim")
# all: eight marks and the floor patterns tell where everything is. one: a single mark
# lies on the desk, see robo_cleaner.perception. The robot counts the bins from the left
MARKS = ("all", "one")
LEVELS = range(1, 6)  # from one box and one bin up to everything, scripts/bin_layout.py
# Other controllers than v0.9.1, and the script whose options() makes them.
CONTROLS = {"steady": "steady_arm", "learned": "learned_arm"}


def _load(*names):
    """Load the existing sibling experiments without relying on the caller's cwd."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        return [import_module(name) for name in names]
    finally:
        sys.path.pop(0)


def _experiment():
    return _load("multi_bin", "compare_episodes")


def _fixture(seed, condition, error, marks="all", level=5):
    """The full bins and the changes to the scene, as options of multi_bin.run()."""
    (layouts,) = _load("bin_layout")
    stage = layouts.LEVELS[level]
    moves, faults, photo = [], {}, {}
    if marks == "one":
        (plain,) = _load("plain_desk")
        moves.append(plain.hang_phone)
        faults = {"plain": plain.PlainDesk(), "count": len(stage.bins)}
        faults["tower"], photo = stage.boxes == 2, {"shape": plain.SHAPE}
    if stage.boxes == 1:
        moves.append(layouts.turn_like_a_tower)
    if condition == "fixed":
        occupied = random.Random(seed).choice([(), (6,), (6, 8)])
        occupied = tuple(n for n in occupied if stage.full and n in stage.bins)
    else:
        layout = layouts.draw(seed, condition)
        if marks == "one":
            layout = layouts.of_level(layout, level)
        occupied = layout.occupied
        moves.append(partial(layouts.arrange, layout=layout))
        if marks == "one":  # nobody measures where the phone hangs and the sheet lies
            moves.append(partial(plain.by_eye, layout=layout, seed=seed))
    if error:
        (errors,) = _load("bin_errors")
        faults |= errors.prepare(seed, *error, **photo)._asdict()
        # As if the scene had been built that way.
        moves.insert(0, faults.pop("disturb"))

    def arrange(model):
        for move in moves:
            move(model)

    return {"occupied": occupied, "arrange": arrange, **faults}


def controller(control):
    """Another controller for one episode, as options of multi_bin.run().

    control: its name, and the parts of it that are to work. No part means all.
    """
    if not control:
        return {}
    name, *parts = control
    if name not in CONTROLS:
        raise ValueError(f"Unknown controller: {name}")
    (module,) = _load(CONTROLS[name])
    return module.options(parts)


def _summarize(directory, result):
    """Keep the printed line. Only this one has the seed and the condition."""
    line = json.dumps(result, allow_nan=False) + "\n"
    own = directory / "summary.json"
    own.touch(exist_ok=False)  # never over what another program left there
    own.write_text(line, encoding="utf-8", newline="\n")
    return line


@contextmanager
def _named(begun):
    """An exception tells which episode it ended, if one had begun."""
    try:
        yield
    except BaseException as fault:  # Ctrl+C as well
        if begun:
            fault.episode_id = begun[0]
        raise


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


def main(
    seed: int = 0,
    *,
    record: bool = False,
    condition: str = "fixed",
    error: tuple[str | float, ...] | None = None,
    control: tuple[str, ...] | None = None,
    marks: str = "all",
    level: int = 5,
) -> dict:
    """Choose the fixture only. All bin decisions come from the current image.

    error: a name of scripts/bin_errors.py and its size, to see what it does. Several of
    them follow each other: ("zero", 0.25, "play", 0.25).
    control: see controller(). Without it v0.9.1 drives the arm.
    marks: see MARKS. level: see LEVELS. Only the desk with one mark has all of them.
    An exception has the attribute episode_id when an episode had begun.
    """
    if type(seed) is not int or seed < 0:
        raise ValueError("Expected a non-negative integer seed")
    if condition not in CONDITIONS:
        raise ValueError(f"Expected a condition from {CONDITIONS}")
    if marks not in MARKS:
        raise ValueError(f"Expected marks from {MARKS}")
    if level not in LEVELS or (marks == "all" and level < 5):
        raise ValueError("Expected a level from 1 to 5, and 5 without --marks one")
    fixture = {"tower": True} | _fixture(seed, condition, error, marks, level)
    fixture |= controller(control)
    bins, replay = _experiment()
    frames, begun = [], []
    summary = model = None

    def begin(photos, **options):
        trace = bins.BinRecord(photos, **options)
        begun.append(trace.episode_id)
        return trace

    def sample(stage, active, data):
        nonlocal model
        model = active
        frames.append(replay.snapshot(stage, active, data))

    def save_artifacts(trace):
        """Before the status of the episode is published. A reader may act on it."""
        nonlocal summary
        directory = trace.photos.directory
        if trace.result is None:
            # Expected when every bin is full. There is no motion to judge, so
            # results.csv gets no row.
            result = {
                **case,
                "bin_id": None,
                "episode_id": trace.episode_id,
                "outcome": "stop",
                "elapsed_s": 0.0,
                "reason": trace.stop,
            }
        else:
            result = {**case, "bin_id": trace.bin_id, **trace.result}
            if marks == "one":  # its number in the layout, which the robot never gets
                result["layout_bin"] = trace.body
        line = _summarize(directory, result)
        if record and trace.result is not None:
            replay.save_frames(directory, model, frames, line)
        _publish(seed, trace)
        summary = result

    case = {"seed": seed, "condition": condition}
    if error:
        (errors,) = _load("bin_errors")
        case["error"] = errors.label(error)
    if control:
        case["control"] = " ".join(control)
    if marks != "all":
        case |= {"marks": marks, "level": level}
    with _named(begun):
        try:
            _, _, metrics = bins.run(
                out=RUNS,
                log=True,
                sample=sample if record else None,
                record_factory=begin,
                save_artifacts=save_artifacts,
                **fixture,
            )
        except bins.StartError, bins.MotionError:
            # A stop and a failed move are finished episodes with a stored summary.
            if summary is None:
                raise
        else:
            if "unconfirmed" in metrics:
                raise RuntimeError(metrics["unconfirmed"])
        if summary is None:
            raise RuntimeError("Missing finish decision")
        return summary


def cli() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="Non-negative layout seed")
    parser.add_argument("--record", action="store_true", help="Save model and poses")
    parser.add_argument(
        "--condition",
        choices=CONDITIONS,
        default="fixed",
        help="fixed: only the full bins depend on the seed. layout: the places as well",
    )
    parser.add_argument(
        "--error",
        nargs="+",
        action="extend",
        metavar="NAME SIZE",
        help="errors of the real world, see scripts/bin_errors.py",
    )
    parser.add_argument(
        "--control",
        nargs="+",
        action="extend",
        metavar="NAME",
        help=f"instead of v0.9.1: {', '.join(CONTROLS)}. Its parts may follow",
    )
    parser.add_argument(
        "--marks",
        choices=MARKS,
        default="all",
        help="all: on the desk, the box and the bins. one: a single one on the desk",
    )
    parser.add_argument(
        "--level",
        type=int,
        choices=LEVELS,
        default=5,
        help="with --marks one, from 1 (one box and one bin) to 5 (a tower and three)",
    )
    args = parser.parse_args()
    if args.seed < 0:
        parser.error("--seed must be non-negative")
    try:
        error = None
        if args.error:
            (errors,) = _load("bin_errors")
            error = errors.read(args.error)
        result = main(
            args.seed,
            record=args.record,
            condition=args.condition,
            error=error,
            control=args.control,
            marks=args.marks,
            level=args.level,
        )
    except Exception as exc:  # noqa: BLE001
        # A traceback would end with 1, the code of a verdict.
        expected = isinstance(exc, (OSError, RuntimeError, ValueError))
        kind = "" if expected else f"{type(exc).__name__}: "  # no graphics, for example
        text = f"Episode error: {kind}{exc}\n"
        if hasattr(exc, "episode_id"):  # otherwise none began
            text += f"Its folder: {(RUNS / exc.episode_id).as_posix()}\n"
        parser.exit(2, text)
    print(json.dumps(result, allow_nan=False))
    return 0 if result["outcome"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(cli())
