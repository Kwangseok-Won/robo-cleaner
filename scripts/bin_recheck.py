"""Remove evidence in one stationary episode and reconsider before grasping."""

import argparse
from pathlib import Path

import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from pick_poc import Workspace


def observe(image, tag, area, previous):
    """Decide from this exposure only. The previous choice labels a reroute."""
    scan = {"ids": [], "empty": None, "bins": {}, "target": None}
    try:
        scan["ids"] = sorted(pick.find_markers(image, pick.TAGS[tag], unique=True))
        seen = bins.sense(image, tag, bins.BIN_IDS, tower=True)
        scan["empty"] = list(seen.empty)
        scan["bins"] = {str(k): v.tolist() for k, v in seen.bins.items()}
        target, _ = bins.plan(seen, None, True, area)
    except ValueError as exc:
        return dict(scan, decision="STOP", reason=str(exc))
    changed = previous is not None and target != previous
    return dict(scan, decision="REROUTE" if changed else "SELECT", target=target)


def run(tag, out):
    """One model, one standby state, three independently rendered RGB frames."""
    record = bins.Episode(out)
    scans = []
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
                renderer.update_scene(data, camera="top")
                image = renderer.render()
                record.capture(name, image, data.time)
                previous = scans[-1]["target"] if scans else None
                scan = observe(image, tag, area, previous)
                scans.append(dict(scan, seq=len(scans) + 1, photo=name))
                np.testing.assert_array_equal(data.qpos, initial)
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
