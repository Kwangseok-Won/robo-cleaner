"""docker/judge_episode.py without ROS 2: the judge answers late or never.

rclpy is only in the Docker image. Here a list of jobs and a clock stand in for the part
of it that the experiment uses. The session, the judge and the logger are the real ones,
and the last test runs the real trial of scripts/judge_trial.py with them.
docker/check_judge.py checks the same cases with ROS 2 (docker/README.md).
"""

import json
import os
import sys
from copy import deepcopy
from functools import partial
from importlib import import_module
from io import StringIO
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from robo_cleaner.config import ROOT, load_config

WAIT = load_config()["decision"]["finish_response_timeout_s"]
START = 100.0  # of the clock. At 0 a sum and a difference are the same


class Message(SimpleNamespace):
    pass


def as_dict(value):
    if isinstance(value, Message):
        return {name: as_dict(part) for name, part in vars(value).items()}
    return [as_dict(part) for part in value] if isinstance(value, list) else value


class Future:
    reply = None

    def done(self):
        return self.reply is not None

    def result(self):
        return self.reply


class Ros:
    """What is sent waits here until an executor spins the node that it goes to."""

    def __init__(self):
        self.now, self.jobs, self.listeners, self.services = START, [], [], {}


class Executor:
    """The task goes before the judge, and the judge before the logger.

    rclpy keeps no order. This one leaves the least time to the logger.
    """

    def __init__(self, ros):
        self.ros, self.nodes = ros, {}  # every node, and whether to spin it

    def add_node(self, node):
        self.nodes[node] = True

    def remove_node(self, node):
        self.nodes[node] = False

    def spin_once(self, timeout_sec):
        jobs, spun = self.ros.jobs, [node for node, on in self.nodes.items() if on]
        ready = [job for node in spun for job in jobs if job[0] is node]
        if not ready:
            self.ros.now += timeout_sec
            return
        jobs.remove(ready[0])
        ready[0][1]()

    def shutdown(self):
        self.nodes.clear()


class Client:
    """As in rclpy, a number joins an answer to its request. Nobody waits: drop it."""

    def __init__(self, ros, node, name):
        self.ros, self.node, self.name = ros, node, name
        self.number, self.pending = 0, {}

    def service_is_ready(self):
        return self.name in self.ros.services

    def call_async(self, request):
        self.number += 1
        future = self.pending[self.number] = Future()
        job = partial(self.serve, self.number, deepcopy(request))
        self.ros.jobs.append((self.ros.services[self.name][0], job))
        return future

    def serve(self, number, request):
        reply = Message(success=False, message="")
        reply = self.ros.services[self.name][1](request, reply)
        self.ros.jobs.append((self.node, partial(self.take, number, reply)))

    def take(self, number, reply):
        if number in self.pending:
            self.pending.pop(number).reply = reply

    def remove_pending_request(self, future):
        self.pending = {n: f for n, f in self.pending.items() if f is not future}


class Node:
    def __init__(self, ros):
        self.ros = ros

    def create_service(self, kind, name, callback):
        self.ros.services[name] = self, callback

    def create_client(self, kind, name):
        return Client(self.ros, self, name)

    def create_subscription(self, kind, topic, callback, depth):
        self.ros.listeners.append((self, callback))
        return SimpleNamespace(get_publisher_count=lambda: 1)

    def create_publisher(self, kind, topic, depth):
        def publish(message):
            for node, callback in self.ros.listeners:
                self.ros.jobs.append((node, partial(callback, message)))

        return SimpleNamespace(publish=publish, get_subscription_count=lambda: 1)

    def destroy_node(self):
        pass


