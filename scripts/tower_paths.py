"""Circle a two-box tower or cross above it without touching either box."""

import argparse

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
import top_box
from pick_by_camera import READY
from pick_poc import PAN, PERIOD, TIP, check_workspace, drive_stage

TASK = pick.CONFIG["tower_paths"]
ROUTES = ("cw", "ccw", "lr", "rl")


def solve(arm, data, xyz, flex, roll, workspace):
    """Solve pan, shoulder lift and elbow only on an isolated arm."""
    if not workspace.contains(xyz):
        raise ValueError("Target outside workspace")
    q = data.qpos[:6]
    q[:] = READY
    q[0] = -np.arctan2(xyz[1] - PAN[1], xyz[0] - PAN[0])
    q[3:] = flex, roll, 0
    jac = np.empty((3, arm.nv))
    tip = data.site(TIP)
    for _ in range(15):
        mj.mj_forward(arm, data)
        delta = xyz - tip.xpos
        if np.linalg.norm(delta) < 1e-7:
            low, high = arm.actuator_ctrlrange.T
            if not np.all((low <= q) & (q <= high)):
                raise ValueError("Joint command out of range")
            return q.copy()
        mj.mj_jacSite(arm, data, jac, None, tip.id)
        q[:3] += np.linalg.solve(jac[:, :3], delta)
    raise ValueError("Unreachable path")


def plan(route, center, workspace):
    """Plan one joint target per control period from the marker observation."""
    arm = pick.arm_model(READY)
    data = mj.MjData(arm)
    arch = route in ("lr", "rl")
    cycles = round(TASK["arch_s" if arch else "orbit_s"] / PERIOD)
    goals = []
    for s in np.linspace(0, 1, cycles + 1):
        if arch:
            theta = np.pi * s
            r = TASK["arch_radius_m"]
            xy = center + np.array([0, r * np.cos(theta)])
            z = TASK["arch_start_m"] + r * np.sin(theta)
            flex, roll = TASK["arch_flex_rad"], TASK["arch_roll_rad"]
        else:
            theta = np.pi / 2 + 2 * np.pi * s
            xy = center + TASK["orbit_radius_m"] * np.array(
                [np.cos(theta), np.sin(theta)]
            )
            z = TASK["orbit_height_m"]
            flex = TASK["orbit_flex_rad"]
            # Keep the wrist camera mount clear on the inside of the turn.
            roll = TASK["roll_bias_rad"] - TASK["roll_amplitude_rad"] * np.cos(
                theta - TASK["roll_phase_rad"]
            )
        goals.append(solve(arm, data, [*xy, workspace.top + z], flex, roll, workspace))
    if route in ("cw", "rl"):
        goals.reverse()
    ready = READY.copy()
    ready[-1] = 0
    approach = [(top_box.TASK["unfold_s"], ready)]
    if route == "rl":
        # From ready, a direct diagonal approach would clip the tower.
        approach.extend(
            (top_box.TASK["approach_s"], goals[round(cycles * part)])
            for part in (0.75, 0.5, 0.25)
        )
    hold = stack.STACK["stable_s"]
    approach.extend([(top_box.TASK["carry_s"], goals[0]), (hold, goals[0])])
    traverse = [(PERIOD, q) for q in goals[1:]]
    return approach, traverse, [(hold, goals[-1])]


