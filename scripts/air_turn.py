"""Lift a top box, hold its side up and optionally invert it without release."""

import argparse
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
import top_box
from pick_poc import JAWS, PAN, PERIOD, TIP, check_workspace, drive_stage, touching

TASK = pick.CONFIG["air_turn"]
LIMIT = stack.STACK["alignment_max_deg"]


def tilt(rotation):
    """Angle of the original top face normal from world up, irrespective of yaw."""
    return np.rad2deg(np.arccos(np.clip(rotation.reshape(3, 3)[2, 2], -1, 1)))


def check_face(rotation, target):
    """The long side (-y in box coordinates) or the original bottom must be up."""
    axis = {90: 1, 180: 2}[target]
    dot = -rotation.reshape(3, 3)[2, axis]
    if not dot >= np.cos(np.deg2rad(LIMIT)):
        raise RuntimeError(f"Incorrect face at {target} degrees")


def plan(angle, observation, workspace):
    """Use the marker-based pick up to and including the vertical lift."""
    moves = []
    for stage in top_box.plan("home", 0, observation, workspace):
        moves.append(stage)
        if stage[0] == "lift":
            break
    if moves[-1][0] != "lift":
        raise ValueError("Missing lift stage")
    # Keep the observed pan heading and the aperture command. The hand pitch
    # is the sum of three joint angles. Do not sweep the wrist alone.
    for i, target in enumerate(range(90, angle + 1, 90)):
        q = moves[-1][2].copy()
        q[1] = TASK["shoulder_rad"][i]
        q[2] = TASK["elbow_rad"][i]
        q[3] = np.deg2rad(TASK["pitch_deg"][i]) - q[1] - q[2]
        q[4] = TASK["roll_rad"]
        moves.append((f"turn_{target}", TASK["swing_s"], q))
        moves.append((f"hold_{target}", TASK["pause_s"], q))
    return moves


def check_contacts(model, data):
    """Allow only table support of the base box and a two-jaw grasp in air."""
    if touching(model, data, "box")[0] != JAWS:
        raise RuntimeError("Lost grasp or external support")
    if touching(model, data, "support")[1] != {"desk"}:
        raise RuntimeError("Unexpected lower-box contact")
    for contact in data.contact:
        if contact.efc_address < 0:
            continue
        if not any(model.geom(i).name in ("box", "support") for i in contact.geom):
            raise RuntimeError("Unexpected arm contact")


def run(angle, tag="apriltag", out=None, on_step=None):
    """Run a single continuous attempt and end while still gripping the box."""
    if angle not in (90, 180):
        raise ValueError("Expected 90 or 180 degrees")
    model = top_box.make_model("home", tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    area = check_workspace(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as camera:
        camera.update_scene(data, camera="top")
        observation = top_box.locate(camera.render(), "home", tag)
    moves = plan(angle, observation, area)
    box, base = data.geom("box"), data.geom("support")
    origin, lower = box.xpos.copy(), base.xpos.copy()
    dt = model.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    stable = round(stack.STACK["stable_s"] / dt)
    max_radius = drift = saturated = 0
    force_limits = model.actuator_forcerange
    min_space = float("inf")
    for stage, duration, q in moves:
        low, high = model.actuator_ctrlrange.T
        if not np.all((low <= q) & (q <= high)):
            raise ValueError("Joint command out of range")
        holding = stage.startswith("hold_")
        airborne = holding or stage.startswith("turn_")
        target = int(stage.split("_")[1]) if holding else None
        samples = []
        for _ in drive_stage(model, data, duration, q, steps):
            mj.mj_forward(model, data)
            tip = data.site(TIP).xpos
            max_radius = max(max_radius, np.linalg.norm(tip[:2] - PAN))
            if not area.contains(tip) or data.time > pick.CONFIG["episode_limit_s"]:
                raise RuntimeError("Workspace or time limit exceeded")
            drift = max(drift, np.linalg.norm(base.xpos - lower))
            if (
                drift > stack.STACK["support_shift_max_m"]
                or tilt(base.xmat) > LIMIT
                or JAWS & touching(model, data, "support")[0]
            ):
                raise RuntimeError("Disturbed the lower box")
            if stage == "lift" and not touching(model, data, "box")[0] >= JAWS:
                raise RuntimeError("Lost grip during lift")
            if stage in ("close", "hold", "lift") and (
                np.linalg.norm(box.xpos[:2] - origin[:2]) > stack.STACK["center_max_m"]
                or tilt(box.xmat) > LIMIT
            ):
                raise RuntimeError("Box moved before vertical lift completed")
            if airborne or stage == "lift":
                bottom = box.xpos[2] - abs(box.xmat[6:]) @ (stack.SIZE / 2)
                top = base.xpos[2] + abs(base.xmat[6:]) @ (stack.SIZE / 2)
                space = bottom - top
            if airborne:
                check_contacts(model, data)
                forces = data.actuator_force
                at_limit = (forces <= force_limits[:, 0]) | (
                    forces >= force_limits[:, 1]
                )
                saturated = max(saturated, np.count_nonzero(at_limit))
                min_space = min(min_space, space)
                if space < pick.TASK["lift_min_m"]:
                    raise RuntimeError("Insufficient clearance")
            if holding:
                samples.append(box.xmat.copy())
            if on_step:
                on_step(model, data, stage)
        if stage == "unfold":
            stack.check_stack(model, data)
        if stage == "lift" and space < pick.TASK["lift_min_m"]:
            raise RuntimeError("Incomplete lift")
        if holding:
            if len(samples) < stable or stable < 1:
                raise RuntimeError("Hold is too short")
            for rotation in samples[-stable:]:
                check_face(rotation, target)
            angles = [tilt(rotation) for rotation in samples[-stable:]]
            print(
                f"Hold {target}: top face {min(angles):.2f} to {max(angles):.2f} deg, "
                f"{stable} steps, end {angles[-1]:.2f} deg"
            )
            if out:
                snapshot(model, data, Path(out) / f"air_{target}.png")
    print(
        f"PASS in-air turn {angle} ({tag}, {data.time:.2f} s), "
        f"radius {max_radius * 1000:.2f} mm, gap {min_space * 1000:.2f} mm, "
        f"support shift {drift * 1000:.2f} mm, peak saturated axes {saturated}"
    )
    return model, data


def snapshot(model, data, path):
    """Observe the held box from the side without feeding the view to control."""
    camera = mj.MjvCamera()
    mj.mjv_defaultCamera(camera)
    camera.lookat[:] = data.geom("box").xpos
    camera.azimuth = 65
    camera.elevation = -8
    camera.distance = 0.45
    with mj.Renderer(model, 540, 720) as renderer:
        renderer.update_scene(data, camera=camera)
        image = renderer.render()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR)):
            raise OSError(f"Cannot write {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--angle", type=int, choices=[90, 180], default=180)
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    run(args.angle, args.tag, args.out)
