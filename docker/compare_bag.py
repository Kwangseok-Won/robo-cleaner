"""Replay both logged SO-101 trajectories with one clock and one RViz view."""

import json
from bisect import bisect_right
from itertools import groupby, pairwise
from math import cos, sin
from pathlib import Path

import rosbag2_py as bag
from builtin_interfaces.msg import Time
from geometry_msgs.msg import Quaternion, Vector3
from rclpy.serialization import deserialize_message, serialize_message
from recheck_bag import vector
from rosgraph_msgs.msg import Clock
from std_msgs.msg import ColorRGBA, Header, String
from visualization_msgs.msg import Marker, MarkerArray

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
    "lower",
    "release",
    "retreat",
    "settle",
]
WHITE = (0.96, 0.98, 1.0)
GRAY = (0.64, 0.73, 0.84)
GRID = (0.22, 0.32, 0.45)
GOLD = (1.0, 0.73, 0.22)
CYAN = (0.21, 0.84, 0.98)
ACCENTS = [(0.32, 0.94, 0.68), (1.0, 0.47, 0.37)]


def ns(seconds):
    return round(seconds * 10**9)


def check_episode(episode, success):
    """Require one uninterrupted motion trace and its corresponding logger events."""
    events, frames = episode["events"], episode["frames"]
    end = ns(episode["elapsed_s"])
    times = [ns(frame["t"]) for frame in frames]
    stages = STAGES if success else STAGES[: STAGES.index("carry") + 1]
    starts = [
        (stage, ns(next(group)["t"]))
        for stage, group in groupby(frames, key=lambda f: f["stage"])
    ]
    if (
        not episode["episode_id"]
        or not times
        or times[0] != 0
        or times[-1] != end
        or len({b - a for a, b in pairwise(times)}) != 1
        or end <= 0
        or [stage for stage, _ in starts] != stages
        or set(episode["bins"]) != {"6", "7", "8"}
    ):
        raise ValueError("Unexpected bin-8 motion trace")
    expected = [("SELECT", "selected", 0)]
    expected.extend((stage, "started", t) for stage, t in starts)
    if not success:
        expected.append(("carry", "stopped", end))
    expected.append(("FINISH", "judged", end))
    if (
        [(e["stage"], e["event"], ns(e["sim_time_s"])) for e in events] != expected
        or any(
            e["episode_id"] != episode["episode_id"]
            or e["seq"] != seq
            or e["bin_id"] != 8
            for seq, e in enumerate(events, 1)
        )
        or events[0]["bins"] != episode["bins"]
        or events[0]["empty"] != [7, 8]
        or events[-1]["outcome"] != episode["outcome"]
        or events[-1]["safety"] != episode["safety"]
        or events[-1]["reason"] != episode["reason"]
        or episode["outcome"] != ("success" if success else "failure")
        or (success and (episode["metrics"]["target"] != 8 or episode["reason"]))
        or (
            not success
            and (not episode["reason"] or events[-2]["reason"] != episode["reason"])
        )
    ):
        raise ValueError("Inconsistent bin selection, stages, result or failure cause")
    return times


