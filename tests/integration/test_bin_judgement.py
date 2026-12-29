"""I-04 and T-07. Drive the real motion and judge, isolate only delivery faults."""

import csv
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from robo_cleaner.config import ROOT

pytestmark = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


@pytest.fixture
def experiment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import compare_episodes

    return compare_episodes


def rows():
    path = Path("logs/results.csv")
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def events():
    return [
        json.loads(line)
        for line in Path("logs/events.jsonl").read_text(encoding="utf-8").splitlines()
    ]


def test_t07_two_real_episodes(experiment):
    from robo_cleaner.logging import logger

    logger.write_result(
        {
            "episode_id": "old",
            "outcome": "success",
            "elapsed_s": 1,
            "reason": "",
            "safety": "clear",
            "environment": "core",
        }
    )
    before = rows()
    root = Path("results/compare")
    experiment.generate(root)
    pair = json.loads((root / "compare.json").read_text(encoding="utf-8"))["episodes"]
    assert len(pair) == 2 and (root / "model.mjb").stat().st_size > 0
    assert rows()[: len(before)] == before
    added = rows()[len(before) :]
    assert [row["outcome"] for row in added] == ["success", "failure"]
    assert [row["reason"] for row in added] == ["", "Lost grip at carry"]
    assert len({row["episode_id"] for row in rows()}) == 3
    for row, run in zip(added, pair, strict=True):
        identity = row["episode_id"]
        assert all(str(run[key]) == value for key, value in row.items())
        assert row["safety"] == "clear" and row["environment"] == "core"
        log = [e for e in events() if e["episode_id"] == identity]
        assert run["events"] == log
        assert [e["seq"] for e in log] == list(range(1, len(log) + 1))
        assert log[0]["bin_id"] == 8 and log[0]["empty"] == [7, 8]
        assert log[0]["target"] == "box" and log[0]["capture_seq"] == 1
        stops = [(e["stage"], e["reason"]) for e in log if e["event"] == "stopped"]
        assert stops == ([("carry", row["reason"])] if row["reason"] else [])
        assert log[-1]["stage"] == "FINISH" and log[-1]["outcome"] == row["outcome"]
        assert log[-1]["attempt"] == 1 and log[-1]["reason"] == row["reason"]
        assert run["frames"][-1]["t"] == float(row["elapsed_s"])
        assert all(len(frame["qpos"]) == 27 for frame in run["frames"])
        photo = json.loads((root / identity / "episode.json").read_text("utf-8"))
        assert photo["episode_id"] == identity
        assert (root / log[0]["photo"]).exists()
    assert pair[0]["metrics"]["target"] == 8 and pair[0]["metrics"]["settle_steps"]
    assert pair[0]["frames"][-1]["stage"] == "settle"
    assert pair[1]["frames"][-1]["stage"] == "carry"
    assert pair[1]["metrics"] is None


@pytest.mark.parametrize("fault", ["refused", "lost", "twice", "gap"])
def test_i04_finish_and_delivery(experiment, monkeypatch, fault):
    from bin_record import BinRecord

    requests = []
    deliver = BinRecord.deliver
    observe = BinRecord.observe

    def send(self, request):
        requests.append(request)
        if fault == "twice" or (fault == "refused" and len(requests) == 1):
            return False
        accepted = deliver(self, request)
        if fault == "lost" and len(requests) == 1:
            assert len(rows()) == 1
            raise TimeoutError
        return accepted

    def drop_one(self, stage, model, data):
        if round(data.time / model.opt.timestep) != 10:
            observe(self, stage, model, data)

    monkeypatch.setattr(BinRecord, "deliver", send)
    if fault == "gap":
        monkeypatch.setattr(BinRecord, "observe", drop_one)
    experiment.bins.run(tower=True, occupied=(6,), log=True)
    assert len(requests) == (1 if fault == "gap" else 2)
    assert requests[0] == requests[-1]
    assert len([e for e in events() if e["stage"] == "lift"]) == 1
    final = events()[-1]
    assert final["episode_id"] == requests[0].episode_id and final["stage"] == "FINISH"
    unanswered = [e["reason"] for e in events() if e["event"] == "unconfirmed"]
    refused = ["request_refused"]
    expected = {"refused": refused, "lost": ["response_timeout"], "twice": refused * 2}
    assert unanswered == expected.get(fault, [])
    if fault == "twice":
        assert not rows() and final["event"] == "error"
        assert final["reason"] == "judge_unavailable" and final["r06"] == "failure"
    else:
        (result,) = rows()
        assert result["episode_id"] == final["episode_id"]
        assert final["event"] == "judged" and final["outcome"] == result["outcome"]
        if fault == "gap":
            assert result["outcome"] == "indeterminate"
            assert (
                result["reason"] == "missing_samples" and result["safety"] == "unknown"
            )
        else:
            assert result["outcome"] == "success"


def test_a_failure_that_only_the_service_saw_ends_the_trial(experiment):
    """Play the ROS 2 task. Its service has criteria of its own, such as the grip."""
    command = [sys.executable, str(ROOT / "scripts/judge_trial.py")]
    pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "text": True}
    with subprocess.Popen(command, **pipes) as trial:
        task = json.loads(trial.stdout.readline())
        result = {
            "episode_id": task["episode_id"],
            "outcome": "failure",
            "elapsed_s": task["end_ns"] / 1e9,
            "reason": "still_held",
            "safety": "clear",
            "environment": "ros2",
        }
        reply = {"response": "processed", "accepted": True, "result": result}
        print(json.dumps(reply), file=trial.stdin, flush=True)
    assert task["stop_reason"] == ""  # the arm finished its moves
    assert trial.returncode == 0  # otherwise the task takes it for a crash
    last = events()[-1]
    assert (last["event"], last["reason"]) == ("judged", "still_held")


def test_stop_before_grasp_never_claims_placement(experiment):
    with pytest.raises(ValueError, match="No empty bin"):
        experiment.bins.run(tower=True, occupied=(6, 7, 8), log=True)
    assert not rows()
    assert events()[-1]["attempt"] == 0 and events()[-1]["event"] == "stopped"


def test_another_request_with_the_same_id_is_refused(experiment, monkeypatch):
    from bin_record import BinRecord

    deliver = BinRecord.deliver
    sent = []

    def keep(self, request):
        sent.append((self, request))
        return deliver(self, request)

    monkeypatch.setattr(BinRecord, "deliver", keep)
    experiment.bins.run(tower=True, occupied=(6,), log=True)
    ((record, request),) = sent
    before = rows()
    with pytest.raises(ValueError, match="Conflicting finish request"):
        deliver(record, replace(request, failure="Box fell off the desk"))
    assert rows() == before


def test_a_result_that_cannot_be_written_is_in_the_log(experiment):
    Path("logs").mkdir()
    Path("logs/results.csv").write_text("bad header\n", encoding="utf-8")
    with pytest.raises(OSError, match="Could not record result"):
        experiment.bins.run(tower=True, occupied=(6,), log=True)
    last = events()[-1]
    assert (last["event"], last["reason"]) == ("error", "result_write_failed")
    assert last["r06"] == "failure"