@pytest.fixture
def ros(monkeypatch, tmp_path):
    ros, nothing = Ros(), lambda: None
    parts = {
        "rclpy": {
            "init": nothing,
            "shutdown": nothing,
            "create_node": lambda name: Node(ros),
        },
        "rclpy.executors": {"SingleThreadedExecutor": partial(Executor, ros)},
        "builtin_interfaces.msg": {"Time": Message},
        "robo_cleaner_interfaces.srv": {
            "JudgeEpisode": SimpleNamespace(Request=Message)
        },
        "rosidl_runtime_py.convert": {"message_to_ordereddict": as_dict},
        "std_msgs.msg": {"String": Message},
    }
    for name, content in parts.items():
        for module in (name.partition(".")[0], name):
            if module not in sys.modules or module == name:
                monkeypatch.setitem(sys.modules, module, ModuleType(module))
        vars(sys.modules[name]).update(content)
    for name in ("judge_episode", "check_judge"):  # leave neither to other tests
        monkeypatch.setitem(sys.modules, name, None)
        del sys.modules[name]
    monkeypatch.syspath_prepend(str(ROOT / "docker"))
    clock = SimpleNamespace(monotonic=lambda: ros.now)
    monkeypatch.setattr(import_module("judge_episode"), "time", clock)
    monkeypatch.chdir(tmp_path)  # for the logs
    return ros


@pytest.fixture
def session(ros):
    with import_module("judge_episode").Session() as session:
        yield session


def end_of_trial(episode):
    """What the trial says at its end: a box rests in bin 8."""
    return {
        "episode_id": episode,
        "bin_id": 8,
        "target_id": 0,
        "center": [0.2, 0.1],
        "capture_ns": 0,
        "end_ns": 10_000_000,
        "end_step": 2,
        "attempts": 1,
        "stop_reason": "",
        "holding_known": True,
        "holding": False,
        "physics": {
            "episode_id": episode,
            "bin_id": 8,
            "samples": [0, 1, 2],
            "step_ns": 5_000_000,
            "stage": "settle",
            "unsafe": False,
            "jaws": 0,
            "failure": "",
        },
    }


def finish(session, episode):
    """The request at the end of a trial. The judge gets its evidence too."""
    task = end_of_trial(episode)
    session.judge.physics[episode] = task.pop("physics")
    return import_module("judge_episode").make_request(task)


