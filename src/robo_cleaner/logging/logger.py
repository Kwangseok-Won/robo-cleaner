"""Write ordered episode events and independently judged results (single writer)."""

import csv
import io
import json
import math
from decimal import Decimal, InvalidOperation
from pathlib import Path

_EVENTS = Path("logs/events.jsonl")
_RESULTS = Path("logs/results.csv")
_COLUMNS = ("episode_id", "outcome", "elapsed_s", "reason", "safety", "environment")


def _text(value, field, *, optional=False):
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ValueError(f"Invalid {field}")


def _integer(value, field, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"Invalid {field}")


def _validate_record(record, time_field):
    if not isinstance(record, dict):
        raise ValueError("Expected a dictionary")  # noqa: TRY004 - U-09 input contract
    episode = record.get("episode_id")
    _text(episode, "episode_id")
    if "\r" in episode or "\n" in episode:
        raise ValueError("Multiline episode ID")
    seconds = record.get(time_field)
    if (
        type(seconds) not in (int, float)
        or seconds < 0
        or (isinstance(seconds, float) and not math.isfinite(seconds))
    ):
        raise ValueError(f"Invalid {time_field}")


def _append(path, line):
    """Undo a partial append on a write failure. Only one writer owns these files."""
    data = line.encode("utf-8")
    path.parent.mkdir(exist_ok=True)
    with path.open("a+b", buffering=0) as stream:
        start = stream.seek(0, 2)
        if start:
            stream.seek(-1, 2)
            if stream.read(1) != b"\n":
                data = b"\n" + data
        try:
            if stream.write(data) != len(data):
                raise OSError(f"Incomplete write to {path}")
        except OSError:
            stream.truncate(start)
            raise


def _validate_transition(event):
    row = event.get("row")
    _integer(row, "row")
    if row > 23:
        raise ValueError("Transition row out of range")
    _text(event.get("next_stage"), "next_stage")
    _integer(event.get("attempt"), "attempt", minimum=0)
    for field in ("capture_seq", "bin_id", "target"):
        if field not in event:
            raise ValueError(f"Missing {field}")
        if event[field] is not None:
            check = _text if field == "target" else _integer
            check(event[field], field)


def write_event(event: dict) -> None:
    """Append one JSON line. Sequence and state transitions belong to the caller."""
    _validate_record(event, "sim_time_s")
    _integer(event.get("seq"), "seq")
    _text(event.get("stage"), "stage")
    _text(event.get("event"), "event")
    needs_reason = event["event"] in ("stopped", "error")
    if event["event"] == "transition":
        _validate_transition(event)
        needs_reason = event["row"] == 22 or event["next_stage"] in ("STOP", "RETRY")
    _text(event.get("reason"), "reason", optional=not needs_reason)
    try:
        line = json.dumps(
            event, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
    except TypeError as exc:
        raise ValueError("Event data must be JSON serializable") from exc
    _append(_EVENTS, line + "\n")


def _validate_result(result):
    _validate_record(result, "elapsed_s")
    if result.keys() != set(_COLUMNS):
        raise ValueError("Unexpected result columns")
    for field, options in (
        ("outcome", ("success", "failure", "indeterminate")),
        ("safety", ("clear", "violation", "unknown")),
        ("environment", ("core", "ros2")),
    ):
        if result[field] not in options:
            raise ValueError(f"Invalid {field}")
    _text(result["reason"], "reason", optional=result["outcome"] == "success")
    if "\r" in result["reason"] or "\n" in result["reason"]:
        raise ValueError("Multiline result reason")


def _already_written(result):
    """Use the on-disk record across restarts. Compare elapsed time numerically."""
    with _RESULTS.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != list(_COLUMNS):
            raise ValueError("Unexpected results header")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Malformed result row")
            if row["episode_id"] == result["episode_id"]:
                if Decimal(row["elapsed_s"]) != Decimal(
                    str(result["elapsed_s"])
                ) or any(
                    row[key] != result[key] for key in _COLUMNS if key != "elapsed_s"
                ):
                    raise ValueError(f"Conflicting result for {row['episode_id']}")
                return True
    return False


def write_result(result: dict) -> None:
    """Append a verdict once, leaving identical retries and conflicts untouched."""
    _validate_result(result)
    has_header = _RESULTS.exists() and _RESULTS.stat().st_size > 0
    try:
        if has_header and _already_written(result):
            return
    except (csv.Error, InvalidOperation) as exc:
        raise ValueError("Malformed results file") from exc
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=_COLUMNS, lineterminator="\n")
    if not has_header:
        writer.writeheader()
    writer.writerow(result)
    _append(_RESULTS, buffer.getvalue())
