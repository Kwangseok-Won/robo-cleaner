"""U-09: write_event and write_result (docs/tests.md, D06 interface 9, R-06)."""

import csv
import json
from copy import deepcopy
from pathlib import Path

import pytest

EVENTS = Path("logs/events.jsonl")
RESULTS = Path("logs/results.csv")
COLUMNS = ["episode_id", "outcome", "elapsed_s", "reason", "safety", "environment"]


@pytest.fixture(autouse=True)
def isolated_logs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def logger_module():
    # Defer the import so other tests can still run before implementation.
    from robo_cleaner.logging import logger

    return logger


def start_event():
    # D06: simulation time can start at zero. C-01: retain the initial seed.
    return {
        "episode_id": "ep-1",
        "seq": 1,
        "sim_time_s": 0.0,
        "stage": "SCAN",
        "event": "started",
        "reason": "",
        "seed": 0,
    }


def success():
    # R-06: one judged outcome. R-03 includes 120 s. R-05 is separate.
    return {
        "episode_id": "ep-1",
        "outcome": "success",
        "elapsed_s": 120.0,
        "reason": "",
        "safety": "clear",
        "environment": "core",
    }


def read_events():
    lines = EVENTS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def read_results():
    with RESULTS.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == COLUMNS
        return list(reader)


def test_reconstruct_attempts_and_immediate_stop_by_episode():
    logger = logger_module()
    # F-10: preserve the tracked target, row, attempt and reason for each change.
    first = start_event()
    retry = {
        "episode_id": "ep-1",
        "seq": 2,
        "sim_time_s": 2.5,
        "stage": "GRASP",
        "event": "transition",
        "row": 6,
        "next_stage": "RETRY",
        "target": "box",
        "bin_id": 8,
        "capture_seq": 1,
        "attempt": 1,
        "reason": "empty_grasp",
        "photo": "ep-1/grasp.png",
    }
    # D06: a stop can finish without another clock tick (rows 18 and 22).
    stop = dict(
        retry,
        seq=3,
        sim_time_s=6.12,
        capture_seq=2,
        stage="CARRY",
        row=18,
        next_stage="STOP",
        attempt=2,
        reason="out_of_bounds",
        photo="ep-1/carry.png",
    )
    finish = dict(stop, seq=4, stage="STOP", row=22, next_stage="FINISH")
    other = dict(first, episode_id="ep-2")
    events = [first, retry, other, stop, finish]
    expected = deepcopy(events)
    for count, event in enumerate(events, start=1):
        assert logger.write_event(event) is None
        assert read_events() == expected[:count]
    assert not RESULTS.exists() or read_results() == []


def test_stop_before_any_target_has_been_selected():
    # F-10 row 15: an empty bin could not be confirmed before the first pick.
    event = dict(
        start_event(),
        stage="SELECT",
        event="transition",
        row=15,
        next_stage="STOP",
        target=None,
        bin_id=None,
        capture_seq=1,
        attempt=0,
        reason="no_empty_bin",
    )
    expected = deepcopy(event)
    logger_module().write_event(event)
    assert read_events() == [expected]


def test_recheck_distinguishes_three_captures_at_the_same_sim_time():
    # D06: multiple transitions can refer to one capture, all before any grasp.
    first = dict(
        start_event(),
        event="transition",
        row=1,
        next_stage="SELECT",
        capture_seq=1,
        target="box",
        bin_id=None,
        attempt=0,
        photo="ep-1/top.png",
        empty=[7, 8],
    )
    choose = dict(first, seq=2, stage="SELECT", row=10, next_stage="SCAN", bin_id=8)
    second = dict(first, seq=3, capture_seq=2, photo="ep-1/no_grid.png", empty=[7])
    reroute = dict(second, seq=4, stage="SELECT", row=10, next_stage="SCAN", bin_id=7)
    # Row 14: loss of the rim marker invalidates the entire third observation.
    stop = dict(
        first,
        seq=5,
        row=14,
        next_stage="STOP",
        capture_seq=3,
        target=None,
        photo="ep-1/no_marker.png",
        empty=None,
        reason="Missing marker IDs: [8]",
    )
    finish = dict(stop, seq=6, stage="STOP", row=22, next_stage="FINISH")
    events = [first, choose, second, reroute, stop, finish]
    logger = logger_module()
    for event in deepcopy(events):
        logger.write_event(event)
    assert read_events() == events
    assert not RESULTS.exists() or read_results() == []


def test_measurements_and_multiline_detail_stay_in_one_event():
    # U-09: a stopped stage retains the measurement, limit and units for review.
    event = dict(
        start_event(),
        stage="lower",
        sim_time_s=6.12,
        event="stopped",
        reason="support_shift_exceeded",
        observed_mm=5.04,
        limit_mm=5.0,
        detail='support, "A"\n\u0394 > 5 mm',
    )
    expected = deepcopy(event)
    logger_module().write_event(event)
    assert read_events() == [expected]


def test_processing_error_is_an_event_without_a_verdict():
    # I-04: do not invent an outcome after the second processing failure.
    event = dict(
        start_event(),
        event="error",
        stage="FINISH",
        reason="judge_unavailable",
    )
    logger_module().write_event(event)
    assert read_events() == [event]
    assert not RESULTS.exists() or read_results() == []


