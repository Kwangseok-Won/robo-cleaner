"""Roll a free box on the desk, reacquire its marker, then stack it or roll back."""

import argparse
import copy
import csv
from itertools import pairwise
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
from pick_by_camera import READY
from pick_poc import JAWS, PERIOD, TIP, check_workspace, drive_stage, touching, waypoint

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_spec

ROLL = pick.CONFIG["roll_stack"]
# The outward normal and marker that should face up at each quarter turn.
FACES = {0: ((0, 0, 1), 5), 90: ((0, 1, 0), 7), 180: ((0, 0, -1), 8)}


def make_model(tag):
    spec = load_spec(ROOT / "scenes" / "roll_stack.xml")
    for angle in (90, 180):
        normal, number = FACES[angle]
        # Local x runs along the long edge of the box on all three faces.
        center = np.asarray(normal) * (stack.SIZE + pick.PAPER) / 2
        half = np.deg2rad(-angle / 2)
        pick.stick(
            spec,
            tag,
            spec.body("box"),
            number,
            center,
            stack=True,
            quat=[np.cos(half), np.sin(half), 0, 0],
        )
    return pick.make_model(tag, stack=True, spec=spec)


def check_pose(model, data, angle):
    """Measure the target face normal independently of the marker image."""
    normal, _ = FACES[angle]
    cosine = data.geom("box").xmat[6:] @ normal
    error = np.rad2deg(np.arccos(np.clip(cosine, -1, 1)))
    if not error <= stack.STACK["alignment_max_deg"]:
        raise RuntimeError(f"Wrong face at {angle} deg: error {error:.2f} deg")
    return error


def roll_path(arm, spot, yaw, *, workspace, direction=1, first=True):
    """Push across the short side, reversing the push for a return roll."""
    long_axis = np.array([np.cos(yaw), np.sin(yaw)])
    short_axis = np.array([-np.sin(yaw), np.cos(yaw)])
    origin = spot + ROLL["jaw_offset_m"] * long_axis

    def tip(side, height):
        xy = origin + direction * ROLL[side] * short_axis
        return waypoint(
            arm,
            [*xy, pick.DESK + ROLL[height]],
            yaw,
            ROLL["jaw_gap_rad"],
            workspace=workspace,
        )

    # A quarter turn shifts the centre by one side length without slip.
    # This estimate only clears the camera view. Measure again before moving.
    view_xy = origin + (ROLL["scan_offset_m"] - direction * stack.SIZE[1]) * short_axis
    view = waypoint(
        arm,
        [*view_xy, pick.DESK + ROLL["hover_m"]],
        yaw,
        ROLL["jaw_gap_rad"],
        workspace=workspace,
    )
    path = [
        ("align", ROLL["align_s"], tip("approach_m", "hover_m")),
        ("descend_roll", ROLL["descend_s"], tip("approach_m", "start_height_m")),
        ("touch", ROLL["touch_s"], tip("contact_m", "start_height_m")),
        ("push", ROLL["push_s"], tip("push_m", "raised_height_m")),
        ("roll", ROLL["roll_s"], tip("roll_m", "raised_height_m")),
        ("clear", ROLL["clear_s"], tip("roll_m", "hover_m")),
        ("sidestep", ROLL["sidestep_s"], view),
        ("scan", ROLL["scan_s"], view),
    ]
    if first:
        path.insert(0, ("unfold", ROLL["unfold_s"], READY))
    return path


def pose_error(box, reference):
    """Measure 3D centre drift and full rotation, including yaw."""
    center, axes = reference
    distance = np.linalg.norm(box.xpos - center)
    relative = box.xmat.reshape(3, 3) @ axes.T
    cosine = (np.trace(relative) - 1) / 2
    return distance, np.rad2deg(np.arccos(np.clip(cosine, -1, 1)))


