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
from types import ModuleType, SimpleNamespace

import pytest

from robo_cleaner.config import ROOT, load_config

WAIT = load_config()["decision"]["finish_response_timeout_s"]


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
        self.now, self.jobs, self.listeners, self.services = 0.0, [], [], {}


class Executor:
    """The task node comes first, so an answer is there before the logger has a row."""

    def __init__(self, ros):
        self.ros, self.nodes = ros, []

    def add_node(self, node):
        if node not in self.nodes:
            self.nodes.append(node)

    def remove_node(self, node):
        self.nodes = [other for other in self.nodes if other is not node]

    def spin_once(self, timeout_sec):
        jobs = self.ros.jobs
        ready = [job for node in self.nodes for job in jobs if job[0] is node]
        if not ready:
            self.ros.now += timeout_sec
            return
        jobs.remove(ready[0])
        ready[0][1]()

    def shutdown(self):
        self.nodes = []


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


@pytest.mark.parametrize("lose_reply", [False, True])
def test_a_timeout_goes_back_before_any_callback(ros, session, lose_reply):
    """Also when the check would throw the answer to the first request away."""
    request = finish(session, "a")
    session.executor.remove_node(session.nodes[1])  # the server does not come to it
    for number in (1, 2):
        receipt, reply = session.call(request, lose_reply and number == 1)
        assert reply == {"response": "timeout"} and told(receipt) == NOTHING
        assert ros.now == pytest.approx(number * WAIT)
        assert not session.client.pending  # an answer that still comes is dropped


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


def test_a_request_that_the_server_takes_twice_is_an_error(ros, session):
    request, (node, handle) = finish(session, "a"), ros.services["/judge_episode"]

    def twice(request, reply):
        handle(request, deepcopy(reply))
        return handle(request, reply)

    ros.services["/judge_episode"] = node, twice
    with pytest.raises(RuntimeError, match="callback"):
        session.call(request, False)


@pytest.mark.parametrize("before", [0, 1])
def test_an_answer_that_this_server_did_not_give_is_an_error(ros, session, before):
    """Also when it is the same as the answer of this server to the request before."""
    request, (node, _) = finish(session, "a"), ros.services["/judge_episode"]
    session.judge.physics.clear()
    for _ in range(before):
        receipt, _ = session.call(request, False)
        assert told(receipt) == ("unknown_episode", *NOTHING[1:])

    def other(request, reply):
        return Message(success=False, message="unknown_episode")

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


def test_requests_left_in_the_queue_do_not_use_up_the_refusals(
    ros, session, monkeypatch
):
    """The server comes to both requests of the first episode only in the second."""
    module, trials = import_module("judge_episode"), iter("ab")

    def popen(*args, **pipes):
        return Trial(end_of_trial(next(trials)), 0, *args, **pipes)

    monkeypatch.setattr(module.subprocess, "Popen", popen)
    assert [told(receipt) for receipt in session.run("silent")] == [NOTHING] * 2
    assert [told(receipt) for receipt in session.run("refused")] == [
        ("refused", False, False, False, 0, 0, 0),
        ("processed", True, True, False, 1, 1, 1),
    ]


@pytest.mark.parametrize(("status", "others"), [(0, 0), (1, 0), (0, 2)])
def test_a_decision_with_late_answers_still_reaches_the_logger(
    ros, session, monkeypatch, status, others
):
    """The server decides and publishes, but takes longer than the time to wait.

    The row must stay, also when the process of the experiment ends with an error. And
    results of another episode that somebody else published do not stand in for it.
    """
    module = import_module("judge_episode")
    other = module.decide(finish(session, "b"), session.judge.physics["b"])
    somebody = session.nodes[0].create_publisher(None, module.TOPIC, 10)
    for _ in range(others):
        somebody.publish(Message(data=json.dumps(other)))
    session.wait(lambda: len(session.deliveries) == others, WAIT, "Not delivered")
    node, handle = ros.services["/judge_episode"]

    def slow(*args):
        ros.now += 1.1 * WAIT
        return handle(*args)

    ros.services["/judge_episode"] = node, slow
    trial = partial(Trial, end_of_trial("a"), status)
    monkeypatch.setattr(module.subprocess, "Popen", trial)
    if status:
        with pytest.raises(RuntimeError, match="did not complete"):
            session.run("success")
    else:
        # Both timeouts go back first, before the logger has the decision.
        assert [told(receipt) for receipt in session.run("success")] == [
            ("timeout", True, True, False, 1, 0, 0),
            ("timeout", True, True, True, 2, 0, 0),
        ]
    assert [r["episode_id"] for r in session.deliveries] == ["b"] * others + ["a"] * 2
    assert module.row_count("a") == 1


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
