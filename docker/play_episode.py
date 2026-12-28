"""Play a recorded episode after RViz subscribes. Use ROS system Python in Docker."""

import hashlib
import json
import os
import subprocess
import sys
import time

import rclpy
from recheck_bag import DISPLAY_INTERVAL_S, check_trace
from sensor_msgs.msg import Image
from std_msgs.msg import String
from visualization_msgs.msg import MarkerArray

viewer = int(sys.argv[1])
verify = sys.argv[2] == "verify"
recheck = sys.argv[3] == "recheck"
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
    if any(m.text for m in message.markers):
        markers.append(message.markers[0].header.stamp)
        if recheck:
            labels.append({m.text for m in message.markers if m.text})


def complete():
    if not results or len(events) < len(expected):
        return False
    if not verify:
        return True
    return len(images) >= frame_count and len(markers) >= frame_count


def stage(message):
    event = json.loads(message.data)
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


def check_viewer():
    try:
        os.kill(viewer, 0)
    except ProcessLookupError:
        sys.exit("RViz closed before playback finished.")


with rclpy.init():
    node = rclpy.create_node("replay_check")
    node.create_subscription(String, "/episode/stage", stage, 32)
    node.create_subscription(
        String, "/episode/result", lambda m: results.append(json.loads(m.data)), 1
    )
    deadline = time.monotonic() + 30
    while not all(node.count_subscribers(t) for t in (camera, "/episode/markers")):
        check_viewer()
        if time.monotonic() > deadline:
            sys.exit("RViz did not subscribe to both the image and markers.")
        rclpy.spin_once(node, timeout_sec=0.1)

    # Count the viewer's subscriptions before adding our own.
    if verify:
        node.create_subscription(Image, camera, image, 32)
        node.create_subscription(MarkerArray, "/episode/markers", marker_array, 32)
    args = [
        "ros2",
        "bag",
        "play",
        sys.argv[4],
        "--delay",
        "1",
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
