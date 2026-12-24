"""Place one box across two free, two-storey towers using one RGB frame."""

import argparse
import csv
import itertools
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
from pick_by_camera import GRASPS, READY
from pick_poc import (
    JAWS,
    PAN,
    PERIOD,
    TIP,
    check_workspace,
    drive_stage,
    touching,
    waypoint,
)

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import load_spec

TASK = pick.CONFIG["tower_bridge"]
DURATIONS = pick.CONFIG["wrist_place"]
HEIGHT = stack.HEIGHT
CAPS = ("near", "far")
TOWER = (*CAPS, "near_base", "far_base")
ANGLES = (0, 90)
LIMIT = stack.STACK["alignment_max_deg"]


def overlaps(spacing, near, far, beam):
    """Ideal bearing length on each cap, with the beam centred over the gap."""
    if not np.isfinite(spacing) or any(a not in ANGLES for a in (near, far, beam)):
        raise ValueError("Expected finite spacing and orthogonal box axes")
    a, b, span = (stack.SIZE[ANGLES.index(yaw)] for yaw in (near, far, beam))
    lengths = (span + np.array([a, b]) - spacing) / 2
    if spacing <= (a + b) / 2 or min(lengths) <= 0:
        raise ValueError("Need a clear gap and positive overlap on both caps")
    return lengths


def make_model(near, far, beam):
    """Set up the simulation only. The planner receives no object positions."""
    spec = load_spec(ROOT / "scenes" / "stack_boxes.xml")
    spec.delete(spec.body("support"))
    centre = PAN + TASK["midpoints_m"][ANGLES.index(beam)]
    phi = TASK["source_yaw_rad"]
    source = spec.body("box")
    source.pos[:2] = PAN + TASK["source_radius_m"] * np.array(
        [np.cos(phi), np.sin(phi)]
    )
    source.quat = [np.cos(phi / 2), 0, 0, np.sin(phi / 2)]
    tag = "apriltag"
    for number, xy in zip(pick.DESK_TAGS, pick.TASK["desk_xy_m"], strict=True):
        pick.stick(
            spec,
            tag,
            spec.worldbody,
            number,
            [*xy, pick.DESK + pick.PAPER / 2],
            stack=True,
        )

    def mark(body, number):
        pick.stick(
            spec, tag, body, number, [0, 0, (HEIGHT + pick.PAPER) / 2], stack=True
        )

    mark(source, 5)
    template = spec.geom("box")
    for cap, sign, yaw, marker in (("near", -1, near, 6), ("far", 1, far, 7)):
        xy = centre + np.array([sign * TASK["spacing_m"] / 2, 0])
        for level, angle in enumerate((90, yaw)):
            name = cap if level else cap + "_base"
            half = np.deg2rad(angle / 2)
            body = spec.worldbody.add_body(
                name=name,
                pos=[*xy, pick.DESK + (level + 0.5) * HEIGHT],
                quat=[np.cos(half), 0, 0, np.sin(half)],
            )
            body.add_freejoint(name=name + "_free")
            body.add_geom(
                name=name,
                type=mj.mjtGeom.mjGEOM_BOX,
                size=stack.SIZE / 2,
                mass=pick.TASK["box_mass_kg"],
                friction=template.friction.copy(),
                rgba=template.rgba.copy(),
            )
        mark(body, marker)
    return spec.compile()


def locate(image, beam):
    """Check all three marker heights in the same frame, including cap 6."""

    def pose(number, height):
        return pick.marker_poses(
            image,
            "apriltag",
            stack=True,
            box_id=number,
            planes=(height, 2 * HEIGHT),
            verify_box_height=True,
        )[:2]

    spot, yaw = pose(5, HEIGHT)
    near, a = pose(6, 2 * HEIGHT)
    far, b = pose(7, 2 * HEIGHT)
    if abs(far[1] - near[1]) > stack.STACK["center_max_m"]:
        raise ValueError("Tower pair is not aligned along X")
    axes = []
    for angle in (a, b):
        axis = round(np.rad2deg(angle) / 90)
        if abs(np.rad2deg(angle) - axis * 90) > LIMIT:
            raise ValueError("Unexpected cap direction")
        axes.append((axis % 2) * 90)
    overlaps(far[0] - near[0], *axes, beam)
    return spot, yaw, (near + far) / 2


def plan(observation, beam, workspace):
    spot, yaw, centre = observation
    grip = GRASPS["wider"]
    arm = pick.arm_model(READY)
    jaw = yaw + np.pi / 2
    start = spot - grip["shift"] * np.array([np.cos(jaw), np.sin(jaw)])
    goal = centre + TASK["release_offsets_m"][ANGLES.index(beam)]
    high, low, release = (
        TASK[key + "_height_m"] for key in ("lift", "grip", "release")
    )

    def target(height, gap, place=False):
        xy, heading = (goal, np.deg2rad(90 - beam)) if place else (start, jaw)
        return waypoint(
            arm,
            [*xy, pick.DESK + height],
            heading,
            grip[gap],
            workspace=workspace,
            pitch_offset=TASK["pitch_offset_rad"],
        )

    clear = target(high, "opened", True)
    held = target(low, "closed")
    return [
        ("unfold", DURATIONS["unfold_s"], READY),
        ("approach", DURATIONS["approach_s"], target(high, "opened")),
        ("descend", DURATIONS["descend_s"], target(low, "opened")),
        ("close", DURATIONS["close_s"], held),
        ("hold", DURATIONS["hold_s"], held),
        ("lift", DURATIONS["lift_s"], target(high, "closed")),
        ("carry", DURATIONS["carry_s"], target(high, "closed", True)),
        ("lower", DURATIONS["lower_s"], target(release, "closed", True)),
        ("release", DURATIONS["release_s"], target(release, "opened", True)),
        ("retreat", DURATIONS["retreat_s"], clear),
        ("wait", TASK["wait_s"], clear),
        ("settle", stack.STACK["stable_s"], clear),
    ]


