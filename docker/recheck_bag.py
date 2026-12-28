"""Build the pre-grasp RViz replay from one logged episode and its actual photos."""

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from math import cos, sin
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

import rosbag2_py as bag
from builtin_interfaces.msg import Time
from geometry_msgs.msg import Point, Quaternion, Transform, TransformStamped, Vector3
from rclpy.serialization import serialize_message
from rosgraph_msgs.msg import Clock
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import Image
from std_msgs.msg import ColorRGBA, Header, String
from tf2_msgs.msg import TFMessage
from visualization_msgs.msg import Marker, MarkerArray

# The source clock stays at zero. Give each exposure its own display time.
DISPLAY_INTERVAL_S = 2


def check_trace(events, result):
    """Reject incomplete, stale or mixed evidence before showing the demo."""
    if (
        len(events) != 6
        or not result["episode_id"]
        or result["status"] != "STOP"
        or result["result"] is not None
        or result["stop_reason"] != "Missing marker IDs: [8]"
    ):
        raise ValueError("Expected six transitions ending in a pre-grasp stop")
    stages = ["SCAN", "SELECT", "SCAN", "SELECT", "SCAN", "STOP", "FINISH"]
    if (
        [e["row"] for e in events] != [1, 10, 1, 10, 14, 22]
        or [e["bin_id"] for e in events] != [None, 8, None, 7, None, None]
        or [e["stage"] for e in events] != stages[:-1]
        or [e["next_stage"] for e in events] != stages[1:]
    ):
        raise ValueError("Unexpected transitions or bin selection")
    for index, event in enumerate(events):
        capture = index // 2
        if (
            event["episode_id"] != result["episode_id"]
            or event["event"] != "transition"
            or event["seq"] != index + 1
            or event["capture_seq"] != capture + 1
            or event["attempt"] != 0
            or event["sim_time_s"] != 0
            or event["reason"] != (result["stop_reason"] if capture == 2 else "")
            or event["target"] != (None if capture == 2 else "box")
            or event["empty"] != ([7, 8], [7], None)[capture]
            or (8 in event["ids"]) != (capture < 2)
            or (capture == 2 and event["bins"])
        ):
            raise ValueError(f"Inconsistent capture or stop at event {index + 1}")
        for key in (
            "photo",
            "rgb_sha256",
            "captured_at",
            "camera",
            "bins",
            "ids",
            "tag",
        ):
            if event[key] != events[2 * capture][key]:
                raise ValueError(f"Different {key} for one exposure")


def load_capture(folder, record, event):
    name = ("top", "no_grid", "no_marker")[event["capture_seq"] - 1]
    photo = record["photos"][name]
    expected = f"{record['episode_id']}/{name}.png"
    if (
        event["photo"] != expected
        or photo["path"] != expected
        or photo["captured_at"] != event["captured_at"]
        or photo["sim_time_s"] != event["sim_time_s"]
    ):
        raise ValueError(f"Photo metadata mismatch: {name}")
    # OpenCV belongs to the project environment, ROS to system Python.
    raw = subprocess.check_output(
        [
            "uv",
            "run",
            "--locked",
            "python",
            "-c",
            (
                "import cv2,sys; a=cv2.imread(sys.argv[1]); "
                "sys.stdout.buffer.write(cv2.cvtColor(a,cv2.COLOR_BGR2RGB).tobytes())"
            ),
            str(folder / expected),
        ]
    )
    if (
        len(raw) != 640 * 480 * 3
        or hashlib.sha256(raw).hexdigest() != event["rgb_sha256"]
    ):
        raise ValueError(f"Photo data mismatch: {name}")
    return raw


def vector(xyz, cls=Point):
    return cls(x=float(xyz[0]), y=float(xyz[1]), z=float(xyz[2]))


def camera_transform(stamp, pose):
    x, y, z, w = Rotation.from_matrix([row[:3] for row in pose[:3]]).as_quat().tolist()
    tf = TransformStamped(
        header=Header(frame_id="world", stamp=stamp),
        child_frame_id="camera_top",
        transform=Transform(
            translation=vector([row[3] for row in pose[:3]], Vector3),
            rotation=Quaternion(x=x, y=y, z=z, w=w),
        ),
    )
    return TFMessage(transforms=[tf])