def check_path(route, points):
    """Score actual tip positions relative to the original tower axis and desk."""
    x, y, z = points.T
    tolerance = stack.STACK["center_max_m"]
    if route in ("cw", "ccw"):
        theta = np.unwrap(np.arctan2(y, x))
        angle = np.rad2deg(theta[-1] - theta[0])
        target = -360 if route == "cw" else 360
        if (
            abs(angle - target) > stack.STACK["alignment_max_deg"]
            or np.linalg.norm(points[-1] - points[0]) > tolerance
            or np.linalg.norm(points[0, :2] - [0, TASK["orbit_radius_m"]]) > tolerance
            or max(abs(np.hypot(x, y) - TASK["orbit_radius_m"])) > tolerance
            or max(abs(z - TASK["orbit_height_m"])) > tolerance
        ):
            raise RuntimeError("Incomplete or distorted orbit")
        return {"winding_deg": float(angle)}

    r, h = TASK["arch_radius_m"], TASK["arch_start_m"]
    start = r if route == "lr" else -r
    peak = z[np.argmin(abs(y))]
    if (
        abs(y[0] - start) > tolerance
        or abs(y[-1] + start) > tolerance
        or max(abs(z[[0, -1]] - h)) > tolerance
        or min(z) < h - tolerance
        or max(abs(x)) > tolerance
        or abs(peak - h - r) > tolerance
        or max(abs(np.hypot(y, z - h) - r)) > tolerance
    ):
        raise RuntimeError("Incomplete or distorted arch")
    return {"crossing_mm": float(peak * 1000)}


def run(route, tag="apriltag", on_step=None):
    if route not in ROUTES:
        raise ValueError("Unknown route")
    model = top_box.make_model("home", tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    area = check_workspace(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as camera:
        camera.update_scene(data, camera="top")
        center, _, _ = top_box.locate(camera.render(), "home", tag)
    stages = plan(route, center, area)

    # Only the independent checks below read the simulated bodies.
    boxes = [model.geom(name).id for name in ("box", "support")]
    initial = data.geom_xpos[boxes].copy()
    origin = np.array([*initial[0, :2], area.top])
    arm = {
        i
        for i in range(model.ngeom)
        if model.geom_contype[i] and model.geom_bodyid[i] != 0 and i not in boxes
    }
    steps = round(PERIOD / model.opt.timestep)
    np.testing.assert_allclose(steps * model.opt.timestep, PERIOD)
    gap, drift = np.inf, 0.0
    upright = np.cos(np.deg2rad(stack.STACK["alignment_max_deg"]))
    path = []
    for stage, commands in enumerate(stages):
        if stage == 1:
            # Include the settled approach endpoint before the first motion step.
            path.append(data.site(TIP).xpos - origin)
        for duration, q in commands:
            for _ in drive_stage(model, data, duration, q, steps):
                mj.mj_forward(model, data)
                tip = data.site(TIP).xpos
                if not area.contains(tip) or data.time > pick.CONFIG["episode_limit_s"]:
                    raise RuntimeError("Workspace or time limit exceeded")
                if any(i in arm or j in arm for i, j in data.contact.geom):
                    raise RuntimeError("Unexpected arm contact")
                for i in arm:
                    for j in boxes:
                        gap = min(gap, mj.mj_geomDistance(model, data, i, j, gap, None))
                if gap < TASK["clearance_min_m"]:
                    raise RuntimeError("Insufficient arm clearance")
                shift = np.linalg.norm(data.geom_xpos[boxes] - initial, axis=1)
                drift = max(drift, max(shift))
                if (
                    drift > stack.STACK["support_shift_max_m"]
                    or min(data.geom_xmat[boxes, 8]) < upright
                ):
                    raise RuntimeError("Tower moved")
                if stage == 2:
                    stack.check_stack(model, data)
                if stage > 0:
                    path.append(tip - origin)
                if on_step:
                    on_step(model, data, stage > 0)
    return {
        **check_path(route, np.array(path)),
        "clearance_mm": gap * 1000,
        "drift_mm": float(drift * 1000),
        "duration_s": data.time,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", choices=ROUTES)
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    args = parser.parse_args()
    try:
        result = run(args.route, args.tag)
    except (ValueError, RuntimeError, cv2.error, np.linalg.LinAlgError) as error:
        parser.exit(1, f"STOP: {error}\n")
    print(f"PASS tower path {args.route} ({args.tag})")
    for key, value in result.items():
        print(f"{key} {value:.3f}")


if __name__ == "__main__":
    main()