def check_support(model, data):
    """Require all six simultaneous load-bearing interfaces and stillness."""
    for cap in CAPS:
        stack.check_rest(model, data, "box", cap)
        stack.check_rest(model, data, cap, cap + "_base")
        stack.check_rest(model, data, cap + "_base", "desk")
        heights = [data.geom(n).xpos[2] for n in (cap + "_base", cap, "box")]
        if max(abs(np.diff(heights) - HEIGHT)) > stack.STACK["height_error_max_m"]:
            raise RuntimeError("Unexpected tier height")


def execute(model, data, steps, workspace, angles):
    tower = [data.geom(n) for n in TOWER]
    initial = np.array([g.xpos.copy() for g in tower])
    centre = initial[:2, :2].mean(axis=0)
    box = data.geom("box")
    geometries = {g.id for g in tower}
    allowed = geometries | {box.id, model.geom("desk").id}
    near_tower = {tower[0].id, tower[2].id}
    axes = np.array([[1, 0] if angle == 0 else [0, 1] for angle in (*angles, 90, 90)])
    drift = 0.0
    clearance = np.inf
    stable = 0
    dt = model.opt.timestep
    for stage, duration, command in steps:
        for _ in drive_stage(model, data, duration, command, round(PERIOD / dt)):
            mj.mj_forward(model, data)
            if data.time > pick.CONFIG["episode_limit_s"] or not workspace.contains(
                data.site(TIP).xpos
            ):
                raise RuntimeError("Time or workspace limit exceeded")
            shift = np.linalg.norm([g.xpos for g in tower] - initial, axis=1).max()
            drift = max(drift, shift)
            if (
                drift > stack.STACK["support_shift_max_m"]
                or box.xpos[2] < workspace.top
            ):
                raise RuntimeError("Tower moved or bridge dropped")
            for contact in data.contact:
                pair = set(contact.geom)
                if pair <= geometries and pair & near_tower and not pair <= near_tower:
                    raise RuntimeError("Towers touched each other")
                if pair & geometries and not pair <= allowed:
                    raise RuntimeError("Arm hit a tower")
            if stage in ("lift", "carry", "lower") and not JAWS.issubset(
                touching(model, data, "box")[0]
            ):
                raise RuntimeError("Lost grip during transport")
            if stage == "carry":
                bottom = box.xpos[2] - abs(box.xmat[6:]) @ (stack.SIZE / 2)
                top = max(
                    g.xpos[2] + abs(g.xmat[6:]) @ (stack.SIZE / 2) for g in tower[:2]
                )
                clearance = min(clearance, bottom - top)
                if clearance <= 0:
                    raise RuntimeError("Bridge too low")
            if stage == "settle":
                check_support(model, data)
                error = np.linalg.norm(box.xpos[:2] - centre)
                if error > stack.STACK["center_max_m"]:
                    raise RuntimeError("Bridge off centre")
                for g, axis in zip([*tower[:2], box, *tower[2:]], axes, strict=True):
                    if min(g.xmat[8], abs(axis @ g.xmat[:6:3])) < np.cos(
                        np.deg2rad(LIMIT)
                    ):
                        raise RuntimeError("Incorrect box orientation")
                stable += 1
    np.testing.assert_allclose(stable * dt, stack.STACK["stable_s"])
    return {
        "stable": stable,
        "drift_mm": 1000 * drift,
        "error_mm": 1000 * error,
        "clearance_mm": 1000 * clearance,
    }


def run(near, far, beam, out=None):
    lengths = overlaps(TASK["spacing_m"], near, far, beam)
    model = make_model(near, far, beam)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    workspace = check_workspace(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as renderer:
        renderer.update_scene(data, camera="top")
        steps = plan(locate(renderer.render(), beam), beam, workspace)
    result = execute(model, data, steps, workspace, (near, far, beam))
    if out:
        view = mj.MjvCamera()
        view.lookat[:] = data.geom("box").xpos - [0, 0, HEIGHT]
        view.distance = HEIGHT * 7
        view.azimuth = 76
        view.elevation = -8
        with mj.Renderer(model, 720, 960) as renderer:
            renderer.update_scene(data, camera=view)
            image = renderer.render()
        path = out / f"bridge_{near}_{far}_{beam}.png"
        if not cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR)):
            raise OSError(f"Cannot write {path}")
    return (
        model,
        data,
        dict(
            near=near,
            far=far,
            beam=beam,
            near_mm=1000 * lengths[0],
            far_mm=1000 * lengths[1],
            **result,
            time_s=data.time,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Write a CSV and one final frame per case"
    )
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for angles in itertools.product(ANGLES, repeat=3):
        _, _, row = run(*angles, out=args.out)
        print("PASS bridge", angles, f"error {row['error_mm']:.2f} mm")
        rows.append({k: round(v, 4) for k, v in row.items()})
    if args.out:
        with (args.out / "bridge.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