def markers(stamp, first, last):
    header = Header(frame_id="world", stamp=stamp)
    items = [Marker(header=header, action=Marker.DELETEALL)]
    gold, gray, white = (1.0, 0.74, 0.21), (0.60, 0.69, 0.81), (0.96, 0.98, 1.0)
    cyan, mint, red = (0.32, 0.89, 0.98), (0.34, 0.94, 0.65), (1.0, 0.43, 0.36)

    def add(kind, color, scale, xyz=(0, 0, 0), points=(), text=""):
        marker = Marker(header=header, ns="decision", id=len(items), type=kind)
        marker.pose.position = vector(xyz)
        marker.pose.orientation.w = 1.0
        marker.scale = vector(scale, Vector3)
        marker.color = ColorRGBA(r=color[0], g=color[1], b=color[2], a=1.0)
        marker.points = [vector(p) for p in points]
        marker.text = text
        items.append(marker)

    def label(pos, text, color, size):
        add(Marker.TEXT_VIEW_FACING, color, [0, 0, size], xyz=pos, text=text)

    def panel(offset, height):
        # Align the labels with the view in bin8.rviz.
        return (0.145 + offset * sin(0.75), offset * cos(0.75), height)

    seq = first["capture_seq"]
    target = last["bin_id"]
    sequence = f"E{first['seq']:02}-{last['seq']:02}"
    trace = f"{first['stage']}/{last['stage']}/{last['next_stage']}"
    label(panel(-0.123, 0.925), sequence, gray, 0.021)
    label(panel(0.06, 0.925), trace, gray, 0.021)
    label(panel(-0.123, 0.855), f"{seq:02}/03", gold, 0.031)
    label(
        panel(0.06, 0.855),
        ("SELECT", "REROUTE", "STOP")[seq - 1],
        white if target else red,
        0.037,
    )
    label(
        panel(0, 0.795),
        ("ALL-MARKERS", "GRID-8-REMOVED", "ID-8-MISSING")[seq - 1],
        cyan,
        0.025,
    )
    for color, width, end in ((gray, 0.002, 0.18), (cyan, 0.004, -0.18 + 0.12 * seq)):
        add(
            Marker.LINE_STRIP,
            color,
            [width, 0, 0],
            points=[panel(-0.18, 0.76), panel(end, 0.76)],
        )
    if target:
        label(panel(0, 0.668), f"BIN-{target}", mint, 0.051)
        label(
            panel(0, 0.603), "EMPTY:" + ",".join(map(str, last["empty"])), white, 0.021
        )
    else:
        label(panel(0, 0.668), "NO-GRASP", red, 0.046)
        label(panel(0, 0.603), "TARGET-CLEARED", white, 0.021)
    for number, (x, y) in last["bins"].items():
        goal = int(number) == target
        color = mint if goal else gray
        corners = [
            (x + a * 0.055, y + b * 0.055, 0.407)
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1))
        ]
        add(Marker.LINE_STRIP, color, [0.006 if goal else 0.002, 0, 0], points=corners)
        label((x, y, 0.419), number, color, 0.034)
    return MarkerArray(markers=items)


def build(folder, log, destination):
    record = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
    episode_id = record["episode_id"]
    if str(UUID(episode_id)) != episode_id or record["photos"]["settled"] is not None:
        raise ValueError("Expected an unplaced episode with a UUID")
    with log.open(encoding="utf-8") as stream:
        events = [
            event
            for event in map(json.loads, stream)
            if event["episode_id"] == episode_id
        ]
    result = {k: record[k] for k in ("episode_id", "status", "result", "stop_reason")}
    check_trace(events, result)
    epoch = round(datetime.fromisoformat(record["started_at"]).timestamp() * 1e9)
    topics = set()
    writer = bag.SequentialWriter()

    def write(topic, msg, timestamp):
        if topic not in topics:
            topics.add(topic)
            cls = type(msg)
            msg_type = cls.__module__.split(".")[0] + "/msg/" + cls.__name__
            writer.create_topic(
                bag.TopicMetadata(
                    id=len(topics),
                    name=topic,
                    type=msg_type,
                    serialization_format="cdr",
                )
            )
        writer.write(topic, serialize_message(msg), timestamp)

    with TemporaryDirectory() as temp:
        options = Path(temp) / "options.yaml"
        options.write_text("compression: Zstd\ncompressionLevel: Slow\n")
        writer.open(
            bag.StorageOptions(
                uri=str(destination), storage_id="mcap", storage_config_uri=str(options)
            ),
            bag.ConverterOptions("cdr", "cdr"),
        )
        try:
            for first, last in zip(events[::2], events[1::2], strict=True):
                stamp = Time(sec=(first["capture_seq"] - 1) * DISPLAY_INTERVAL_S)
                timestamp = epoch + stamp.sec * 10**9
                image = Image(
                    header=Header(frame_id="camera_top", stamp=stamp),
                    height=480,
                    width=640,
                    encoding="rgb8",
                    step=1920,
                )
                image.data.frombytes(load_capture(folder, record, first))
                write("/clock", Clock(clock=stamp), timestamp)
                write("/tf", camera_transform(stamp, first["camera"]), timestamp)
                write("/camera/top/image_raw", image, timestamp)
                for event in (first, last):
                    write("/episode/stage", String(data=json.dumps(event)), timestamp)
                write("/episode/markers", markers(stamp, first, last), timestamp)
            write("/episode/result", String(data=json.dumps(result)), timestamp)
        finally:
            writer.close()
    return next(destination.glob("*.mcap"))


if __name__ == "__main__":
    print(build(*map(Path, sys.argv[1:])))
