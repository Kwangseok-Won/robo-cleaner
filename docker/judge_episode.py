"""ROS 2 transport for the bin experiment. Run with Lyrical's system Python."""

import csv
import hashlib
import json
import subprocess
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import rclpy
from builtin_interfaces.msg import Time
from rclpy.executors import SingleThreadedExecutor
from robo_cleaner_interfaces.srv import JudgeEpisode
from rosidl_runtime_py.convert import message_to_ordereddict
from std_msgs.msg import String

from robo_cleaner.config import ROOT, load_config
from robo_cleaner.logging import logger

DECISION = load_config()["decision"]
SERVICE = "/judge_episode"
TOPIC = "/episode_result"


def request_bytes(request):
    # CDR alignment padding can differ even for identical generated messages.
    return json.dumps(
        message_to_ordereddict(request),
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def stamp(ns):
    seconds, nanos = divmod(ns, 10**9)
    return Time(sec=seconds, nanosec=nanos)


def make_request(task):
    x, y = task["center"]
    return JudgeEpisode.Request(
        episode_id=task["episode_id"],
        end_stamp=stamp(task["end_ns"]),
        end_step=task["end_step"],
        attempts=task["attempts"],
        holding_known=task["holding_known"],
        holding=task["holding"],
        held_object="box" if task["holding"] else "",
        capture_seq=[1],
        capture_stamp=[stamp(task["capture_ns"])],
        target_id=[task["target_id"]],
        bin_id=[task["bin_id"]],
        target_x_m=[x],
        target_y_m=[y],
        stop_reason=task["stop_reason"],
    )


def decide(req, physics):
    """Combine trial's contact/rest checks with independent sample coverage."""
    elapsed_ns = req.end_stamp.sec * 10**9 + req.end_stamp.nanosec
    if (
        req.episode_id != physics["episode_id"]
        or list(req.bin_id) != [physics["bin_id"]]
        or req.end_step * physics["step_ns"] != elapsed_ns
        or req.stop_reason != physics["failure"]
        or req.attempts != 1
        or list(req.capture_seq) != [1]
        or any(
            len(field) != 1
            for field in (
                req.capture_stamp,
                req.target_id,
                req.target_x_m,
                req.target_y_m,
            )
        )
    ):
        raise ValueError("Inconsistent selection or end of trial")
    safety = "violation" if physics["unsafe"] else "clear"
    reason = physics["failure"]
    samples = physics["samples"]
    if len(samples) != req.end_step + 1 or any(n != s for n, s in enumerate(samples)):
        outcome, reason = "indeterminate", "missing_samples"
        if not physics["unsafe"]:
            safety = "unknown"
    elif reason:
        outcome = "failure"
    elif not req.holding_known:
        outcome, reason = "indeterminate", "unknown_grip"
    elif req.holding or req.held_object or physics["jaws"]:
        outcome, reason = "failure", "still_held"
    elif physics["stage"] != "settle":
        outcome, reason = "indeterminate", "missing_settle"
    else:
        outcome = "success"
    return {
        "episode_id": req.episode_id,
        "elapsed_s": elapsed_ns / 1e9,
        "outcome": outcome,
        "reason": reason,
        "safety": safety,
        "environment": "ros2",
    }


class Judge:
    """Serialize callbacks and cache only completed requests for this session."""

    def __init__(self, node):
        self.physics = {}
        self.completed = {}
        self.requests = []
        self.refusals = Counter()  # injected: how many requests of an episode to refuse
        self.publisher = node.create_publisher(String, TOPIC, 10)
        self.server = node.create_service(JudgeEpisode, SERVICE, self.handle)

    def handle(self, request, reply):
        wire = request_bytes(request)
        key = request.episode_id
        reply.success = False
        if key in self.completed:
            original, result = self.completed[key]
            reply.message = "cached" if original == wire else "conflict"
        elif self.refusals[key]:
            self.refusals[key] -= 1
            reply.message = "refused"
        elif key not in self.physics:
            reply.message = "unknown_episode"
        else:
            try:
                result = decide(request, self.physics[key])
            except ValueError:
                reply.message = "inconsistent_request"
            else:
                self.completed[key] = (wire, result)
                reply.message = "processed"
        published = reply.message in ("processed", "cached")
        if published:
            self.publisher.publish(String(data=json.dumps(result, allow_nan=False)))
            reply.success = True
        self.requests.append((wire, reply.success, reply.message, published))
        return reply


def row_count(episode_id):
    path = Path("logs/results.csv")
    if not path.exists():
        return 0
    with path.open(encoding="utf-8", newline="") as stream:
        return sum(r["episode_id"] == episode_id for r in csv.DictReader(stream))


def add_notes(error, others):
    """Say in this error what else went wrong. The same words twice say nothing new."""
    said = [f"Also: {error!r}", *getattr(error, "__notes__", [])]
    for other in others:
        for note in (f"Also: {other!r}", *getattr(other, "__notes__", [])):
            if note not in said:
                said.append(note)
                error.add_note(note)


class Session:
    """One ROS graph with task, judge and single-writer logger nodes.

    An error is told once, in the episode where it happens. The next one can go on.
    With an error before the first one, the session does not start. At its end every
    decision of the judge is saved, also when Ctrl-C or SIGTERM ends it.
    """

    def __enter__(self):
        rclpy.init()
        self.executor = SingleThreadedExecutor()
        self.nodes = [
            rclpy.create_node(name) for name in ("task", "episode_judge", "logger")
        ]
        task, judge, sink = self.nodes
        for node in self.nodes:
            self.executor.add_node(node)
        self.judge = Judge(judge)
        self.client = task.create_client(JudgeEpisode, SERVICE)
        self.sent = []  # the bytes of every request so far
        self.judge_gid = None  # the publisher of the judge. Others can publish, too
        self.deliveries = []  # every result of the judge that the logger took
        self.settled = set()  # the numbers of those, and of the ones given up
        self.errors = []  # what check() still has to tell
        self.subscription = sink.create_subscription(String, TOPIC, self.record, 10)

        def gids():
            return [
                bytes(publisher.endpoint_gid)
                for publisher in judge.get_publishers_info_by_topic(TOPIC)
                if publisher.node_name == judge.get_name()
            ]

        try:
            with self.keep_errors():
                self.wait(
                    lambda: (
                        self.client.service_is_ready()
                        and self.judge.publisher.get_subscription_count() > 0
                        and self.subscription.get_publisher_count() > 0
                        and gids()
                    ),
                    DECISION["discovery_timeout_s"],
                    "ROS service or result subscriber unavailable",
                )
                self.judge_gid, *others = gids()
                if others:  # its server would answer the requests of this one, too
                    raise RuntimeError("Another episode_judge is running")
            self.check()
        except BaseException as error:
            self.__exit__(type(error), error, error.__traceback__)
            raise
        return self

    def __exit__(self, kind, error, trace):
        """Save what the logger did not get. ROS 2 does not bring it any more."""
        taken = {result["episode_id"] for result in self.deliveries}
        for key, (_, result) in self.judge.completed.items():
            # Ctrl-C can come even while the logger saves a result.
            if key not in taken or kind is KeyboardInterrupt:
                with self.keep_errors():
                    logger.write_result(result)
        self.executor.shutdown()
        for node in self.nodes:
            node.destroy_node()
        rclpy.shutdown()
        if error is None:
            self.check()
        add_notes(error, self.errors)  # Ctrl-C came before check() could tell these

    def record(self, message, info):
        """Save a result.

        ROS 2 says which message of which publisher this is. The content does not tell:
        the judge repeats a result for a resend, and somebody else can publish the same.
        """
        result = json.loads(message.data)
        if info["publisher_gid"]["data"] == self.judge_gid:
            self.settled.add(info["publication_sequence_number"])
            self.deliveries.append(result)  # taken, even if saving it fails
        elif result["episode_id"] in self.judge.physics:
            # The judge knows this episode. Nobody else may publish a result for it.
            raise RuntimeError("A result that the judge did not publish")
        logger.write_result(result)

    def wait(self, complete, timeout, error):
        """Raise TimeoutError when the time is over, and only then.

        An error of a callback waits for check(), as the next callback may be fine.
        """
        end = time.monotonic() + timeout
        while not complete():
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(error)
            if not rclpy.ok():
                raise RuntimeError("ROS 2 is shut down")
            with self.keep_errors():
                self.executor.spin_once(timeout_sec=remaining)

    @contextmanager
    def keep_errors(self):
        """An error in here waits for check()."""
        try:
            yield
        except Exception as error:  # noqa: BLE001 - check() raises it
            self.errors.append(error)

    def check(self):
        """Raise the first error since the last check. The others are notes to it."""
        callbacks = Counter(entry[0] for entry in self.judge.requests)
        # The server may handle a request once for every time that it was sent.
        extra = callbacks - Counter(self.sent)
        if extra:
            self.sent += extra.elements()  # the next check starts even
            error = "A ROS service callback without its own request"
            self.errors.append(RuntimeError(error))
        if self.errors:
            (first, *others), self.errors = self.errors, []
            add_notes(first, others)
            raise first

    def published(self):
        """The episode of every result that the server published so far, in order."""
        return [
            json.loads(wire)["episode_id"]
            for wire, _, _, published in self.judge.requests
            if published
        ]

    def missing(self, episode):
        """The numbers of those that the logger did not take yet. None means all."""
        return {
            number
            for number, key in enumerate(self.published(), 1)  # as ROS 2 counts them
            if number not in self.settled and episode in (None, key)
        }

    def wait_for_logger(self, episode=None):
        """Wait until nothing is missing. check() tells it if the time is over first."""
        missing = self.missing(episode)
        with self.keep_errors():
            try:
                self.wait(
                    lambda: not self.missing(episode),
                    DECISION["finish_response_timeout_s"],
                    "No result at the ROS logger",
                )
            except TimeoutError:
                if missing - self.settled:
                    raise
        self.settled |= missing  # these had all the time. Newer ones can still come

    def call(self, request, lose_reply):
        """Send a request once. A timeout goes back at once, with or without a callback.

        The callback can come after the timeout, during a later call. The content of the
        request tells the episodes apart, but a resend has the same content. The service
        handles the requests of its one client in the order sent, so with a callback for
        every send the last one is for this send. With fewer, the missing one is late or
        its request was lost. A callback in this call without an answer can then be for
        either send, and the receipt says None for what the server did with this send.
        """
        key, wire = request.episode_id, request_bytes(request)
        timeout = DECISION["finish_response_timeout_s"]

        def handled():
            return [entry for entry in self.judge.requests if entry[0] == wire]

        before = len(handled())
        end = time.monotonic() + timeout  # for both waits of this send
        future = self.client.call_async(request)
        self.sent.append(wire)  # not before, as nothing is sent when that fails
        number = self.sent.count(wire)
        try:
            if lose_reply:
                # Spin just the server callback first. Discard its pending reply
                # before this single-threaded executor can dispatch it to the client.
                self.wait(
                    lambda: future.done() or len(handled()) > before,
                    end - time.monotonic(),
                    "No server callback before loss injection",
                )
                if not future.done():  # an answer so soon is not from this server
                    if not handled()[-1][3]:
                        self.errors.append(RuntimeError("Expected a published result"))
                    self.client.remove_pending_request(future)
            self.wait(
                future.done, end - time.monotonic(), "JudgeEpisode response timeout"
            )
        except TimeoutError:
            # An answer that still comes is not for the resend. rclpy drops it now.
            self.client.remove_pending_request(future)
            response, own = "timeout", handled()[number - 1 :]
        else:
            answer = future.result()
            response, own = answer.message, handled()[before:][-1:]
            if [entry[1:3] for entry in own] != [(answer.success, answer.message)]:
                self.errors.append(RuntimeError("Service response mismatch"))
        self.check()
        if own:
            _, accepted, message, published = own[0]
            cached = message == "cached"
        else:
            # A callback during this call can be for this send or for an earlier one.
            unknown = len(handled()) > before
            accepted = published = cached = None if unknown else False
        if response != "timeout":
            # A late callback for the first request has published the decision as well.
            self.wait_for_logger(key)
            self.check()  # the server goes on during this wait
        deliveries = [r for r in self.deliveries if r["episode_id"] == key]
        result = deliveries[-1] if deliveries else None
        try:
            rows = row_count(key)
        except KeyError, OSError, ValueError, csv.Error:
            rows = None  # a file that nobody can read does not keep the answer back
        receipt = {
            "episode_id": key,
            "request_sha256": hashlib.sha256(wire).hexdigest(),
            "response": response,
            "accepted": accepted,
            "published": published,
            "cached": cached,
            # The rest is about the whole episode so far.
            "publications": self.published().count(key),
            "received": len(deliveries),
            "rows": rows,
            "outcome": result["outcome"] if result else None,
        }
        if response == "timeout":
            return receipt, {"response": "timeout"}
        return receipt, {
            "response": response,
            "accepted": future.result().success,
            "result": result,
        }

    def save_published(self):
        """Wait until the logger has every result that the server published so far.

        A timeout goes back without this. The server takes nothing from its queue in the
        meantime. A request that is still there could use up the time, and publish one
        more result.
        """
        judge = self.nodes[1]
        self.executor.remove_node(judge)
        self.wait_for_logger()
        self.executor.add_node(judge)

    def run(self, case):
        """The worker waits on the pipe while the task retries a frozen request."""
        args = [
            "uv",
            "run",
            "--locked",
            "--project",
            str(ROOT),
            "python",
            str(ROOT / "scripts/judge_trial.py"),
        ]
        if case in ("failure", "lost"):
            args.append("--early-release")
        if case == "gap":
            args.append("--gap")
        refusals = {"refused": 1, "twice": 2}.get(case, 0)
        silent = {"late": 1, "silent": 2}.get(case, 0)  # calls without a callback
        judge = self.nodes[1]
        calls = []
        with (
            self.keep_errors(),
            subprocess.Popen(
                args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
            ) as worker,
        ):
            for line in worker.stdout:
                task = json.loads(line)
                if not calls:
                    key = task["episode_id"]
                    self.judge.physics[key] = task.pop("physics")
                    self.judge.refusals[key] = refusals
                request = make_request(task)
                # A server that nothing spins leaves the requests in its queue.
                if len(calls) < silent:
                    self.executor.remove_node(judge)
                else:
                    self.executor.add_node(judge)
                receipt, reply = self.call(request, case == "lost" and not calls)
                calls.append(receipt)
                print(json.dumps(reply), file=worker.stdin, flush=True)
            if worker.wait() or not calls:
                raise RuntimeError(f"MuJoCo trial did not complete: {case}")
        # A published result must stay here, also when the trial ends with an error.
        self.save_published()
        self.check()
        return calls
