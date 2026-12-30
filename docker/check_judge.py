"""Run T-07 on the project logs and I-04 in a separate fault-injection directory."""

import argparse
import csv
import json
import re
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from judge_episode import Session

EVENTS = Path("logs/events.jsonl")
RESULTS = Path("logs/results.csv")
STAGES = [
    "standby",
    "unfold",
    "prepare",
    "approach",
    "descend",
    "close",
    "hold",
    "lift",
    "carry",
]
SETTLE = ["lower", "release", "retreat", "settle"]
LOST = "Lost grip at carry"
# Expected client observations, results that the server published by the end of each
# call, and independent physical outcomes.
CASES = {
    "success": (["processed"], [1], "success", ""),
    "failure": (["processed"], [1], "failure", LOST),
    "refused": (["refused", "processed"], [0, 1], "success", ""),
    "lost": (["timeout", "cached"], [1, 2], "failure", LOST),
    "twice": (["refused", "refused"], [0, 0], None, "judge_unavailable"),
    "gap": (["processed"], [1], "indeterminate", "missing_samples"),
    # The server handles the first request only after its timeout.
    "late": (["timeout", "cached"], [0, 2], "success", ""),
    # It handles neither. Keep this the last of a session: both stay in its queue.
    "silent": (["timeout", "timeout"], [0, 0], None, "judge_unavailable"),
}


def expect(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def read_rows():
    if not RESULTS.exists():
        return []
    with RESULTS.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def verify_calls(calls, responses, results, outcome):
    expect("responses", [c["response"] for c in calls], responses)
    first = calls[0]
    if not first["episode_id"] or not re.fullmatch(
        "[a-f0-9]{64}", first["request_sha256"]
    ):
        raise ValueError("Missing episode ID or serialized request digest")
    before = 0
    for call, total in zip(calls, results, strict=True):
        for key in ("episode_id", "request_sha256"):
            expect(key, call[key], first[key])
        accepted = total > before
        expect("server acknowledgement", call["accepted"], accepted)
        expect("cached decision", call["cached"], call["response"] == "cached")
        expect("publication", call["published"], accepted)
        expect("publications for ID", call["publications"], total)
        # A timeout goes back at once. The logger can get these results later.
        fewest = 0 if call["response"] == "timeout" else total
        received = call["received"]
        if not fewest <= received <= total:
            raise ValueError(f"logger deliveries: {received}, not {fewest} to {total}")
        expect("CSV rows for ID", call["rows"], int(received > 0))
        expect("subscriber outcome", call["outcome"], outcome if received else None)
        before = total
    return first["episode_id"]


def verify_events(events, episode, responses, outcome, reason):
    stages = STAGES if outcome == "failure" else STAGES + SETTLE
    expect("selection", events[0]["empty"], [7, 8])
    expected = [("SELECT", "selected", "", None)]
    expected.extend((stage, "started", "", None) for stage in stages)
    if outcome == "failure":
        expected.append(("carry", "stopped", LOST, None))
    for n, response in enumerate(responses, 1):
        expected.append(("FINISH", "requested", "", n))
        if response in ("refused", "timeout"):
            cause = "request_refused" if response == "refused" else "response_timeout"
            expected.append(("FINISH", "unconfirmed", cause, n))
    if outcome is None:
        expected.append(("FINISH", "error", reason, None))
        expect("R-06", events[-1]["r06"], "failure")
    else:
        expected.append(("FINISH", "judged", reason, len(responses)))
        expect("logged outcome", events[-1]["outcome"], outcome)
    actual = [(e["stage"], e["event"], e["reason"], e.get("requests")) for e in events]
    expect("motion and retry history", actual, expected)
    previous = 0
    for n, event in enumerate(events, 1):
        expect("event ID", event["episode_id"], episode)
        expect("event sequence", event["seq"], n)
        expect("selected bin", event["bin_id"], 8)
        if event["sim_time_s"] < previous:
            raise ValueError("Simulation time went backwards")
        previous = event["sim_time_s"]
        if event["stage"] == "FINISH":
            expect("physical grasp attempts", event["attempt"], 1)
            expect("frozen simulation clock", previous, events[-1]["sim_time_s"])


def run_group(names):
    rows = read_rows()
    before = len(rows)
    cases = {}
    with Session() as session:
        for name in names:
            responses, results, outcome, reason = CASES[name]
            prefix = EVENTS.read_bytes() if EVENTS.exists() else b""
            calls = session.run(name)
            episode = verify_calls(calls, responses, results, outcome)
            content = EVENTS.read_bytes()
            if not content.startswith(prefix):
                raise ValueError("Earlier events were overwritten")
            events = list(map(json.loads, content[len(prefix) :].splitlines()))
            verify_events(events, episode, responses, outcome, reason)
            updated = read_rows()
            if updated[: len(rows)] != rows or any(
                r["episode_id"] == episode for r in rows
            ):
                raise ValueError(
                    "Earlier CSV rows were overwritten or an ID was reused"
                )
            added = updated[len(rows) :]
            expect("new CSV rows", len(added), int(outcome is not None))
            if added:
                row = added[0]
                safety = "unknown" if name == "gap" else "clear"
                expect("logged safety", events[-1]["safety"], safety)
                expect(
                    "elapsed time", float(row["elapsed_s"]), events[-1]["sim_time_s"]
                )
                expect(
                    "CSV row",
                    row,
                    {
                        "episode_id": episode,
                        "environment": "ros2",
                        "outcome": outcome,
                        "reason": reason,
                        "safety": safety,
                        "elapsed_s": row["elapsed_s"],
                    },
                )
            cases[name] = {
                "episode_id": episode,
                "events": len(events),
                "receipts": calls,
                "rows": added,
            }
            rows = updated
            verdict = outcome or "expected R-06 failure"
            print(
                f"{name} {episode} {' -> '.join(responses)}: {verdict}, "
                f"received={calls[-1]['received']} CSV={[c['rows'] for c in calls]}"
            )
    return {"before": before, "after": len(rows), "cases": cases}


def check():
    batch = Path("results/ros2") / str(uuid4())
    faults = batch / "i04"
    faults.mkdir(parents=True)
    pair = run_group(("success", "failure"))
    with chdir(faults):
        injected = run_group(("refused", "lost", "twice", "gap", "late", "silent"))
    report = batch / "report.json"
    report.write_text(
        json.dumps({"T-07": pair, "I-04": injected}, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"PASS T-07: {pair['before']} -> {pair['after']} rows, 0 duplicates, 0 missing"
    )
    print("PASS I-04: six isolated cases, four rows, two expected R-06 failures")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--isolated", action="store_true", help="Run in temporary storage"
    )
    if parser.parse_args().isolated:
        with TemporaryDirectory() as tmp, chdir(tmp):
            check()
    else:
        print("Report:", check())
