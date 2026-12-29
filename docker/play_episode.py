"""Play a recorded episode after RViz subscribes. Use ROS system Python in Docker."""

import hashlib
import json
import os
import subprocess
import sys
import time

import rclpy
from compare_bag import Comparison
from recheck_bag import DISPLAY_INTERVAL_S, check_trace
from rosbag2_interfaces.srv import IsPaused, Resume
from sensor_msgs.msg import Image
from std_msgs.msg import String
from visualization_msgs.msg import MarkerArray

viewer = int(sys.argv[1])
verify = sys.argv[2] == "verify"
recheck = sys.argv[3] == "recheck"
comparison = Comparison("/input/compare.json") if sys.argv[3] == "compare" else None
bag_path = comparison.build(sys.argv[4]) if comparison else sys.argv[4]
camera = "/camera/top/image_raw" if recheck else "/episode/overview"
expected = (
    ["SCAN", "SELECT", "SCAN", "SELECT", "SCAN", "STOP"]
    if recheck
    else [
        "capture",
        "sense",
        "select",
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
        "PASS",
    ]
)
events = []
results = []
images = []
markers = []
rgb = []
labels = []
frame_count = 3 if recheck else 167


def image(message):
    if message.encoding == "rgb8" and len(message.data) == 640 * 480 * 3:
        images.append(message.header.stamp)
        if recheck:
            rgb.append(hashlib.sha256(message.data).hexdigest())


def marker_array(message):
    if comparison:
        markers.append(message)
        return
    if any(m.text for m in message.markers):
        markers.append(message.markers[0].header.stamp)
        if recheck:
            labels.append({m.text for m in message.markers if m.text})


def complete():
    if comparison:
        return (
            len(results) >= len(comparison.results)
            and len(events) >= len(comparison.events)
            and (not verify or len(markers) >= len(comparison.markers))
        )
    if not results or len(events) < len(expected):
        return False
    if not verify:
        return True
    return len(images) >= frame_count and len(markers) >= frame_count


def stage(message):
    event = json.loads(message.data)
    if comparison:
        events.append(event)
        print(
            f"{event['episode_id'][:8]} {event['sim_time_s']:5.3f}s "
            f"{event['stage']} {event['event']}",
            event.get("outcome", ""),
            event["reason"],
        )
        return
    if not events:
        print("Episode", event["episode_id"])
    events.append(event)
    if recheck:
        detail = event["reason"]
        if event["bin_id"] is not None:
            detail = f"bin {event['bin_id']}"
        print(
            f"Capture {event['capture_seq']}, event {event['seq']}: "
            f"{event['stage']} -> {event['next_stage']}  {detail}"
        )
        return
    detail = event["detail"] if event["stage"] in ("sense", "select", "PASS") else ""
    print(f"{event['sim_time_s']:5.2f}s  {event['stage']}", detail)


def verdict(message):
    results.append(json.loads(message.data))


def check_viewer():
    try:
        os.kill(viewer, 0)
    except ProcessLookupError:
        sys.exit("RViz closed before playback finished.")


def wait_until(ready, node, deadline, failure, player=None):
    """Keep the node running until ready() holds."""
    while not ready():
        check_viewer()
        if time.monotonic() > deadline or (player and player.poll() is not None):
            sys.exit(failure)
        rclpy.spin_once(node, timeout_sec=0.1)


def subscribe(node):
    topics = [
        (String, "/episode/stage", stage, 32),
        (String, "/episode/result", verdict, 2),
    ]
    if verify:
        topics.append((MarkerArray, "/episode/markers", marker_array, 32))
        if not comparison:
            topics.append((Image, camera, image, 32))
    return [node.create_subscription(*topic) for topic in topics]


