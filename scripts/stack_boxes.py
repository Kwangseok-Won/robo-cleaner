"""Stack two identical boxes using only one overhead RGB frame for planning.

The lower box is free to move. Markers 5 and 6 have identical physical dimensions.
Run with --tag apriltag (default) or --tag 4x4. See docs/stack_boxes.md.
"""

import argparse
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
from pick_by_camera import READY, joint_targets
from pick_poc import (
    JAWS,
    PERIOD,
    TIP,
    check_workspace,
    drive_stage,
    touching,
)

STACK = pick.CONFIG["stack_boxes"]
SIZE = np.array(pick.TASK["box_size_m"])
HEIGHT = SIZE[2]


def make_model(tag):
    return pick.make_model(tag, stack=True)


def locate(image, tag, *, box_id=pick.BOX):
    """Only the fixed desk references and the known box dimensions are needed."""
    spot, yaw, goal, angle = pick.marker_poses(image, tag, stack=True, box_id=box_id)
    if np.linalg.norm(spot - goal) <= np.linalg.norm(SIZE[:2]):
        raise ValueError("Boxes too close for the initial grasp")
    return spot, yaw, goal, angle


def plan_stack(spot, yaw, goal, angle, *, workspace):
    """Align the short sides, then lower onto the support instead of the desk."""
    arm = pick.arm_model(READY)
    z = pick.DESK + 1.5 * HEIGHT + STACK["release_offset_m"]
    # The two short-axis headings are equivalent for rectangular footprints.
    for turn in (-np.pi / 2, np.pi / 2):
        target = (angle + turn + np.pi) % (2 * np.pi) - np.pi
        try:
            steps = joint_targets(
                arm,
                spot,
                yaw,
                goal,
                "wider",
                place_z=z,
                place_yaw=target,
                workspace=workspace,
            )
        except ValueError:
            continue
        steps[-1] = ("settle", STACK["stable_s"], steps[-1][2])
        if sum(t for _, t, _ in steps) > pick.CONFIG["episode_limit_s"]:
            raise ValueError("Planned episode too long")
        return steps
    raise ValueError("No reachable grasp and placement for these box poses")


def check_rest(model, data, name, required):
    """Require load-bearing contact, release and a bound on corner speed."""
    bodies, geoms = touching(model, data, name)
    if required not in geoms or bodies & JAWS:
        raise RuntimeError(f"Invalid support or gripper contact on {name}")
    velocity = data.joint(f"{name}_free").qvel
    speed = np.linalg.norm(velocity[:3]) + np.linalg.norm(
        velocity[3:]
    ) * np.linalg.norm(SIZE / 2)
    if not speed < pick.TASK["rest_speed_m_s"]:
        raise RuntimeError(f"{name} is still moving")


def check_stack(model, data, *, up=(0, 0, 1), axis_angle=0):
    """Check load-bearing contacts and alignment, not just final centre heights."""
    upper, lower = data.geom("box"), data.geom("support")
    check_rest(model, data, "box", "support")
    check_rest(model, data, "support", "desk")
    offset = np.linalg.norm(upper.xpos[:2] - lower.xpos[:2])
    rise = upper.xpos[2] - lower.xpos[2]
    a, b = (g.xmat.reshape(3, 3) for g in (upper, lower))
    axes = abs(a[:, 0] @ b[:, 0])
    angle = np.rad2deg(np.arccos(np.clip(axes, 0, 1)))
    upright = min(a[2] @ up, b[2, 2])
    if not (
        offset <= STACK["center_max_m"]
        and abs(rise - HEIGHT) <= STACK["height_error_max_m"]
        and abs(angle - axis_angle) <= STACK["alignment_max_deg"]
        and upright >= np.cos(np.deg2rad(STACK["alignment_max_deg"]))
    ):
        raise RuntimeError("Boxes are not upright and aligned")
    return offset, rise, angle


def move(model, data, observation, on_step=None, *, up=(0, 0, 1), unfold=True):
    """Plan on the isolated arm. Actual positions only enter the checks below."""
    workspace = check_workspace(model, data)
    targets = plan_stack(*observation, workspace=workspace)
    # After a roll the arm is already above the work surface.
    if not unfold and targets[0][0] == "unfold":
        targets = targets[1:]
    dt = model.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    upper, lower = data.geom("box"), data.geom("support")
    start = lower.xpos[:2].copy()
    drift = 0.0
    clearance = np.inf
    stable = 0
    for stage, duration, target in targets:
        for _ in drive_stage(model, data, duration, target, steps):
            mj.mj_forward(model, data)
            drift = max(drift, np.linalg.norm(lower.xpos[:2] - start))
            if not workspace.contains(data.site(TIP).xpos):
                raise RuntimeError("Workspace violation")
            if min(upper.xpos[2], lower.xpos[2]) < workspace.top:
                raise RuntimeError("Box fell off the desk")
            if drift > STACK["support_shift_max_m"]:
                raise RuntimeError("Support shifted too far")
            if stage in ("lift", "carry", "lower"):
                if not JAWS.issubset(touching(model, data, "box")[0]):
                    raise RuntimeError(f"Lost grip during {stage}")
                if stage == "carry":
                    bottom = upper.xpos[2] - abs(upper.xmat[6:]) @ (SIZE / 2)
                    top = lower.xpos[2] + abs(lower.xmat[6:]) @ (SIZE / 2)
                    clearance = min(clearance, bottom - top)
                    if clearance <= 0:
                        raise RuntimeError("Carried box too low")
            if stage == "settle":
                check_stack(model, data, up=up)
                stable += 1
            if on_step:
                on_step(stage)
        print(f"{stage:8}  t={data.time:.2f} s")

    np.testing.assert_allclose(stable * dt, STACK["stable_s"])
    offset, rise, angle = check_stack(model, data, up=up)
    print(f"Minimum clearance: {clearance * 1000:.2f} mm")
    print(f"Maximum support shift: {drift * 1000:.3f} mm")
    print(
        f"Centres: {offset * 1000:.2f} mm apart in xy, {rise * 1000:.2f} mm in z, "
        f"axis error: {angle:.2f} deg"
    )
    print(f"Stable for {stable} steps ({stable * dt:.2f} s)")


def run(tag, out=None):
    model = make_model(tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:

        def save(name, frame):
            path = out / f"{name}.png"
            if not cv2.imwrite(str(path), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)):
                raise OSError(f"Could not write {path}")

        renderer.update_scene(data, camera="top")
        image = renderer.render()
        observation = locate(image, tag)
        if out:
            out.mkdir(parents=True, exist_ok=True)
            save("top", image)
        previous = None

        def snapshot(stage):
            nonlocal previous
            if previous != stage and stage in ("carry", "lower", "settle"):
                renderer.update_scene(data, camera="overview")
                save(stage, renderer.render())
            previous = stage

        move(model, data, observation, snapshot if out else None)
    print(f"PASS two boxes stacked ({tag}, {data.time:.2f} s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="Save input and three snapshots")
    output.add_argument("--sheet", type=Path, help="Write A4 SVG instead of running")
    args = parser.parse_args()
    if args.sheet:
        pick.sheet(args.sheet, args.tag, stack=True)
        return
    try:
        run(args.tag, args.out)
    except (ValueError, RuntimeError, cv2.error) as error:
        parser.exit(1, f"STOP: {error}\n")


if __name__ == "__main__":
    main()
