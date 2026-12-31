"""Lift only the upper box, optionally turn it in the air, then place it."""

import argparse
from functools import partial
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
    drive_stage,
    touching,
    waypoint,
)
from wrist_place import LIMIT, TASK, check_placement

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_spec

TOP = pick.CONFIG["top_box"]
DESTINATIONS = ("home", "desk", "bin")
ANGLES = (0, -90)


def make_model(destination, tag):
    """Marker 6 lies on the table or on the raised floor plate of the bin."""
    spec = load_spec(ROOT / "scenes" / "top_box.xml")
    if destination == "bin":
        return pick.make_model(tag, spec=spec)
    target = spec.body("bin")
    xy = target.pos[:2].copy()
    spec.delete(target)
    points = [*pick.TASK["desk_xy_m"], xy]
    for number, point in zip((*pick.DESK_TAGS, pick.DESTINATION), points, strict=True):
        pick.stick(
            spec,
            tag,
            spec.worldbody,
            number,
            [*point, pick.DESK + pick.PAPER / 2],
            stack=False,
        )
    pick.stick(
        spec,
        tag,
        spec.body("box"),
        pick.BOX,
        [0, 0, (stack.HEIGHT + pick.PAPER) / 2],
        stack=False,
    )
    return spec.compile()


def locate(image, destination, tag):
    floor = pick.CONFIG["bin_floor_height_m"] if destination == "bin" else 0
    spot, yaw, goal, _ = pick.marker_poses(
        image, tag, planes=(2 * stack.HEIGHT, floor), verify_box_height=True
    )
    radius = np.linalg.norm(stack.SIZE[:2]) / 2
    target_radius = radius
    if destination == "bin":
        half = pick.CONFIG["bin_inside_m"] / 2 + pick.TASK["wall_thickness_m"]
        target_radius = np.sqrt(2) * half
    if np.linalg.norm(goal - spot) <= radius + target_radius:
        raise ValueError("Target too close to the tower")
    return spot, yaw, goal


def plan(
    destination,
    angle,
    observation,
    workspace,
    *,
    offset=None,
    tilt_max=0.0,
    room=None,
):
    """Plan from the image, known dimensions and isolated arm kinematics.

    offset: correction of the release bias, for a route measured on its own.
    tilt_max: how far the tool may lean, in radians, where the wrist reaches its limit.
    room: how far beside the middle the open jaws come down, in metres. Then they move
    to the middle while they close, instead of pushing the box to the side.
    """
    spot, yaw, goal = observation
    turn = np.deg2rad(angle)
    jaw = yaw - np.pi / 2
    final = jaw + turn
    radial = spot - PAN
    radius = np.linalg.norm(radial)
    if radius == 0:
        raise ValueError("Cannot plan at the shoulder axis")
    tangent = np.array([-radial[1], radial[0]]) / radius
    grip = GRASPS["wider"]
    beside = TOP["grip_shift_m"] if room is None else room
    start = spot - beside * np.array([np.cos(jaw), np.sin(jaw)])
    z = pick.DESK + stack.HEIGHT / 2 + stack.STACK["release_offset_m"]
    if destination == "home":
        goal = spot
        z += stack.HEIGHT
    elif destination == "bin":
        z += pick.CONFIG["bin_floor_height_m"] + TASK["bin_release_extra_m"]

    # Compensation for measured release bias during straight transport.
    if destination != "home" and not angle:
        goal = goal + (TOP["straight_offset_m"] if offset is None else offset)
    arm = pick.arm_model(READY)
    high = pick.DESK + TOP["lift_height_m"]
    low = pick.DESK + TASK["grip_height_m"] + stack.HEIGHT
    opened = grip["opened"]

    def target(xy, height, heading, gap=CLOSED):
        solve = partial(waypoint, arm, [*xy, height], heading, gap, workspace=workspace)
        try:
            return solve()
        except ValueError:
            if not tilt_max:
                raise
            return solve(pitch_offset=-tilt_max)

    closed = target(start if room is None else spot, low, jaw)
    lifted = target(spot, high, jaw)
    above = target(goal, high, final)
    clear = target(goal, high, final, opened)
    # Enter from the side. A direct path from ready can strike the upper box.
    moves = [
        ("unfold", TASK["unfold_s"], READY),
        (
            "prepare",
            TASK["approach_s"],
            target(start + TOP["sidestep_m"] * tangent, high, jaw, opened),
        ),
        ("approach", TASK["approach_s"], target(start, high, jaw, opened)),
        ("descend", TASK["descend_s"], target(start, low, jaw, opened)),
        ("close", TASK["close_s"], closed),
        ("hold", TASK["hold_s"], closed),
        ("lift", TASK["lift_s"], lifted),
    ]
    if angle:
        rotated = target(spot + TOP["turn_tangent_m"] * tangent, high, final)
        moves.extend(
            [("turn", TASK["turn_s"], rotated), ("dwell", TASK["hold_s"], rotated)]
        )
    move = "center" if destination == "home" else "carry"
    return [
        *moves,
        (move, TASK[move + "_s"], above),
        ("lower", TASK["lower_s"], target(goal, z, final)),
        ("release", TASK["release_s"], target(goal, z, final, opened)),
        ("retreat", TASK["retreat_s"], clear),
        ("settle", stack.STACK["stable_s"], clear),
    ]