def start_playback(node, player, topics):
    """Resume the paused player when it knows everyone who listens.

    What it sends before that is lost. A fixed delay can lose every event at t=0 under
    heavy rendering load.
    """
    deadline = time.monotonic() + 20
    replayed = (*topics, "/clock", "/episode/stage", "/episode/result")
    wait_until(
        lambda: all(node.count_publishers(t) for t in replayed),
        node,
        deadline,
        "Player did not publish the replay topics before start.",
        player,
    )
    # The player looks up an unknown message type before it accepts a reader. It knows
    # the types that it publishes, so make our readers only now.
    subscriptions = subscribe(node)
    resume = node.create_client(Resume, "/rosbag2_player/resume")
    probe = node.create_client(IsPaused, "/rosbag2_player/is_paused")
    wait_until(
        lambda: (
            resume.service_is_ready()
            and probe.service_is_ready()
            and all(sub.get_publisher_count() for sub in subscriptions)
        ),
        node,
        deadline,
        "Player did not match all replay subscriptions before start.",
        player,
    )
    # We may see the player before it sees us. It accepts readers in the order in which
    # they are made, so an answer to the last one shows that it knows them all.
    answers = []
    while not any(answer.done() for answer in answers):
        check_viewer()
        if player.poll() is not None or time.monotonic() > deadline:
            sys.exit("Player did not find this node before start.")
        answers.append(probe.call_async(IsPaused.Request()))
        rclpy.spin_until_future_complete(node, answers[-1], timeout_sec=1)
    # This answer can be lost among the first images and comes again only after 3 s.
    # The first event also shows that the playback runs.
    resumed = resume.call_async(Resume.Request())
    wait_until(
        lambda: resumed.done() or events,
        node,
        time.monotonic() + 10,
        "No response from the rosbag2 resume service.",
        player,
    )


with rclpy.init():
    node = rclpy.create_node("replay_check")
    topics = ["/episode/markers"] if comparison else [camera, "/episode/markers"]
    # Our own subscriptions come later, so these are the ones of the viewer.
    wait_until(
        lambda: all(node.count_subscribers(t) for t in topics),
        node,
        time.monotonic() + 30,
        f"RViz did not subscribe to {topics}.",
    )
    args = [
        "ros2",
        "bag",
        "play",
        bag_path,
        "--start-paused",
        "--wait-for-all-acked",
        "8000",
        "--progress-bar-update-rate",
        "0",
    ]
    if verify or not sys.stdin.isatty():
        args.append("--disable-keyboard-controls")
    if not verify:
        args.extend(["--rate", "0.5"])
    player = subprocess.Popen(args)
    try:
        start_playback(node, player, topics)
        while player.poll() is None:
            check_viewer()
            rclpy.spin_once(node, timeout_sec=0.1)
        if player.returncode:
            sys.exit(f"ros2 bag play failed ({player.returncode}).")
        deadline = time.monotonic() + 2
        while not complete() and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        if player.poll() is None:
            player.terminate()
            player.wait(timeout=5)

    if comparison:
        if events != comparison.events or results != comparison.results:
            sys.exit("Comparison events or results differ from the paired log.")
        if verify and markers != comparison.markers:
            sys.exit("Missing, out-of-order or inconsistent paired marker frames.")
        check_viewer()
        print(
            f"PASS RViz 2 replay (bin 8 comparison, {len(events)} events, "
            f"{len(results)} results, {len(comparison.markers)} frames)"
        )
        sys.exit(0)
    if [e["stage"] for e in events] != expected or len(results) != 1:
        sys.exit("Missing or out-of-order episode events.")
    result = results[0]
    if not all(
        e["episode_id"] == result["episode_id"] and e["seq"] == seq
        for seq, e in enumerate(events, 1)
    ):
        sys.exit("Mismatched episode IDs or sequence numbers.")
    if recheck:
        check_trace(events, result)
    elif (
        result["status"] != "PASS"
        or result["result"]["target"] != 8
        or result["result"]["time_s"] != events[-1]["sim_time_s"]
        or result["result"] != events[-1]["detail"]
    ):
        sys.exit("Unexpected final placement.")
    if verify:
        stamps = [s.sec * 10**9 + s.nanosec for s in images]
        period = DISPLAY_INTERVAL_S * 10**9 if recheck else 50_000_000
        if stamps != [i * period for i in range(frame_count)] or images != markers:
            sys.exit("Missing or unsynchronized image and marker frames.")
        if recheck and (
            rgb != [e["rgb_sha256"] for e in events[::2]]
            or len(set(rgb)) != 3
            or not all(
                f"E{a['seq']:02}-{b['seq']:02}" in captions
                and f"{a['stage']}/{b['stage']}/{b['next_stage']}" in captions
                for a, b, captions in zip(
                    events[::2], events[1::2], labels, strict=True
                )
            )
            or "BIN-8" not in labels[0]
            or "BIN-7" not in labels[1]
            or "TARGET-CLEARED" not in labels[2]
            or any(text.startswith("BIN-") for text in labels[2])
        ):
            sys.exit("Incorrect recheck photos or marker labels.")
    check_viewer()
    print("PASS RViz 2 replay", "(pre-grasp STOP)" if recheck else "(placement)")