def check_return(model, data, initial):
    """Verify both free boxes against their original positions and orientations."""
    for name, reference in initial.items():
        stack.check_rest(model, data, name, "desk")
        distance, error = pose_error(data.geom(name), reference)
        if not (
            distance <= stack.STACK["center_max_m"]
            and error <= stack.STACK["alignment_max_deg"]
        ):
            raise RuntimeError(f"{name} did not return to its original pose")


def roll_angle(data):
    """Signed rotation about the long axis, continuous across 180 degrees."""
    matrix = data.geom("box").xmat
    degrees = np.rad2deg(np.arctan2(matrix[7], matrix[8]))
    return degrees + 360 if degrees < -90 else degrees


def measure_hold(model, data, target):
    """Keep the current servo commands in a copy, without pausing the task."""
    trial = copy.copy(data)
    start = roll_angle(trial)
    peak = abs(start - target)
    for _ in range(round(stack.STACK["stable_s"] / model.opt.timestep)):
        mj.mj_step(model, trial)
        mj.mj_forward(model, trial)
        peak = max(peak, abs(roll_angle(trial) - target))
    return {
        "target_deg": target,
        "time_s": f"{data.time:.3f}",
        "initial_deg": f"{start:.3f}",
        "final_deg": f"{roll_angle(trial):.3f}",
        "peak_error_deg": f"{peak:.3f}",
        "final_jaws": len(touching(model, trial, "box")[0] & JAWS),
        "within_tolerance": int(peak <= stack.STACK["alignment_max_deg"]),
    }


def save_snapshot(path, rgb):
    if not cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)):
        raise OSError(f"Cannot write {path}")


