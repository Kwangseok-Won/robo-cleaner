"""T-07. Run two physical trials and export their logged results for both viewers."""

import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import mujoco as mj
import multi_bin as bins
import numpy as np
from bin_motion import MotionError
from check_scene import ARM_JOINTS, GRIPPER_SITE
from pick_poc import JAWS, touching

OUTPUT = Path("results/compare")


def early_release(moves):
    """Change only the carry gripper goal. The judge and all limits stay intact."""
    opened = next(q[-1] for stage, _, q in moves if stage == "release")
    for stage, duration, goal in moves:
        if stage == "carry":
            goal = goal.copy()
            goal[-1] = opened
        yield stage, duration, goal


def snapshot(stage, model, data):
    tip = data.site(GRIPPER_SITE).xpos.tolist()
    return {
        "t": round(data.time, 9),
        "stage": stage,
        "qpos": data.qpos.tolist(),
        "tip": tip,
        "jaws": len(touching(model, data, "box")[0] & JAWS),
        "links": [data.joint(name).xanchor.tolist() for name in ARM_JOINTS] + [tip],
        "box": data.geom("box").xpos.tolist(),
        "rot": data.joint("box_free").qpos[3:].tolist(),
    }


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_frames(directory, model, frames, summary):
    """Save the very model used to step these poses, including its marker textures.

    summary: the text of summary.json, which is there already. Many episodes take
    equally long, so their files look alike. recording.json comes last and tells what
    belongs to this one, by the hashes of what was written. Another program may have
    changed a file by then.
    """
    binary = np.empty(mj.mj_sizeModel(model), np.uint8)
    mj.mj_saveModel(model, None, binary)
    lines = (json.dumps(f, allow_nan=False, separators=(",", ":")) for f in frames)
    poses = "".join(f"{line}\n" for line in lines)
    parts = {"model.mjb": binary.tobytes(), "frames.jsonl": poses.encode()}
    (directory / "model.mjb").write_bytes(parts["model.mjb"])
    with (directory / "frames.jsonl").open("xb") as stream:
        stream.write(parts["frames.jsonl"])
    parts["summary.json"] = summary.encode()
    hashes = {name: hashlib.sha256(part).hexdigest() for name, part in parts.items()}
    record = {"episode_id": directory.name, "sha256": hashes}
    (directory / "recording.json").write_text(
        json.dumps(record) + "\n", encoding="utf-8", newline="\n"
    )


def results():
    path = Path("logs/results.csv")
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def collect(root, change_moves):
    frames = []

    def sample(stage, model, data):
        frames.append(snapshot(stage, model, data))

    try:
        bins.run(
            tower=True,
            occupied=(6,),
            out=root,
            log=True,
            sample=sample,
            change_moves=change_moves,
        )
    except MotionError:
        if change_moves is None:
            raise
    record = json.loads((root / "latest.json").read_text(encoding="utf-8"))
    with Path("logs/events.jsonl").open(encoding="utf-8") as stream:
        events = [
            e
            for e in map(json.loads, stream)
            if e["episode_id"] == record["episode_id"]
        ]
    if events[0]["bin_id"] != 8 or events[-1]["event"] != "judged":
        raise RuntimeError("Missing bin 8 choice or finish event")
    return {
        "episode_id": record["episode_id"],
        "events": events,
        "bins": events[0]["bins"],
        "desk": bins.pick.DESK,
        "width": bins.pick.CONFIG["bin_inside_m"],
        "box_size": bins.stack.SIZE.tolist(),
        "frames": frames,
        "metrics": record["result"],
    }


def generate(root=OUTPUT):
    """Refuse to publish an incomplete pair, repeated ID or unexpected outcome."""
    before = results()
    pair = [collect(root, change) for change in (None, early_release)]
    after = results()
    added = after[len(before) :]
    if after[: len(before)] != before or len(added) != 2:
        raise RuntimeError("R-06: expected exactly two new rows")
    seen = {row["episode_id"] for row in before}
    for episode, row, expected in zip(pair, added, ("success", "failure"), strict=True):
        final = episode["events"][-1]
        if (
            row["episode_id"] in seen
            or row["episode_id"] != episode["episode_id"]
            or row["outcome"] != expected
            or final["outcome"] != expected
            or final["reason"] != row["reason"]
            or final["safety"] != row["safety"]
            or float(row["elapsed_s"]) != episode["frames"][-1]["t"]
        ):
            raise RuntimeError("R-06: inconsistent events, frames or results")
        seen.add(row["episode_id"])
        episode.update(row)
        episode["elapsed_s"] = float(row["elapsed_s"])
        print(row["episode_id"], expected, row["elapsed_s"], row["reason"])
    last = pair[1]["frames"][-1]
    same_time = pair[0]["frames"][len(pair[1]["frames"]) - 1]
    if (
        same_time["t"] != last["t"]
        or same_time["stage"] != "carry"
        or same_time["jaws"] != len(JAWS)
        or last["jaws"] >= len(JAWS)
    ):
        raise RuntimeError("The grip contrast is missing at the failure timestamp")
    if pair[1]["reason"] != "Lost grip at carry":
        raise RuntimeError("Unexpected failure mode")

    model = bins.build("apriltag", bins.BIN_IDS, tower=True, swap=False, occupied=(6,))
    with TemporaryDirectory(dir=root) as tmp:
        binary = Path(tmp) / "model.mjb"
        mj.mj_saveModel(model, str(binary))
        manifest = Path(tmp) / "compare.json"
        manifest.write_text(
            json.dumps(
                {
                    "version": mj.__version__,
                    "nq": model.nq,
                    "model_sha256": checksum(binary),
                    "episodes": pair,
                },
                allow_nan=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        binary.replace(root / binary.name)
        manifest.replace(root / manifest.name)
    print(f"PASS T-07: {len(before)} -> {len(after)} rows, {root / 'compare.json'}")


if __name__ == "__main__":
    generate()
