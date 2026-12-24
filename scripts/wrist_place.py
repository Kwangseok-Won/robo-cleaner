"""Lift a free box, turn it about the vertical axis, then set it down.

Negative angles are clockwise when viewed from above. The arm plans from a
single image. Only the independent checks and output traces use actual poses.
"""

import argparse
import csv
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
from pick_by_camera import GRASPS, READY
from pick_poc import (
    CLOSED,
    JAWS,
    PAN,
    PERIOD,
    TIP,
    check_workspace,
    default_workspace,
    drive_stage,
    touching,
    waypoint,
)

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_spec

TASK = pick.CONFIG["wrist_place"]
LIMIT = stack.STACK["alignment_max_deg"]
ANGLES = {"bin": (-30, -45, -60, -90, -180), "home": (-90, -180), "stack": (-90, -180)}


def make_model(destination, angle, tag):
    """Set up the exercise before the first frame. Never alter a live free joint."""
    stacking = destination == "stack"
    scene = "stack_boxes.xml" if stacking else "pick_place.xml"
    spec = load_spec(ROOT / "scenes" / scene)
    # The source long side starts along +Y to leave clockwise wrist travel.
    spec.body("box").quat = [np.sqrt(0.5), 0, 0, np.sqrt(0.5)]
    if stacking and angle == -180:
        # Prepare the second exercise with the support along Y instead of X.
        spec.body("support").quat = spec.body("box").quat.copy()
    return pick.make_model(tag, stack=stacking, spec=spec)


def plan(destination, angle, observation, undo=False, *, workspace=None):
    """Compensate for the offset between the wrist axis and the gripping site."""
    spot, yaw, goal, *support = observation
    turn = np.deg2rad(angle)
    jaw = yaw - np.pi / 2
    final = jaw if undo else jaw + turn
    radial = spot - PAN
    tangent = np.array([-radial[1], radial[0]]) / np.linalg.norm(radial)
    grip = GRASPS["wider"]
    start = spot - grip["shift"] * np.array([np.cos(jaw), np.sin(jaw)])
    z = pick.DESK + stack.HEIGHT / 2 + stack.STACK["release_offset_m"]
    if destination == "home":
        goal = spot
    else:
        if destination == "stack":
            if abs(np.sin(yaw + turn - support[0])) > np.sin(np.deg2rad(LIMIT)):
                raise ValueError("Support axis does not match the requested turn")
            z += stack.HEIGHT
        else:
            z += pick.CONFIG["bin_floor_height_m"] + TASK["bin_release_extra_m"]
        # The asymmetric jaws leave a small, direction-dependent release bias.
        offset = (0, 0)
        if angle == -180:
            offset = TASK["half_turn_offset_m"]
        elif abs(angle) < 90:
            offset = TASK["acute_offset_m"]
        c, s = np.cos(final), np.sin(final)
        goal = goal + np.array([[c, -s], [s, c]]) @ offset

    arm = pick.arm_model(READY)
    if workspace is None:
        workspace = default_workspace()
    high = pick.DESK + TASK["lift_height_m"]
    low = pick.DESK + TASK["grip_height_m"]
    opened = grip["opened"]

    def target(xy, height, heading, gap=CLOSED):
        return waypoint(arm, [*xy, height], heading, gap, workspace=workspace)

    closed = target(start, low, jaw)
    lifted = target(spot + TASK["lift_tangent_m"] * tangent, high, jaw)
    rotated = target(spot + TASK["turn_tangent_m"] * tangent, high, jaw + turn)
    above = target(goal, high, final)
    clear = target(goal, high, final, opened)
    moves = [
        ("unfold", TASK["unfold_s"], READY),
        ("approach", TASK["approach_s"], target(start, high, jaw, opened)),
        ("descend", TASK["descend_s"], target(start, low, jaw, opened)),
        ("close", TASK["close_s"], closed),
        ("hold", TASK["hold_s"], closed),
        ("lift", TASK["lift_s"], lifted),
        ("turn", TASK["turn_s"], rotated),
        ("dwell", TASK["hold_s"], rotated),
    ]
    if undo:
        moves.append(("undo", TASK["turn_s"], lifted))
    move = "center" if destination == "home" else "carry"
    return [
        *moves,
        (move, TASK[move + "_s"], above),
        ("lower", TASK["lower_s"], target(goal, z, final)),
        ("release", TASK["release_s"], target(goal, z, final, opened)),
        ("retreat", TASK["retreat_s"], clear),
        ("settle", stack.STACK["stable_s"], clear),
    ]


def check_placement(model, data, destination, origin):
    box = data.geom("box")
    if destination == "stack":
        return stack.check_stack(model, data)[0]
    stack.check_rest(
        model, data, "box", "desk" if destination == "home" else "bin_floor"
    )
    center = origin
    if destination == "bin":
        floor = data.geom("bin_floor")
        center = floor.xpos[:2]
        extent = abs(box.xmat.reshape(3, 3)) @ stack.SIZE / 2
        if np.any(
            abs(box.xpos[:2] - center) + extent[:2] > model.geom("bin_floor").size[:2]
        ):
            raise RuntimeError("Box crosses the bin boundary")
    offset = np.linalg.norm(box.xpos[:2] - center)
    if not offset <= stack.STACK["center_max_m"]:
        raise RuntimeError(f"Centre error {offset * 1000:.2f} mm")
    return offset