def test_results_survive_retransmission_and_keep_safety_separate():
    logger = logger_module()
    # T-07: a retry after a different episode must not add a second row.
    passed = dict(success(), safety="violation")
    failed = dict(
        success(),
        episode_id="ep-2",
        outcome="failure",
        elapsed_s=120.1,
        reason='timeout, "carry"',
        environment="ros2",
    )
    # D06: missing samples mean indeterminate, even if processing succeeded.
    unknown = dict(
        success(),
        episode_id="ep-3",
        outcome="indeterminate",
        elapsed_s=0.0,
        reason="missing_samples",
        safety="unknown",
    )
    expected_rows = deepcopy([passed, failed, unknown])
    for result in [passed, failed, unknown, passed.copy()]:
        assert logger.write_result(result) is None
    rows = read_results()
    assert len(rows) == 3
    for row, expected in zip(rows, expected_rows, strict=True):
        row["elapsed_s"] = float(row["elapsed_s"])
        assert row == expected
    assert not EVENTS.exists() or read_events() == []


# D06: keep the original result on retries, even across a restart.
@pytest.mark.parametrize(
    "conflict",
    [
        {"outcome": "failure", "reason": "dropped"},
        {"reason": "completed"},
        {"elapsed_s": 119.9},
        {"safety": "violation"},
        {"environment": "ros2"},
    ],
)
def test_duplicate_or_conflicting_result_after_restart(conflict):
    # R-06: the file, not the current process, is the source of existing IDs.
    RESULTS.parent.mkdir()
    with RESULTS.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(dict(success(), elapsed_s=120))
    before = RESULTS.read_bytes()
    logger = logger_module()
    assert logger.write_result(success()) is None
    assert RESULTS.read_bytes() == before
    with pytest.raises(ValueError):
        logger.write_result(success() | conflict)
    assert RESULTS.read_bytes() == before


# U-09: incomplete records must not be filled with a guessed identity or verdict.
@pytest.mark.parametrize(
    "key", ["episode_id", "seq", "sim_time_s", "stage", "event", "reason"]
)
def test_missing_event_field(key):
    event = start_event()
    del event[key]
    with pytest.raises(ValueError):
        logger_module().write_event(event)
    assert not EVENTS.exists() or read_events() == []


@pytest.mark.parametrize("key", COLUMNS)
def test_missing_result_field(key):
    result = success()
    del result[key]
    with pytest.raises(ValueError):
        logger_module().write_result(result)
    assert not RESULTS.exists() or read_results() == []


# U-09: reject unreadable identities, invalid times and untraceable failures.
@pytest.mark.parametrize(
    "change",
    [
        {"episode_id": " "},
        {"seq": 0},
        {"seq": True},
        {"sim_time_s": -0.01},
        {"sim_time_s": float("nan")},
        {"stage": ""},
        {"event": ""},
        {"event": "stopped", "reason": ""},
        {"event": "error", "reason": None},
        {"event": "transition", "reason": "lost_grip"},
        {"detail": {"distance": float("inf")}},
    ],
)
def test_invalid_event_keeps_prior_lines(change):
    logger = logger_module()
    logger.write_event(start_event())
    before = EVENTS.read_bytes()
    with pytest.raises(ValueError):
        logger.write_event(start_event() | {"seq": 2} | change)
    assert EVENTS.read_bytes() == before


# F-10: a retry, a stop and the final transition all retain the cause.
@pytest.mark.parametrize(
    ("row", "stage", "destination", "reason"),
    [
        (6, "GRASP", "RETRY", ""),
        (18, "CARRY", "STOP", ""),
        (22, "STOP", "FINISH", ""),
        (24, "CARRY", "STOP", "out_of_bounds"),
    ],
)
def test_invalid_transition(row, stage, destination, reason):
    event = dict(
        start_event(),
        event="transition",
        row=row,
        stage=stage,
        next_stage=destination,
        target="box",
        bin_id=8,
        capture_seq=1,
        attempt=1,
        reason=reason,
    )
    with pytest.raises(ValueError):
        logger_module().write_event(event)
    assert not EVENTS.exists() or read_events() == []


# R-06: processing status and a missing reason cannot replace a judged result.
@pytest.mark.parametrize(
    "change",
    [
        {"episode_id": ""},
        {"elapsed_s": -1},
        {"elapsed_s": float("inf")},
        {"outcome": "error"},
        {"outcome": "failure"},
        {"outcome": "indeterminate"},
        {"safety": ""},
        {"safety": "safe"},
        {"environment": ""},
        {"environment": "sim"},
        {"reason": "one\ntwo"},
    ],
)
def test_invalid_result_keeps_prior_rows(change):
    logger = logger_module()
    logger.write_result(success())
    before = RESULTS.read_bytes()
    with pytest.raises(ValueError):
        logger.write_result(success() | {"episode_id": "ep-2"} | change)
    assert RESULTS.read_bytes() == before


# R-06: an unavailable log directory must not count as a completed write.
@pytest.mark.parametrize("kind", ["event", "result"])
def test_write_failure_can_be_retried(kind):
    logger = logger_module()
    blocked = Path("logs")
    blocked.write_text("occupied", encoding="utf-8")
    write, record, read = (
        (logger.write_event, start_event(), read_events)
        if kind == "event"
        else (logger.write_result, success(), read_results)
    )
    with pytest.raises(OSError):
        write(record)
    assert blocked.read_text(encoding="utf-8") == "occupied"
    blocked.rename("original")
    write(record)
    assert len(read()) == 1