def run(
    angle,
    tag="apriltag",
    out=None,
    on_step=None,
    *,
    probe_hold=False,
    return_to_start=False,
):
    if angle not in (90, 180):
        raise ValueError("Choose 90 or 180 degrees")
    if probe_hold and not out:
        raise ValueError("--probe-hold requires --out")
    model = make_model(tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    workspace = check_workspace(model, data)
    arm = pick.arm_model(READY)
    dt = model.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    # Reference values are for scoring only. Waypoints use the camera frames.
    initial = {
        name: (data.geom(name).xpos.copy(), data.geom(name).xmat.reshape(3, 3).copy())
        for name in ("box", "support")
    }
    support = initial["support"][0][:2]
    trace = []
    holds = []
    if out:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)

    def monitor(stage):
        if data.time > pick.CONFIG["episode_limit_s"]:
            raise RuntimeError("Episode timed out")
        if not workspace.contains(data.site(TIP).xpos):
            raise RuntimeError("Workspace violation")
        if min(data.geom(name).xpos[2] for name in ("box", "support")) < workspace.top:
            raise RuntimeError("Box fell off the desk")
        if (
            np.linalg.norm(data.geom("support").xpos[:2] - support)
            > stack.STACK["support_shift_max_m"]
        ):
            raise RuntimeError("Support shifted too far")
        if out:
            bodies, geoms = touching(model, data, "box")
            trace.append(
                (
                    f"{data.time:.3f}",
                    stage,
                    f"{roll_angle(data):.3f}",
                    len(bodies & JAWS),
                    int("desk" in geoms),
                    int("support" in geoms),
                )
            )
        if on_step:
            on_step(model, data, stage)

    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as camera:

        def observe(degrees, returning=False):
            camera.update_scene(data, camera="top")
            image = camera.render()
            if out:
                prefix = "back" if returning else "top"
                save_snapshot(out / f"{prefix}_{degrees}.png", image)
            marker = FACES[degrees][1]
            result = stack.locate(image, tag, box_id=marker)
            print(
                f"Marker {marker} at {result[0].round(5)}, "
                f"yaw {np.rad2deg(result[1]):.2f} deg"
            )
            return result

        observation = observe(0)
        turns = list(range(0, angle + 1, 90))
        if return_to_start:
            turns.extend(range(angle - 90, -1, -90))
        for current, target in pairwise(turns):
            hit = False
            direction = 1 if target > current else -1
            next_mark = current + direction * 15
            path = roll_path(
                arm,
                *observation[:2],
                direction=direction,
                first=current == 0,
                workspace=workspace,
            )
            for stage, duration, q in path:
                for _ in drive_stage(model, data, duration, q, steps):
                    mj.mj_forward(model, data)
                    monitor(stage)
                    if stage in ("touch", "push", "roll") and not hit:
                        hit = bool(touching(model, data, "box")[0] & JAWS)
                    if (
                        next_mark != target
                        and direction * (roll_angle(data) - next_mark) >= 0
                    ):
                        print(f"Crossed {next_mark} deg at {data.time:.3f} s")
                        if probe_hold:
                            holds.append(measure_hold(model, data, next_mark))
                        next_mark += direction * 15
            if not hit:
                raise RuntimeError("Expected a jaw-driven turn")
            stack.check_rest(model, data, "box", "desk")
            error = check_pose(model, data, target)
            print(f"Roll {target} deg, face error {error:.2f} deg at {data.time:.2f} s")
            observation = observe(target, returning=direction < 0)
        if return_to_start:
            stable = 0
            for _ in drive_stage(
                model, data, stack.STACK["stable_s"], data.ctrl.copy(), steps
            ):
                mj.mj_forward(model, data)
                monitor("settle")
                check_return(model, data, initial)
                stable += 1
            np.testing.assert_allclose(stable * dt, stack.STACK["stable_s"])
            print(f"Stable for {stable} steps ({stable * dt:.2f} s)")
        else:
            stack.move(
                model, data, observation, monitor, up=FACES[angle][0], unfold=False
            )
        if out:
            camera.update_scene(data, camera="overview")
            save_snapshot(
                out / ("return.png" if return_to_start else "stack.png"),
                camera.render(),
            )
            with (out / "roll.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(
                    ("time_s", "stage", "roll_deg", "jaws", "desk", "support")
                )
                writer.writerows(trace)
            if holds:
                with (out / "hold.csv").open(
                    "w", newline="", encoding="utf-8"
                ) as stream:
                    report = csv.DictWriter(stream, list(holds[0]), lineterminator="\n")
                    report.writeheader()
                    report.writerows(holds)
    error = check_pose(model, data, 0 if return_to_start else angle)
    if return_to_start:
        for name, reference in initial.items():
            distance, rotation = pose_error(data.geom(name), reference)
            print(f"{name} return error: {distance * 1000:.3f} mm, {rotation:.2f} deg")
    result = "return" if return_to_start else "stack"
    print(
        f"PASS roll and {result} ({angle} deg, {tag}, {data.time:.2f} s, "
        f"face error {error:.2f} deg)"
    )
    return model, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--angle", type=int, choices=(90, 180))
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    parser.add_argument("--sheet", type=Path, help="Print eight markers as A4 SVG")
    parser.add_argument(
        "--out", type=Path, help="Save overhead inputs, final view and roll.csv"
    )
    parser.add_argument(
        "--probe-hold", action="store_true", help="Measure mid-roll drift in hold.csv"
    )
    parser.add_argument(
        "--return-to-start",
        action="store_true",
        help="Roll back on the desk instead of stacking",
    )
    args = parser.parse_args()
    if args.sheet:
        if args.angle or args.out or args.probe_hold or args.return_to_start:
            parser.error("Use --sheet separately from the motion options")
        pick.sheet(
            args.sheet, args.tag, stack=True, extra_faces={7: "SIDE", 8: "BOTTOM"}
        )
        return
    if not args.angle:
        parser.error("Choose --angle 90 or --angle 180")
    try:
        run(
            args.angle,
            args.tag,
            args.out,
            probe_hold=args.probe_hold,
            return_to_start=args.return_to_start,
        )
    except (ValueError, RuntimeError, OSError, cv2.error) as error:
        parser.exit(1, f"STOP: {error}\n")


if __name__ == "__main__":
    main()