class Trial:
    """The process of the experiment: it asks, and once more if it has no result."""

    def __init__(self, task, status, args, **pipes):
        self.task, self.status = task, status
        self.stdin, self.stdout = StringIO(), self.ask()

    def ask(self):
        for _ in range(2):
            yield json.dumps(self.task)
            answer = json.loads(self.stdin.getvalue().splitlines()[-1])
            if answer.get("accepted"):
                return

    def wait(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def let_run(monkeypatch, episodes, status=0, jaws=0):
    """Every run of the session gets one of these trials for the real process."""
    trials = []

    def popen(*args, **pipes):
        task = end_of_trial(episodes[len(trials)])
        task["physics"]["jaws"] = jaws
        trials.append(Trial(task, status, *args, **pipes))
        return trials[-1]

    monkeypatch.setattr(import_module("judge_episode").subprocess, "Popen", popen)
    return trials


def told(receipt):
    """What the server did with this request. Then the results of the episode so far:
    how many the server published, how many the logger has, and how many are rows."""
    request = ("response", "accepted", "published", "cached")
    episode = ("publications", "received", "rows")
    return tuple(receipt[name] for name in request + episode)


NOTHING = "timeout", False, False, False, 0, 0, 0


def handle_one(ros, session):
    """The server takes one request from its queue. Then it stops again."""
    node, handle = ros.services["/judge_episode"]

    def once(*args):
        session.executor.remove_node(node)
        return handle(*args)

    ros.services["/judge_episode"] = node, once
    session.executor.add_node(node)


def slow_down(ros, needs=1.1):
    """The server needs this much of the time to wait for every request."""
    node, handle = ros.services["/judge_episode"]

    def slow(*args):
        ros.now += needs * WAIT
        return handle(*args)

    ros.services["/judge_episode"] = node, slow


def somebody_publishes(session, episode, times=1):
    """Not the judge: a success, as the judge would publish it for the usual trial."""
    success = {
        "episode_id": episode,
        "elapsed_s": 0.01,
        "outcome": "success",
        "reason": "",
        "safety": "clear",
        "environment": "ros2",
    }
    topic = import_module("judge_episode").TOPIC
    publisher = session.nodes[0].create_publisher(None, topic, 10)
    for _ in range(times):
        publisher.publish(Message(data=json.dumps(success)))


def go_wrong(ros, session, patch, what):
    """Break one thing until this patch is undone. The next run is episode a."""
    node, handle = ros.services["/judge_episode"]
    logger = import_module("judge_episode").logger

    def fail(*args):
        raise TimeoutError("disk") if what == "disk" else RuntimeError("not sent")

    def twice(request, reply):
        handle(request, deepcopy(reply))
        return handle(request, reply)

    trials = let_run(patch, "a", status=what == "trial", jaws=what == "result")
    if what == "question":
        patch.setattr(Trial, "ask", lambda self: iter(()))
    elif what == "file":
        Path("logs").mkdir()
        Path("logs/results.csv").write_text("episode_id,outcome\n")
    elif what == "disk":
        patch.setattr(logger, "write_result", fail)
    elif what == "topic":
        patch.setattr(ros, "listeners", [])
    elif what == "server":
        patch.setitem(ros.services, "/judge_episode", (node, twice))
    elif what == "client":
        patch.setattr(session.client, "call_async", fail)
    elif what == "result":
        somebody_publishes(session, "a")
    return trials


@pytest.mark.parametrize("lose_reply", [False, True])
def test_a_timeout_goes_back_before_any_callback(ros, session, lose_reply):
    """Also when the check would throw the answer to the first request away."""
    request = finish(session, "a")
    session.executor.remove_node(session.nodes[1])  # the server does not come to it
    for number in (1, 2):
        receipt, reply = session.call(request, lose_reply and number == 1)
        assert reply == {"response": "timeout"} and told(receipt) == NOTHING
        assert ros.now - START == pytest.approx(number * WAIT)
        assert not session.client.pending  # an answer that still comes is dropped


@pytest.mark.parametrize(
    ("needs", "lose_reply", "end"),
    [(0.75, True, 1), (1.1, True, 1.1), (1.1, False, 1.1)],
)
def test_a_request_has_one_time_to_wait(ros, session, needs, lose_reply, end):
    """The time goes on while the check waits for an answer to throw away."""
    slow_down(ros, needs)
    receipt, reply = session.call(finish(session, "a"), lose_reply)
    assert reply == {"response": "timeout"}
    assert ros.now - START == pytest.approx(end * WAIT)
    assert told(receipt)[:5] == ("timeout", True, True, False, 1)


def test_a_late_answer_is_not_the_answer_to_the_resend(ros, session):
    request, judge = finish(session, "a"), session.nodes[1]
    session.executor.remove_node(judge)
    first, reply = session.call(request, False)
    assert reply == {"response": "timeout"} and told(first) == NOTHING
    session.executor.add_node(judge)  # both requests are in its queue now
    second, reply = session.call(request, False)
    assert reply["response"] == "cached" and reply["result"]["outcome"] == "success"
    assert told(second) == ("cached", True, True, True, 2, 2, 1)
    assert second["request_sha256"] == first["request_sha256"]


@pytest.mark.parametrize("first", ["late", "lost"])
def test_one_callback_for_two_requests_does_not_say_whose_it_is(
    ros, session, monkeypatch, first
):
    """The server decides once, in the second wait, and the resend gets no answer.

    It comes to the late first request then and stops again. Or the first request never
    arrived, and the answer to the resend is lost. Both look the same from here.
    """
    request = finish(session, "a")
    session.executor.remove_node(session.nodes[1])
    assert told(session.call(request, False)[0]) == NOTHING
    if first == "lost":
        ros.jobs.clear()
        monkeypatch.setattr(session.client, "take", lambda *args: None)
    handle_one(ros, session)
    receipt, reply = session.call(request, False)
    assert reply == {"response": "timeout"}
    assert told(receipt) == ("timeout", None, None, None, 1, 1, 1)


def test_a_callback_before_the_resend_is_not_for_it(ros, session, monkeypatch):
    """The answer to the first request is lost. Then the server stops."""
    request = finish(session, "a")
    monkeypatch.setattr(session.client, "take", lambda *args: None)
    receipt, _ = session.call(request, False)
    assert told(receipt) == ("timeout", True, True, False, 1, 1, 1)
    session.executor.remove_node(session.nodes[1])
    receipt, _ = session.call(request, False)
    assert told(receipt) == ("timeout", False, False, False, 1, 1, 1)


def test_late_answers_of_an_episode_do_not_count_for_the_next(ros, session):
    judge = session.nodes[1]
    session.executor.remove_node(judge)
    old = finish(session, "old")
    for _ in range(2):
        assert session.call(old, False)[1] == {"response": "timeout"}
    session.executor.add_node(judge)
    receipt, reply = session.call(finish(session, "new"), False)
    assert told(receipt) == ("processed", True, True, False, 1, 1, 1)
    assert reply["result"]["episode_id"] == receipt["episode_id"] == "new"


def test_a_late_callback_of_another_episode_is_not_for_this_one(ros, session):
    session.executor.remove_node(session.nodes[1])
    assert told(session.call(finish(session, "old"), False)[0]) == NOTHING
    handle_one(ros, session)
    assert told(session.call(finish(session, "new"), False)[0]) == NOTHING
    assert [r["episode_id"] for r in session.deliveries] == ["old"]


def test_a_resend_counts_when_the_first_request_never_arrived(ros, session):
    request = finish(session, "a")
    session.executor.remove_node(session.nodes[1])
    session.call(request, False)
    ros.jobs.clear()
    session.executor.add_node(session.nodes[1])
    receipt, reply = session.call(request, False)
    assert told(receipt) == ("processed", True, True, False, 1, 1, 1)
    assert reply["accepted"] and reply["result"]["outcome"] == "success"


@pytest.mark.parametrize(
    ("later", "answered"), [(False, True), (True, True), (False, False)]
)
def test_a_request_that_the_server_takes_twice_is_an_error(
    ros, session, monkeypatch, later, answered
):
    """Also later, when only the logger is still to come, and without an answer.

    The logger still gets both results.
    """
    node, handle = ros.services["/judge_episode"]
    if not answered:
        monkeypatch.setattr(session.client, "take", lambda *args: None)

    def twice(request, reply):
        again = partial(handle, request, deepcopy(reply))
        ros.jobs.append((node, again)) if later else again()
        return handle(request, reply)

    ros.services["/judge_episode"] = node, twice
    let_run(monkeypatch, "a")
    with pytest.raises(RuntimeError, match="callback") as raised:
        session.run("success")
    assert [r["episode_id"] for r in session.deliveries] == ["a"] * 2
    assert not hasattr(raised.value, "__notes__")


@pytest.mark.parametrize("known", [True, False])
def test_only_the_answer_to_a_published_result_can_be_lost(ros, session, known):
    """The server refuses the request, or another one was faster with its answer."""
    request, client = finish(session, "a"), session.client
    if known:
        answer = Message(success=True, message="processed")
        ros.jobs.append((session.nodes[0], partial(client.take, 1, answer)))
    else:
        session.judge.physics.clear()
    with pytest.raises(RuntimeError, match="Expected a published result"):
        session.call(request, True)


@pytest.mark.parametrize(
    ("before", "too", "answer"),
    [
        (0, False, (False, "unknown_episode")),
        (1, False, (False, "unknown_episode")),  # its answer to the request before
        (0, False, (False, "")),  # an answer that nobody filled in
        (0, False, (False, "timeout")),  # not the word for no answer
        (0, True, (True, "unknown_episode")),  # its own answer is another
    ],
)
def test_an_answer_that_this_server_did_not_give_is_an_error(
    ros, session, before, too, answer
):
    request, (node, handle) = finish(session, "a"), ros.services["/judge_episode"]
    session.judge.physics.clear()
    for _ in range(before):
        receipt, _ = session.call(request, False)
        assert told(receipt) == ("unknown_episode", *NOTHING[1:])

    def other(request, reply):
        if too:
            handle(request, reply)
        return Message(success=answer[0], message=answer[1])

    ros.services["/judge_episode"] = node, other
    with pytest.raises(RuntimeError):
        session.call(request, False)


def test_a_conflict_publishes_nothing_more(ros, session):
    """Another request for an episode that the server has decided."""
    request = finish(session, "a")
    session.call(request, False)
    request.bin_id = [7]
    receipt, _ = session.call(request, False)
    assert told(receipt) == ("conflict", False, False, False, 1, 1, 1)


def test_requests_left_in_the_queue_do_not_use_up_the_refusals(session, monkeypatch):
    """The server comes to both requests of the first episode only in the second."""
    let_run(monkeypatch, "abc")
    refused = "refused", False, False, False, 0, 0, 0
    assert [told(receipt) for receipt in session.run("silent")] == [NOTHING] * 2
    assert [told(receipt) for receipt in session.run("refused")] == [
        refused,
        ("processed", True, True, False, 1, 1, 1),
    ]
    assert [told(receipt) for receipt in session.run("twice")] == [refused] * 2


@pytest.mark.parametrize("status", [0, 1])
@pytest.mark.parametrize("other", ["", "unknown", "decided"])
def test_a_decision_with_late_answers_still_reaches_the_logger(
    ros, session, monkeypatch, status, other
):
    """The server decides and publishes, but takes longer than the time to wait.

    The row must stay, also when the process of the experiment ends with an error. And
    results of another episode that somebody else published do not stand in for it.
    """
    module = import_module("judge_episode")
    if other == "decided":
        session.call(finish(session, "b"), False)
    if other:
        somebody_publishes(session, "b", 2)
        session.wait(lambda: not ros.jobs, WAIT, "Not delivered")
        assert module.row_count("b") == 1
    slow_down(ros)
    let_run(monkeypatch, "a", status)
    if status:
        with pytest.raises(RuntimeError, match="did not complete") as raised:
            session.run("success")
        assert not hasattr(raised.value, "__notes__")
    else:
        # Both timeouts go back first, before the logger has the decision.
        assert [told(receipt) for receipt in session.run("success")] == [
            ("timeout", True, True, False, 1, 0, 0),
            ("timeout", True, True, True, 2, 0, 0),
        ]
    assert [r["episode_id"] for r in session.deliveries][-2:] == ["a"] * 2
    assert module.row_count("a") == 1


def test_a_request_left_in_the_queue_does_not_delay_the_logger(
    ros, session, monkeypatch
):
    """The slow server comes to the first request in the second wait.

    When the trial ends, the resend is still in its queue. It would take all the time
    that the logger has for the result of the first.
    """
    slow_down(ros)
    let_run(monkeypatch, "a")
    assert [told(receipt) for receipt in session.run("late")] == [
        NOTHING,
        ("timeout", None, None, None, 1, 0, 0),
    ]
    assert [r["episode_id"] for r in session.deliveries] == ["a"]
    assert import_module("judge_episode").row_count("a") == 1


@pytest.mark.parametrize("case", ["success", "silent"])
def test_the_server_goes_on_after_a_trial(session, monkeypatch, case):
    """It rests while the logger saves. The next request is for it again."""
    let_run(monkeypatch, "a")
    session.run(case)
    receipt, _ = session.call(finish(session, "b"), False)
    assert told(receipt) == ("processed", True, True, False, 1, 1, 1)


@pytest.mark.parametrize(
    ("case", "early", "error", "rows"),
    [
        ("success", False, "did not publish", ["still_held"]),
        ("late", False, "did not publish", []),
        ("success", True, "Conflicting result", [""]),
    ],
)
def test_a_result_that_the_judge_did_not_publish_is_an_error(
    ros, session, monkeypatch, case, early, error, rows
):
    """Somebody else says success, but the judge says that the gripper still holds it.

    That is before the result of the judge, before the server has the request, or before
    the trial. Then the logger saves it, as the judge does not know the episode so far.
    """
    trials = let_run(monkeypatch, "a", jaws=1)
    somebody_publishes(session, "a")
    if early:
        session.wait(lambda: not ros.jobs, WAIT, "Not delivered")
    with pytest.raises((RuntimeError, ValueError), match=error):
        session.run(case)
    assert not trials[0].stdin.getvalue()
    assert [r["reason"] for r in import_module("check_judge").read_rows()] == rows


@pytest.mark.parametrize(
    ("what", "error", "text"),
    [
        ("file", ValueError, "header"),
        ("disk", TimeoutError, "disk"),  # it is not the end of a wait
        ("topic", TimeoutError, "No result at the ROS logger"),
        ("server", RuntimeError, "callback"),
        ("client", RuntimeError, "not sent"),
        ("result", RuntimeError, "did not publish"),
        ("trial", RuntimeError, "did not complete"),
        ("question", RuntimeError, "did not complete"),
    ],
)
def test_an_error_is_told_once(ros, session, monkeypatch, what, error, text):
    """The trial gets no answer then, unless it fails itself. The next one is fine."""
    with monkeypatch.context() as patch:
        trials = go_wrong(ros, session, patch, what)
        with pytest.raises(error, match=text) as raised:
            session.run("success")
    assert not hasattr(raised.value, "__notes__")
    assert bool(trials[0].stdin.getvalue()) == (what == "trial")
    if what == "file":
        Path("logs/results.csv").unlink()
    let_run(monkeypatch, "b")
    assert [told(receipt) for receipt in session.run("success")] == [
        ("processed", True, True, False, 1, 1, 1)
    ]


def test_the_other_errors_of_a_run_are_notes_to_the_first(ros, session, monkeypatch):
    for what in ("server", "disk"):
        go_wrong(ros, session, monkeypatch, what)
    with pytest.raises(RuntimeError, match="callback") as raised:
        session.run("success")
    assert raised.value.__notes__ == ["Also: TimeoutError('disk')"] * 2


def test_an_error_of_the_last_wait_does_not_hide_the_first(ros, session, monkeypatch):
    """ROS 2 stops at the end of the trial, with the results still on their way."""
    judge, spin_once = session.nodes[1], session.executor.spin_once

    def spin(timeout_sec):
        if not session.executor.nodes[judge]:  # only the last wait goes without it
            raise RuntimeError("shutdown")
        spin_once(timeout_sec)

    monkeypatch.setattr(session.executor, "spin_once", spin)
    slow_down(ros)
    let_run(monkeypatch, "a", status=1)
    with pytest.raises(RuntimeError, match="did not complete") as raised:
        session.run("success")
    assert raised.value.__notes__ == ["Also: RuntimeError('shutdown')"]


def test_a_missing_result_of_another_episode_does_not_take_the_answer_away(
    session, monkeypatch
):
    """The server comes to an old request only now, and its result gets lost."""
    judge, publish = session.nodes[1], session.judge.publisher.publish

    def lose_old(message):
        if json.loads(message.data)["episode_id"] != "old":
            publish(message)

    monkeypatch.setattr(session.judge.publisher, "publish", lose_old)
    session.executor.remove_node(judge)
    session.call(finish(session, "old"), False)
    trials = let_run(monkeypatch, "a")
    with pytest.raises(TimeoutError, match="No result at the ROS logger"):
        session.run("success")
    answer = json.loads(trials[0].stdin.getvalue())
    assert answer["result"]["episode_id"] == "a"


@pytest.mark.parametrize("answered", [True, False])
def test_a_request_that_nobody_can_read_does_not_lose_the_result(
    ros, session, monkeypatch, answered
):
    """Somebody else sends it, and the server fails while the result is on its way.

    The task waits for the logger then, or still for the answer. The result gets saved,
    and the server goes on.
    """
    node, handle = ros.services["/judge_episode"]
    bad = finish(session, "bad")
    bad.target_x_m = [float("nan")]

    def then(request, reply):
        ros.jobs.append((node, partial(handle, bad, deepcopy(reply))))
        return handle(request, reply)

    let_run(monkeypatch, "a")
    with monkeypatch.context() as patch:
        patch.setitem(ros.services, "/judge_episode", (node, then))
        if not answered:
            patch.setattr(session.client, "take", lambda *args: None)
        with pytest.raises(ValueError, match="JSON"):
            session.run("success")
    assert import_module("judge_episode").row_count("a") == 1
    receipt, _ = session.call(finish(session, "b"), False)
    assert told(receipt) == ("processed", True, True, False, 1, 1, 1)


def test_a_result_that_fails_does_not_stop_the_next(ros, session, monkeypatch):
    """The disk fails for the first of two results that come after the last answer."""
    module, errors = import_module("judge_episode"), [OSError("disk")]
    save = module.logger.write_result

    def write(result):
        if errors:
            raise errors.pop()
        save(result)

    monkeypatch.setattr(module.logger, "write_result", write)
    slow_down(ros)
    let_run(monkeypatch, "a")
    with pytest.raises(OSError, match="disk"):
        session.run("success")
    assert module.row_count("a") == 1


def test_a_request_that_was_not_sent_does_not_count(ros, session, monkeypatch):
    """It cannot stand for one that the server takes twice."""
    with monkeypatch.context() as patch:
        go_wrong(ros, session, patch, "client")
        with pytest.raises(RuntimeError, match="not sent"):
            session.call(finish(session, "a"), False)
    go_wrong(ros, session, monkeypatch, "server")
    with pytest.raises(RuntimeError, match="callback"):
        session.call(finish(session, "a"), False)


def test_i04_the_logger_may_be_late_only_after_a_timeout(ros, session):
    """The answer is lost. The logger gets the first result in the second wait."""
    check, sink = import_module("check_judge"), session.nodes[2]
    responses, results, *_ = check.CASES["lost"]
    request = finish(session, "a")
    session.executor.remove_node(sink)
    first, _ = session.call(request, True)
    session.executor.add_node(sink)
    second, _ = session.call(request, False)
    assert told(first) == ("timeout", True, True, False, 1, 0, 0)
    assert told(second) == ("cached", True, True, True, 2, 2, 1)
    check.verify_calls([first, second], responses, results, "success")
    for calls in (
        [first | {"publications": 0}, second],
        [first | {"received": 2, "rows": 1, "outcome": "success"}, second],
        [first | {"rows": 1}, second],
        [first | {"outcome": "success"}, second],
        [first, second | {"received": 1}],
    ):
        with pytest.raises(ValueError):
            check.verify_calls(calls, responses, results, "success")


@pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
def test_i04_the_trial_resends_once_and_records_the_failure(ros):
    """The whole check of these cases, with the real trial in its own process."""
    report = import_module("check_judge").run_group(("lost", "late", "silent"))
    cases = report["cases"].items()
    assert {name: [told(r) for r in case["receipts"]] for name, case in cases} == {
        "lost": [
            ("timeout", True, True, False, 1, 1, 1),
            ("cached", True, True, True, 2, 2, 1),
        ],
        "late": [NOTHING, ("cached", True, True, True, 2, 2, 1)],
        "silent": [NOTHING, NOTHING],
    }
