"""Remove evidence in one stationary episode and reconsider before grasping."""

import argparse
import hashlib
from itertools import count
from pathlib import Path

import bin_capture
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from pick_poc import Workspace

from robo_cleaner.logging import logger


def observe(image, tag, area, previous):
    """Decide from this exposure only. The previous choice labels a reroute."""
    scan = {"ids": [], "empty": None, "bins": {}, "target": None}
    try:
        camera, found = pick.calibrate_frame(image, tag, (), bins.RIM)
        scan["ids"] = sorted(found)
        scan["camera"] = camera.tolist()
        seen = bins.sense(image, tag, bins.BIN_IDS, tower=True)
        # It takes a second look at the small markers, so it may have found more.
        scan["ids"] = sorted({*found, *seen.bins, pick.BOX})
        scan["empty"] = list(seen.empty)
        scan["bins"] = {str(k): v.tolist() for k, v in seen.bins.items()}
        target, _ = bins.plan(seen, None, True, area)
    except ValueError as exc:
        return dict(scan, decision="STOP", reason=str(exc))
    changed = previous is not None and target != previous
    return dict(scan, decision="REROUTE" if changed else "SELECT", target=target)


def log_capture(record, scan, tag, image, sequence):
    """Emit transitions in observation order, even when the clock is stopped."""
    photo = record.photos.get(scan["photo"]) or {}
    shared = {
        "episode_id": record.directory.name,
        "event": "transition",
        "attempt": 0,
        "capture_seq": scan["seq"],
        "photo": photo.get("path"),
        "captured_at": photo.get("captured_at"),
        "sim_time_s": scan["sim_time_s"],
        "rgb_sha256": hashlib.sha256(image.tobytes()).hexdigest()
        if image is not None
        else None,
        "tag": tag,
        "ids": scan["ids"],
        "empty": scan["empty"],
        "bins": scan["bins"],
        "camera": scan.get("camera"),
        "target": "box" if scan["empty"] is not None else None,
    }

    def transition(row, stage, destination, *, reason="", bin_id=None):
        logger.write_event(
            dict(
                shared,
                seq=next(sequence),
                row=row,
                stage=stage,
                next_stage=destination,
                reason=reason,
                bin_id=bin_id,
            )
        )

    if scan["empty"] is None:
        transition(14, "SCAN", "STOP", reason=scan["reason"])
    else:
        transition(1, "SCAN", "SELECT")
        if scan["target"] is not None:
            transition(10, "SELECT", "SCAN", bin_id=scan["target"])
            return
        transition(15, "SELECT", "STOP", reason=scan["reason"])
    transition(22, "STOP", "FINISH", reason=scan["reason"])


def run(tag, out):
    """One model, one standby state, three independently rendered RGB frames."""
    record = bins.Episode(out)
    scans = []
    sequence = count(1)
    try:
        model = bins.build(tag, bins.BIN_IDS, tower=True, swap=False, occupied=(6,))
        data = bins.start(model)
        area = Workspace.from_model(model)
        initial = data.qpos.copy()
        # Only the fixture knows which printed surfaces are removed.
        grid = [f"grid_8_{i}" for i in range(bins.TASK["grid_cells"] ** 2)]
        changes = [("top", []), ("no_grid", grid), ("no_marker", ["marker_8"])]
        with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
            for name, remove in changes:
                for surface in remove:
                    model.geom(surface).rgba[3] = 0
                seq = len(scans) + 1
                try:
                    image = bin_capture.read(renderer, data, record.directory.name, seq)
                except ValueError as exc:
                    # Reject a stale packet before saving it as a new exposure.
                    image = None
                    scan = {
                        "ids": [],
                        "empty": None,
                        "bins": {},
                        "target": None,
                        "decision": "STOP",
                        "reason": str(exc),
                    }
                else:
                    record.capture(name, image, data.time)
                    previous = scans[-1]["target"] if scans else None
                    scan = observe(image, tag, area, previous)
                scans.append(
                    dict(
                        scan,
                        seq=seq,
                        sim_time_s=data.time,
                        photo=name if image is not None else None,
                    )
                )
                np.testing.assert_array_equal(data.qpos, initial)
                log_capture(record, scans[-1], tag, image, sequence)
                if scan["decision"] == "STOP":
                    return record.publish(
                        "STOP", reason=scan["reason"], observations=scans
                    )
        raise RuntimeError("No stop after removing the rim marker")
    except Exception as exc:
        record.publish("ERROR", reason=str(exc), observations=scans)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", choices=("apriltag", "4x4"), default="apriltag")
    parser.add_argument("--out", type=Path, default=Path("results/recheck"))
    args = parser.parse_args()
    try:
        record = run(args.tag, args.out)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    print("Episode", record["episode_id"])
    for scan in record["observations"]:
        print(scan["seq"], scan["decision"], scan["target"] or scan["reason"])
    return 1  # Same STOP exit status as multi_bin.py.


if __name__ == "__main__":
    raise SystemExit(main())
