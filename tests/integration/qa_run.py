"""Day 11. Replay a seed across both entry points and reconcile the logs.

Run explicitly with `uv run --locked pytest -q tests/integration/qa_run.py`.
These acceptance tests stay outside default discovery pending runner approval.
"""

import csv
import json
import os
import subprocess
import sys

import pytest

from robo_cleaner.config import ROOT

STATES = [
    "SELECT",
    "standby",
    "unfold",
    "prepare",
    "approach",
    "descend",
    "close",
    "hold",
    "lift",
    "carry",
    "lower",
    "release",
    "retreat",
    "settle",
    "FINISH",
]


def invoke(directory, *entry, seed="0"):
    return subprocess.run(
        [sys.executable, *entry, "--seed", seed],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
def test_seed_zero_repeats_motion_and_appends_one_result_per_episode(tmp_path):
    logs = tmp_path / "logs"
    ids = []
    traces = []
    results = []
    for entry in [(ROOT / "src/run.py",), ("-m", "robo_cleaner.run")]:
        process = invoke(tmp_path, *entry)
        assert process.returncode == 0, process.stderr
        (line,) = process.stdout.splitlines()
        summary = json.loads(line)
        assert summary["seed"] == 0 and summary["bin_id"] == 8
        key = summary["episode_id"]
        assert key and key not in ids
        ids.append(key)

        rows = csv_rows(logs / "results.csv")
        assert [r["episode_id"] for r in rows] == ids
        assert rows[:-1] == results
        results = rows
        assert all(str(summary[k]) == v for k, v in rows[-1].items())
        assert summary["outcome"] == "success" and summary["reason"] == ""
        assert summary["safety"] == "clear" and summary["environment"] == "core"

        lines = (logs / "events.jsonl").read_text(encoding="utf-8").splitlines()
        events = list(map(json.loads, lines))
        assert {e["episode_id"] for e in events} == set(ids)
        episode = [e for e in events if e["episode_id"] == key]
        assert episode[0]["empty"] == [7, 8] and episode[0]["bin_id"] == 8
        assert episode[-1]["attempt"] == 1 and episode[-1]["event"] == "judged"
        assert episode[-1]["outcome"] == summary["outcome"]
        trace = csv_rows(logs / "run_0.csv")
        assert list(trace[0]) == ["t_s", "state"]
        assert [r["state"] for r in trace] == STATES
        transitions = [(float(r["t_s"]), r["state"]) for r in trace]
        assert transitions == [(e["sim_time_s"], e["stage"]) for e in episode]
        assert transitions[0][0] == 0 and transitions[-1][0] == summary["elapsed_s"]
        traces.append(transitions)
    assert traces[0] == traces[1]
    assert all(results[0][k] == results[1][k] for k in results[0] if k != "episode_id")


def test_invalid_seed_rejected_before_logging(tmp_path):
    process = invoke(tmp_path, "-m", "robo_cleaner.run", seed="invalid")
    assert process.returncode != 0
    assert "--seed" in process.stderr
    assert not (tmp_path / "logs").exists()