def final_offset(model, data, destination, origin, angle):
    """Judge the known simulated result independently of the observed target."""
    if destination == "home":
        offset, _, _ = stack.check_stack(model, data, axis_angle=abs(angle))
        if (
            np.linalg.norm(data.geom("box").xpos[:2] - origin)
            > stack.STACK["center_max_m"]
        ):
            raise RuntimeError("Upper box missed its original position")
        return offset
    stack.check_rest(model, data, "support", "desk")
    if destination == "bin":
        return check_placement(model, data, "bin", origin)
    return check_placement(model, data, "home", data.geom("marker_6").xpos[:2])


def execute(model, data, destination, angle, moves, workspace, on_step):
    """Drive the actuators. Only these checks read box positions or contacts."""
    dt = model.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    box, lower = data.geom("box"), data.geom("support")
    origin, base = box.xpos[:2].copy(), lower.xpos.copy()
    wrist = data.joint("wrist_roll")
    last = np.arctan2(box.xmat[3], box.xmat[0])
    total = drift = 0.0
    upright = np.cos(np.deg2rad(LIMIT))
    stable = 0
    for stage, duration, target in moves:
        for _ in drive_stage(model, data, duration, target, steps):
            mj.mj_forward(model, data)
            if data.time > pick.CONFIG["episode_limit_s"] or not workspace.contains(
                data.site(TIP).xpos
            ):
                raise RuntimeError("Time or workspace limit exceeded")
            if min(box.xpos[2], lower.xpos[2]) < workspace.top:
                raise RuntimeError("Dropped box")
            drift = max(drift, np.linalg.norm(lower.xpos - base))
            if (
                drift > stack.STACK["support_shift_max_m"]
                or lower.xmat[8] < upright
                or touching(model, data, "support")[0] & JAWS
            ):
                raise RuntimeError("Disturbed the lower box")
            current = np.arctan2(box.xmat[3], box.xmat[0])
            delta = current - last
            total += np.rad2deg(np.arctan2(np.sin(delta), np.cos(delta)))
            last = current
            lateral = np.linalg.norm(box.xpos[:2] - origin)
            bottom = box.xpos[2] - abs(box.xmat[6:]) @ (stack.SIZE / 2)
            top = lower.xpos[2] + abs(lower.xmat[6:]) @ (stack.SIZE / 2)
            holding = stage in ("lift", "turn", "dwell", "center", "carry", "lower")
            if holding and not JAWS.issubset(touching(model, data, "box")[0]):
                raise RuntimeError(f"Lost grip during {stage}")
            picking = stage in ("close", "hold", "lift")
            if picking and abs(total) > LIMIT:
                raise RuntimeError("Box turned before the end of the lift")
            vertical = picking or (destination == "home" and stage == "lower")
            if vertical and lateral > stack.STACK["center_max_m"]:
                raise RuntimeError("Horizontal drift during vertical motion")
            if stage in ("turn", "dwell") and (
                lateral > TASK["turn_radius_max_m"]
                or bottom - top < pick.TASK["lift_min_m"]
                or box.xmat[8] < upright
            ):
                raise RuntimeError("Unsafe turn above the tower")
            if stage in ("carry", "center", "lower") and abs(total - angle) > LIMIT:
                raise RuntimeError("Box turned during transport")
            if stage in ("carry", "center") and bottom <= top:
                raise RuntimeError("No clearance over the lower box")
            if stage == "settle":
                offset = final_offset(model, data, destination, origin, angle)
                if abs(total - angle) > LIMIT or box.xmat[8] < upright:
                    raise RuntimeError("Incorrect final orientation")
                stable += 1
            if on_step:
                on_step(model, data, stage)
        if stage == "unfold":
            stack.check_stack(model, data)
        if stage == "lift":
            if bottom - top < pick.TASK["lift_min_m"]:
                raise RuntimeError("Incomplete vertical lift")
            joint_start, yaw_start = wrist.qpos[0], total
            print(f"Lift clearance {(bottom - top) * 1000:.2f} mm")
        if stage == "dwell":
            joint_turn = np.rad2deg(wrist.qpos[0] - joint_start)
            if (
                max(
                    abs(joint_turn - angle),
                    abs(total - angle),
                    abs(total - yaw_start - angle),
                )
                > LIMIT
            ):
                raise RuntimeError("Incomplete in-air rotation")
            print(f"Wrist {joint_turn:.2f} deg, box {total:.2f} deg")
    np.testing.assert_allclose(stable * dt, stack.STACK["stable_s"])
    print(
        f"Maximum support shift {drift * 1000:.2f} mm, centre error "
        f"{offset * 1000:.2f} mm, yaw change {total:.2f} deg, {stable} stable steps"
    )


def run(destination, angle=0, tag="apriltag", out=None, on_step=None):
    if destination not in DESTINATIONS or angle not in ANGLES:
        raise ValueError("Invalid destination or angle")
    model = make_model(destination, tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    workspace = check_workspace(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:

        def snapshot(name, view):
            renderer.update_scene(data, camera=view)
            image = renderer.render()
            if out:
                path = Path(out) / (name + ".png")
                path.parent.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR)):
                    raise OSError(f"Cannot write {path}")
            return image

        observation = locate(snapshot("top", "top"), destination, tag)
        moves = plan(destination, angle, observation, workspace)
        execute(model, data, destination, angle, moves, workspace, on_step)
        if out:
            snapshot("result", "overview")
    print(f"PASS top box {destination} ({angle} deg, {tag}, {data.time:.2f} s)")
    return model, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", choices=DESTINATIONS)
    parser.add_argument("--angle", type=int, choices=ANGLES, default=0)
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        run(args.destination, args.angle, args.tag, args.out)
    except (ValueError, OSError, RuntimeError, cv2.error) as error:
        parser.exit(1, f"STOP: {error}\n")


if __name__ == "__main__":
    main()
