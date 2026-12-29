"""Exercise the review thread check without GitHub credentials."""

import json
import subprocess
from unittest.mock import Mock

import check_pr_reviews as reviews
import pytest

OWNER = {"login": "Kwangseok-Won", "__typename": "User"}
HEAD = "a" * 40
OLD = "b" * 40


def thread(key, author=OWNER, *, resolved=False, old=False, marker=""):
    review = {
        "author": author,
        "commit": {"oid": OLD if old else HEAD},
        "body": f"PRIVATE <!-- robo-cleaner-ultra:72:{marker} -->",
    }
    comment = {"author": author, "url": f"url/{key}", "pullRequestReview": review}
    return {
        "id": key,
        "isResolved": resolved,
        "isOutdated": old,
        "path": "path.py",
        "line": None if old else 8,
        "originalLine": 5,
        "comments": {"nodes": [comment]},
    }


def page(*nodes, head=HEAD, count=None, more=False, signals=()):
    threads = {
        "totalCount": len(nodes) if count is None else count,
        "nodes": nodes,
        "pageInfo": {"hasNextPage": more, "endCursor": "abc"},
    }
    pr = {"headRefOid": head, "reviewThreads": threads, "reviews": {"nodes": signals}}
    return json.dumps({"data": {"repository": {"pullRequest": pr}}})


def test_all_reviewers_and_pages(monkeypatch, capsys):
    bot = {"login": "chatgpt-codex-connector", "__typename": "Bot"}
    other = {"login": "other", "__typename": "User"}
    first = page(
        thread("self"), thread("ultra", old=True, marker=OLD), count=6, more=True
    )
    last = page(
        thread("bot", bot),
        thread("other", other, marker=HEAD),
        thread("mismatch", marker=OLD),
        thread("closed", resolved=True),
        count=6,
    )
    gh = Mock(side_effect=[first, last])
    monkeypatch.setattr(subprocess, "check_output", gh)
    assert reviews.main(["72", "--json"]) == 1
    assert "cursor=abc" in gh.call_args.args[0]
    output = capsys.readouterr().out
    assert "PRIVATE" not in output
    result = json.loads(output)
    assert result["head"] == HEAD
    rows = result["unresolved"]
    assert [row["source"] for row in rows] == [
        "other",
        "codex-ultra",
        "codex",
        "other",
        "other",
    ]
    assert rows[0]["author"] == OWNER["login"]
    assert rows[1]["outdated"] and rows[1]["line"] == 5


def test_resolved_only(monkeypatch, capsys):
    reply = page(thread("closed", resolved=True))
    monkeypatch.setattr(subprocess, "check_output", Mock(return_value=reply))
    assert reviews.main(["72"]) == 0
    assert "0 unresolved" in capsys.readouterr().out


@pytest.mark.parametrize(
    "responses",
    [
        [page(count=1)],
        [
            page(thread("x", resolved=True), count=2, more=True),
            page(thread("y", resolved=True), count=2, head=OLD),
        ],
        ['{"errors":[{"message":"PRIVATE"}]}'],
        [FileNotFoundError()],
    ],
)
def test_unavailable_or_incomplete(monkeypatch, capsys, responses):
    monkeypatch.setattr(subprocess, "check_output", Mock(side_effect=responses))
    assert reviews.main(["72"]) == 2
    streams = capsys.readouterr()
    assert streams.err and "PRIVATE" not in streams.err
    assert not streams.out


def signal(marker=HEAD, state="COMMENTED"):
    return {
        "author": OWNER,
        "commit": {"oid": marker},
        "body": f"<!-- robo-cleaner-ultra:72:{marker} -->",
        "state": state,
    }


def test_wait_for_current_head(monkeypatch, capsys):
    first = page(signals=[signal(OLD), signal(state="DISMISSED")])
    last = page(signals=[signal()])
    gh = Mock(side_effect=[first, last])
    monkeypatch.setattr(subprocess, "check_output", gh)
    monkeypatch.setattr(reviews.time, "sleep", Mock())
    assert reviews.main(["72", "--wait", "60"]) == 0
    assert gh.call_count == 2
    assert "codex-ultra" in capsys.readouterr().out


def test_wait_times_out(monkeypatch):
    monkeypatch.setattr(subprocess, "check_output", Mock(return_value=page()))
    monkeypatch.setattr(reviews.time, "monotonic", Mock(side_effect=[0, 0, 2]))
    assert reviews.main(["72", "--wait", "1"]) == 3


def test_wait_stops_on_new_head(monkeypatch):
    monkeypatch.setattr(
        subprocess, "check_output", Mock(side_effect=[page(), page(head=OLD)])
    )
    monkeypatch.setattr(reviews.time, "sleep", Mock())
    assert reviews.main(["72", "--wait", "60"]) == 2


def test_wait_never_starts_another_page_at_deadline(monkeypatch):
    clock = Mock(side_effect=[0, 0, 0.5, 1])
    gh = Mock(return_value=page())
    monkeypatch.setattr(subprocess, "check_output", gh)
    monkeypatch.setattr(reviews.time, "monotonic", clock)
    monkeypatch.setattr(reviews.time, "sleep", Mock())
    assert reviews.main(["72", "--wait", "1"]) == 3
    assert gh.call_count == 1
    assert gh.call_args.kwargs["timeout"] == 1


def test_late_signal_does_not_succeed(monkeypatch):
    clock = Mock(side_effect=[0, 0, 0, 1, 1, 20])
    gh = Mock(side_effect=[page(), page(signals=[signal()])])
    monkeypatch.setattr(subprocess, "check_output", gh)
    monkeypatch.setattr(reviews.time, "monotonic", clock)
    monkeypatch.setattr(reviews.time, "sleep", Mock())
    assert reviews.main(["72", "--wait", "2"]) == 3
    assert gh.call_args.kwargs["timeout"] == 1


def test_first_page_hits_wait_deadline(monkeypatch, capsys):
    gh = Mock(side_effect=subprocess.TimeoutExpired("gh", 1))
    monkeypatch.setattr(subprocess, "check_output", gh)
    monkeypatch.setattr(reviews.time, "monotonic", Mock(side_effect=[0, 0, 1.01]))
    assert reviews.main(["72", "--wait", "1"]) == 3
    assert not capsys.readouterr().out


def test_late_thread_during_last_poll_interval(monkeypatch):
    now = [0.0]

    def sleep(seconds):
        now[0] += seconds

    def fetch(*args, **kwargs):
        sleep(0.5)
        return page(thread("new")) if now[0] > 35 else page()

    monkeypatch.setattr(subprocess, "check_output", fetch)
    monkeypatch.setattr(reviews.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(reviews.time, "sleep", sleep)
    assert reviews.main(["72", "--wait", "60"]) == 1
    assert 35 < now[0] < 60


@pytest.mark.parametrize("reopened,expected", [(True, 2), (False, 0)])
def test_confirm_clean_paginated_result(monkeypatch, reopened, expected):
    first = page(thread("x", resolved=True), count=2, more=True)
    last = page(thread("y", resolved=True), count=2)
    again = page(thread("x", resolved=not reopened), count=2, more=True)
    gh = Mock(side_effect=[first, last, again, last])
    monkeypatch.setattr(subprocess, "check_output", gh)
    assert reviews.main(["72"]) == expected
    assert gh.call_count == 4