def panel(header, episode, side, index, trail):
    """Offset the drawing only. The recorded world coordinates stay unchanged."""
    frame = episode["frames"][index]
    done = index == len(episode["frames"]) - 1
    accent = ACCENTS[side]
    outcome = episode["outcome"]
    # Align each centerline with the horizontal axis of compare.rviz.
    shift = (-0.34, 0.34)[side]
    dx, dy = sin(0.55), cos(0.55)
    items = []

    def add(kind, color, scale, xyz=(0, 0, 0), points=(), text=""):
        m = Marker(header=header, ns=outcome, id=len(items), type=kind)
        x, y, z = xyz
        m.pose.position = vector((x + shift * dx, y + shift * dy, z))
        m.pose.orientation.w = 1.0
        m.scale = vector(scale, Vector3)
        m.color = ColorRGBA(r=color[0], g=color[1], b=color[2], a=1.0)
        m.points = [vector(p) for p in points]
        m.text = text
        items.append(m)
        return m

    def label(xyz, text, color, size):
        add(Marker.TEXT_VIEW_FACING, color, (0, 0, size), xyz=xyz, text=text)

    def banner(offset, height):
        return (0.14 + offset * dx, offset * dy, height)

    stage = frame["stage"].upper()
    label(banner(-0.16, 0.97), "BIN-8", GRAY, 0.026)
    label(banner(0.12, 0.97), episode["episode_id"][:8], GRAY, 0.026)
    label(banner(-0.12, 0.91), outcome.upper() if done else stage, accent, 0.038)
    label(banner(0.13, 0.91), f"{frame['t']:.3f}s", WHITE, 0.033)
    # OGRE may render spaces as large gaps in camera-facing text.
    if done and episode["reason"]:
        detail = "-".join(episode["reason"].upper().split())
    elif done:
        detail = f"CENTER-ERR-{episode['metrics']['max_error_mm']:.3f}mm"
    else:
        detail = f"SO-101/{outcome.upper()}"
    label(banner(-0.085, 0.85), detail, WHITE, 0.025)
    label(banner(0.16, 0.85), f"JAWS-{frame['jaws']}/2", accent, 0.025)
    ratio = frame["t"] / episode["elapsed_s"]
    for color, width, end in (
        (GRID, 0.002, 0.25),
        (accent, 0.005, -0.25 + 0.5 * ratio),
    ):
        add(
            Marker.LINE_STRIP,
            color,
            (width, 0, 0),
            points=[banner(-0.25, 0.81), banner(end, 0.81)],
        )

    z = episode["desk"]
    r = episode["width"] / 2
    grid = []
    for i in range(-4, 5):
        grid.extend((0.14 + i * r, y * r, z) for y in (-4, 4))
        grid.extend((0.14 + x * r, i * r, z) for x in (-4, 4))
    add(Marker.LINE_LIST, GRID, (0.001, 0, 0), points=grid)
    for number, (x, y) in episode["bins"].items():
        color = accent if number == "8" else GRAY
        corners = [
            (x + a * r, y + b * r, z + 0.004)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))
        ]
        add(Marker.LINE_STRIP, color, (0.004, 0, 0), points=corners)
        if number == "7":
            label((x, y + r * 1.4, z + 0.006), number, color, 0.026)
        else:
            label((x + r * 1.6, y, z + 0.006), number, color, 0.026)

    add(Marker.LINE_STRIP, GOLD, (0.011, 0, 0), points=frame["links"])
    add(Marker.SPHERE_LIST, WHITE, (0.019,) * 3, points=frame["links"][:-1])
    add(Marker.SPHERE, CYAN, (0.021,) * 3, xyz=frame["tip"])
    if not trail or trail[-1] != frame["tip"]:
        trail.append(frame["tip"])
    add(
        Marker.LINE_STRIP,
        CYAN,
        (0.003, 0, 0),
        points=trail if len(trail) > 1 else trail * 2,
    )
    box = add(Marker.CUBE, accent, episode["box_size"], xyz=frame["box"])
    w, x, y, z = frame["rot"]
    box.pose.orientation = Quaternion(w=w, x=x, y=y, z=z)
    return items


class Comparison:
    """Build an ephemeral MCAP and keep its source messages for playback checks."""

    def __init__(self, path):
        self.pair = json.loads(Path(path).read_text(encoding="utf-8"))["episodes"]
        left, right = self.pair
        if left["episode_id"] == right["episode_id"]:
            raise ValueError("Expected two different episode IDs")
        self.times = [check_episode(left, True), check_episode(right, False)]
        self.events = sorted(
            left["events"] + right["events"], key=lambda e: e["sim_time_s"]
        )
        keys = ("episode_id", "outcome", "elapsed_s", "safety", "reason", "environment")
        self.results = sorted(
            [{key: e[key] for key in keys} for e in self.pair],
            key=lambda e: e["elapsed_s"],
        )
        self.markers = []

    def build(self, destination):
        writer = bag.SequentialWriter()
        writer.open(
            bag.StorageOptions(uri=destination, storage_id="mcap"),
            bag.ConverterOptions("cdr", "cdr"),
        )
        topics = set()

        def write(topic, msg, t):
            if topic not in topics:
                topics.add(topic)
                cls = type(msg)
                writer.create_topic(
                    bag.TopicMetadata(
                        id=len(topics),
                        name=topic,
                        type=cls.__module__.split(".")[0] + "/msg/" + cls.__name__,
                        serialization_format="cdr",
                    )
                )
            payload = serialize_message(msg)
            if isinstance(msg, MarkerArray):
                # Match the float32 colors after ROS wire conversion.
                self.markers.append(deserialize_message(payload, MarkerArray))
            writer.write(topic, payload, 10**9 + t)

        # Draw every tenth physics sample and preserve all exact event times.
        timeline = {t for times in self.times for t in times[::10]}
        timeline.update(ns(event["sim_time_s"]) for event in self.events)
        trails = [[], []]
        try:
            for t in sorted(timeline):
                stamp = Time(sec=t // 10**9, nanosec=t % 10**9)
                header = Header(stamp=stamp, frame_id="world")
                write("/clock", Clock(clock=stamp), t)
                for event in self.events:
                    if ns(event["sim_time_s"]) == t:
                        write("/episode/stage", String(data=json.dumps(event)), t)
                markers = MarkerArray()
                for side, episode in enumerate(self.pair):
                    # Freeze each arm at its own last recorded sample.
                    index = bisect_right(self.times[side], t) - 1
                    markers.markers.extend(
                        panel(header, episode, side, index, trails[side])
                    )
                write("/episode/markers", markers, t)
                for result in self.results:
                    if ns(result["elapsed_s"]) == t:
                        write("/episode/result", String(data=json.dumps(result)), t)
        finally:
            writer.close()
        return str(next(Path(destination).glob("*.mcap")))