def execute(model, data, moves, destination, angle, undo, on_step, workspace):
    dt = model.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    box = data.geom("box")
    origin = box.xpos[:2].copy()
    support = data.geom("support") if destination == "stack" else None
    base = support.xpos[:2].copy() if support is not None else None
    wrist = data.joint("wrist_roll")
    last_yaw = np.arctan2(box.xmat[3], box.xmat[0])
    total = 0.0
    final = 0 if undo else angle
    trace = []
    stable = 0
    for stage, duration, target in moves:
        for _ in drive_stage(model, data, duration, target, steps):
            mj.mj_forward(model, data)
            if data.time > pick.CONFIG["episode_limit_s"] or not workspace.contains(
                data.site(TIP).xpos
            ):
                raise RuntimeError("Time or workspace limit exceeded")
            if box.xpos[2] < workspace.top:
                raise RuntimeError("Dropped box")
            if support is not None and (
                np.linalg.norm(support.xpos[:2] - base)
                > stack.STACK["support_shift_max_m"]
            ):
                raise RuntimeError("Support moved too far")
            current = np.arctan2(box.xmat[3], box.xmat[0])
            delta = current - last_yaw
            total += np.rad2deg(np.arctan2(np.sin(delta), np.cos(delta)))
            last_yaw = current
            jaws = len(JAWS & touching(model, data, "box")[0])
            bottom = box.xpos[2] - abs(box.xmat[6:]) @ (stack.SIZE / 2)
            if (
                stage in ("lift", "turn", "dwell", "undo", "center", "carry", "lower")
                and jaws != 2
            ):
                raise RuntimeError(f"Lost grasp during {stage} at {data.time:.3f} s")
            if stage in ("turn", "dwell", "undo"):
                if box.xmat[8] < np.cos(np.deg2rad(LIMIT)):
                    raise RuntimeError("Box tilted during turn")
                if bottom < pick.DESK + pick.TASK["lift_min_m"]:
                    raise RuntimeError("Box too low to rotate")
                if np.linalg.norm(box.xpos[:2] - origin) > TASK["turn_radius_max_m"]:
                    raise RuntimeError("Carried the box before finishing the turn")
            if stage == "carry":
                obstacle = pick.DESK + pick.CONFIG["bin_wall_height_m"]
                if support is not None:
                    obstacle = support.xpos[2] + abs(support.xmat[6:]) @ (
                        stack.SIZE / 2
                    )
                if bottom <= obstacle:
                    raise RuntimeError("Insufficient clearance")
            if stage == "settle":
                offset = check_placement(model, data, destination, origin)
                if abs(total - final) > LIMIT or box.xmat[8] < np.cos(
                    np.deg2rad(LIMIT)
                ):
                    raise RuntimeError("Incorrect final orientation")
                stable += 1
            trace.append(
                (
                    data.time,
                    stage,
                    total,
                    np.rad2deg(wrist.qpos[0]),
                    jaws,
                    bottom - pick.DESK,
                )
            )
            if on_step:
                on_step(model, data, stage)
        if stage == "lift":
            initial_wrist = wrist.qpos[0]
            yaw_at_lift = total
            if abs(yaw_at_lift) > LIMIT:
                raise RuntimeError("Box turned before lift finished")
        if stage in ("dwell", "undo"):
            desired = angle if stage == "dwell" else 0
            joint_turn = np.rad2deg(wrist.qpos[0] - initial_wrist)
            if (
                max(
                    abs(total - desired),
                    abs(total - yaw_at_lift - desired),
                    abs(joint_turn - desired),
                )
                > LIMIT
            ):
                raise RuntimeError("Wrist or box missed the requested turn")
            print(f"{stage}: wrist {joint_turn:.2f} deg, box {total:.2f} deg")
    np.testing.assert_allclose(stable * dt, stack.STACK["stable_s"])
    print(
        f"Final yaw change {total:.2f} deg, centre error {offset * 1000:.2f} mm, "
        f"{stable} stable steps"
    )
    return trace


def run(destination, angle, tag="apriltag", out=None, on_step=None, *, undo=False):
    if angle not in ANGLES.get(destination, ()):
        raise ValueError(f"Invalid destination or angle. Choices: {ANGLES}")
    if undo and destination != "home":
        raise ValueError("Use --undo only with home")
    model = make_model(destination, angle, tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as camera:

        def save(name, view):
            camera.update_scene(data, camera=view)
            image = camera.render()
            if out:
                path = Path(out) / (name + ".png")
                path.parent.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR)):
                    raise OSError(f"Cannot write {path}")
            return image

        locate = stack.locate if destination == "stack" else pick.locate
        observation = locate(save("top", "top"), tag)
        workspace = check_workspace(model, data)
        moves = plan(destination, angle, observation, undo, workspace=workspace)
        trace = execute(
            model, data, moves, destination, angle, undo, on_step, workspace
        )
        if out:
            save("result", "overview")
            with (Path(out) / "wrist.csv").open(
                "w", newline="", encoding="utf-8"
            ) as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(
                    ["time_s", "stage", "box_turn_deg", "wrist_deg", "jaws", "bottom_m"]
                )
                for t, stage, yaw, joint, jaws, h in trace:
                    writer.writerow(
                        [
                            f"{t:.3f}",
                            stage,
                            f"{yaw:.3f}",
                            f"{joint:.3f}",
                            jaws,
                            f"{h:.6f}",
                        ]
                    )
    print(
        f"PASS wrist {destination} ({angle} deg, undo={undo}, {tag}, {data.time:.2f} s)"
    )
    return model, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", choices=ANGLES)
    parser.add_argument(
        "--angle", type=int, default=-90, help="Signed yaw change in degrees"
    )
    parser.add_argument(
        "--undo", action="store_true", help="Turn back in the air before returning home"
    )
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        run(args.destination, args.angle, args.tag, args.out, undo=args.undo)
    except (ValueError, OSError, RuntimeError, cv2.error) as error:
        parser.exit(1, f"STOP: {error}")


if __name__ == "__main__":
    main()
