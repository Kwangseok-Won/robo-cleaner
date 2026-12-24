"""Compare SO-101 final placements with a separate passive tower study."""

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
    JAWS,
    PERIOD,
    TIP,
    check_workspace,
    drive_stage,
    plan,
    touching,
    waypoint,
)

from robo_cleaner.io.sim import load_spec

TASK = pick.CONFIG["tower_height"]
CLOCK = pick.CONFIG["wrist_place"]
LIMITS = stack.STACK
HEIGHT = stack.HEIGHT
UP = np.cos(np.deg2rad(LIMITS["alignment_max_deg"]))
SCENE = pick.ROOT / "scenes" / "stack_boxes.xml"


def vertical_limit(tilt_deg=0):
    """Upper bound in metres, including an optional cone about vertical."""
    arm = pick.arm_model(READY)
    data = mj.MjData(arm)
    data.joint("wrist_flex").qpos[0] = np.pi / 2
    mj.mj_forward(arm, data)
    shoulder, elbow, wrist, roll = (
        data.joint(name).xanchor
        for name in ("shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
    )
    tip = data.site(TIP).xpos
    tilt = np.deg2rad(tilt_deg)
    if not 0 <= tilt_deg <= LIMITS["alignment_max_deg"]:
        raise ValueError("Only near-vertical poses are covered")
    # Pitch joints share a horizontal axis. The forearm's only stationary
    # point in this interval is its minimum, so either endpoint bounds it.
    x, _, z = wrist - elbow
    angles = arm.actuator("wrist_flex").ctrlrange - np.pi / 2 + np.array([-tilt, tilt])
    peak = np.arctan2(x, z)
    if not peak - 2 * np.pi < angles[0] < angles[1] < peak:
        raise ValueError("Check the forearm extrema for this robot")
    rise = max(x * np.sin(angles) + z * np.cos(angles))
    radius = np.linalg.norm((tip - roll)[:2]) + np.linalg.norm((roll - wrist)[:2])
    return (
        shoulder[2]
        - pick.DESK
        + np.linalg.norm(elbow - shoulder)
        + rise
        + (tip[2] - wrist[2]) * np.cos(tilt)
        + radius * np.sin(tilt)
    )


def release_height(levels):
    return (levels - 0.5) * HEIGHT + LIMITS["release_offset_m"]


def heading(along_y):
    return [1, 0, 0, 1] if along_y else [1, 0, 0, 0]


def add_level(spec, name, point, along_y):
    box = spec.geom("box")
    body = spec.worldbody.add_body(name=name, pos=point, quat=heading(along_y))
    body.add_freejoint(name=name + "_free")
    body.add_geom(
        name=name,
        type=mj.mjtGeom.mjGEOM_BOX,
        size=box.size,
        mass=box.mass,
        friction=box.friction,
        rgba=box.rgba,
    )


def make_model(crossed, levels, tag):
    spec = load_spec(SCENE)
    if levels == 2:
        for name in ("box", "support"):
            spec.body(name).quat = heading(True)
    else:
        spec.body("box").pos[:2] = TASK["source_m"]
        spec.body("box").quat = heading(False)
        for i in range(levels - 1):
            point = [*TASK["support_m"], pick.DESK + (i + 0.5) * HEIGHT]
            along_y = crossed and (levels - i) % 2 == 0
            if i == levels - 2:
                spec.body("support").pos = point
                spec.body("support").quat = heading(along_y)
            else:
                add_level(spec, f"level_{i}", point, along_y)
    return pick.make_model(tag, stack=True, spec=spec)


def targets(observation, levels, crossed, area):
    """Read the two centres and headings exclusively from the overhead frame."""
    source, yaw, goal, support = observation
    arm = pick.arm_model(READY)
    jaw = yaw - np.pi / 2
    final = support - np.pi / 2 - (np.pi / 2 if crossed else 0)
    grip = GRASPS["wider"]
    if levels == 2:
        goal = goal + TASK["crossed_offset_m" if crossed else "parallel_offset_m"]
        return [
            ("unfold", CLOCK["unfold_s"], READY),
            *plan(
                arm,
                source,
                jaw,
                goal,
                workspace=area,
                place_z=pick.DESK + release_height(2),
                place_yaw=final,
                **grip,
            ),
        ]
    k = levels - 3
    source = source - grip["shift"] * np.array([np.cos(jaw), np.sin(jaw)])
    low, high = CLOCK["grip_height_m"], TASK["carry_m"][k]
    release = (levels - 0.5) * HEIGHT + TASK["release_extra_m"][k]
    opened, closed = grip["opened"], grip["closed"]

    def target(point, angle, z, gap, pitch):
        return waypoint(
            arm,
            [*point, pick.DESK + z],
            angle,
            gap,
            workspace=area,
            pitch_offset=-np.deg2rad(TASK[pitch + "_deg"][k]),
        )

    closed_pick = target(source, jaw, low, closed, "grip")
    retreat = target(goal, final, high, opened, "transport")
    return [
        ("unfold", CLOCK["unfold_s"], READY),
        (
            "approach",
            CLOCK["approach_s"],
            target(source, jaw, high, opened, "transport"),
        ),
        ("descend", TASK["descend_s"], target(source, jaw, low, opened, "grip")),
        ("close", CLOCK["close_s"], closed_pick),
        ("hold", CLOCK["hold_s"], closed_pick),
        ("lift", TASK["lift_s"], target(source, jaw, high, closed, "transport")),
        ("carry", CLOCK["carry_s"], target(goal, final, high, closed, "transport")),
        ("lower", CLOCK["lower_s"], target(goal, final, release, closed, "release")),
        (
            "release",
            CLOCK["release_s"],
            target(goal, final, release, opened, "release"),
        ),
        ("retreat", CLOCK["retreat_s"], retreat),
        ("wait", TASK["wait_s"], retreat),
        ("settle", LIMITS["stable_s"], retreat),
    ]


def aligned(model, data, names, crossed):
    error = 0.0
    previous = "desk"
    for name in names:
        stack.check_rest(model, data, name, previous)
        obj = data.geom(name)
        if obj.xmat[8] < UP:
            raise RuntimeError("Tilted level")
        if previous != "desk":
            lower = data.geom(previous)
            delta = obj.xpos - lower.xpos
            error = max(error, np.linalg.norm(delta[:2]))
            dot = abs(obj.xmat[::3] @ lower.xmat[::3])
            angle = np.rad2deg(np.arccos(np.clip(dot, 0, 1)))
            if (
                error > LIMITS["center_max_m"]
                or abs(delta[2] - HEIGHT) > LIMITS["height_error_max_m"]
                or abs(angle - 90 * crossed) > LIMITS["alignment_max_deg"]
            ):
                raise RuntimeError(f"Misaligned level {name}")
        previous = name
    return error


class SupportShiftError(RuntimeError):
    """A pre-existing box exceeded the 3D drift allowance."""


def run(crossed, levels=2, tag="apriltag"):
    if levels not in (2, 3, 4, 5):
        raise ValueError("Tested last layers: 2, 3, 4, 5")
    model = make_model(crossed, levels, tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    area = check_workspace(model, data)
    with mj.Renderer(model, pick.HEIGHT, pick.WIDTH) as camera:
        camera.update_scene(data, camera="top")
        observation = pick.marker_poses(
            camera.render(), tag, stack=True, planes=(HEIGHT, (levels - 1) * HEIGHT)
        )
    moves = targets(observation, levels, crossed, area)
    names = [*(f"level_{i}" for i in range(levels - 2)), "support", "box"]
    box = data.geom("box")
    lower = data.geom("support")
    passive = {*names, "world"}
    starts = {name: data.geom(name).xpos.copy() for name in names[:-1]}
    drift = error = 0.0
    clearance = np.inf
    stable = 0
    dt = model.opt.timestep
    for stage, duration, target in moves:
        for _ in drive_stage(model, data, duration, target, round(PERIOD / dt)):
            mj.mj_forward(model, data)
            if data.time > pick.CONFIG["episode_limit_s"] or not area.contains(
                data.site(TIP).xpos
            ):
                raise RuntimeError("Time or workspace violation")
            if box.xpos[2] < area.top:
                raise RuntimeError("Dropped box")
            if touching(model, data, "desk")[0] - passive:
                raise RuntimeError(f"Arm touched tabletop during {stage}")
            for name, origin in starts.items():
                drift = max(drift, np.linalg.norm(data.geom(name).xpos - origin))
                if drift > LIMITS["support_shift_max_m"]:
                    raise SupportShiftError(
                        f"{name} moved {drift * 1000:.2f} mm during {stage}"
                    )
                if touching(model, data, name)[0] - passive:
                    raise RuntimeError(f"Arm touched {name} during {stage}")
            if (
                stage in ("lift", "carry", "lower")
                and not touching(model, data, "box")[0] >= JAWS
            ):
                raise RuntimeError(f"Lost grasp during {stage}")
            if stage == "carry":
                gap = (
                    box.xpos[2]
                    - lower.xpos[2]
                    - (abs(box.xmat[6:]) + abs(lower.xmat[6:])) @ (stack.SIZE / 2)
                )
                clearance = min(clearance, gap)
                if gap <= 0:
                    raise RuntimeError("Insufficient clearance")
            if stage == "settle":
                error = max(error, aligned(model, data, names, crossed))
                stable += 1
    np.testing.assert_allclose(stable * dt, LIMITS["stable_s"])
    return (
        model,
        data,
        {
            "stable_steps": stable,
            "height_mm": (box.xpos[2] - area.top + abs(box.xmat[6:]) @ (stack.SIZE / 2))
            * 1000,
            "drift_mm": drift * 1000,
            "error_mm": error * 1000,
            "clearance_mm": clearance * 1000,
            "next_vertical_blocked": release_height(levels + 1) > vertical_limit(),
        },
    )


def standing(levels, crossed, drift, seconds=TASK["static_s"]):
    """Test passive retention only. No robot, command or initial velocity."""
    spec = mj.MjSpec.from_file(str(SCENE))
    base = spec.body("support").pos.copy()
    names = [f"level_{i}" for i in range(levels)]
    for i, name in enumerate(names):
        point = base + i * np.r_[drift, HEIGHT]
        add_level(spec, name, point, not crossed or i % 2 == 0)
    for name in ("box", "support"):
        spec.delete(spec.body(name))
    model = spec.compile()
    data = mj.MjData(model)
    dt = model.opt.timestep
    stable = round(LIMITS["stable_s"] / dt)
    mj.mj_step(model, data, nstep=round(seconds / dt) - stable)
    for _ in range(stable):
        mj.mj_step(model, data)
        mj.mj_forward(model, data)
        previous = "desk"
        for name in names:
            if (
                data.geom(name).xmat[8] < UP
                or previous not in touching(model, data, name)[1]
            ):
                return False
            previous = name
    return True


def static_sweep(seconds):
    for crossed in (False, True):
        for drift in [
            [0, 0],
            *([v, 0] for v in TASK["static_offsets_m"]),
            *([0, v] for v in TASK["static_offsets_m"]),
        ]:
            for n in range(2, 13):
                yield (
                    "crossed" if crossed else "parallel",
                    n,
                    drift[0] * 1000,
                    drift[1] * 1000,
                    standing(n, crossed, drift, seconds),
                )


def snapshot(model, data, path):
    view = mj.MjvCamera()
    view.lookat[:] = data.geom("support").xpos
    view.azimuth = 148
    view.elevation = -19
    view.distance = 0.42
    with mj.Renderer(model, 540, 720) as camera:
        camera.update_scene(data, camera=view)
        if not cv2.imwrite(str(path), cv2.cvtColor(camera.render(), cv2.COLOR_RGB2BGR)):
            raise OSError(f"Cannot save {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Write placement snapshots and passive retention CSV"
    )
    parser.add_argument(
        "--static", action="store_true", help="Run only the passive retention study"
    )
    parser.add_argument("--seconds", type=int, help="Passive study duration in seconds")
    args = parser.parse_args()
    if args.seconds is not None and (
        not args.static or args.seconds < LIMITS["stable_s"]
    ):
        parser.error("Use --seconds with --static and at least one second")
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    print(f"Vertical limit {vertical_limit() * 1000:.2f} mm")
    print(f"Bound at up to 5 degrees {vertical_limit(5) * 1000:.2f} mm")
    if args.static:
        seconds = args.seconds or TASK["static_s"]
        print(f"Passive test at {seconds:g} seconds")
        rows = list(static_sweep(seconds))
        for i in range(0, len(rows), 11):
            print(
                *rows[i][:1],
                *rows[i][2:4],
                "mm, retained:",
                [r[1] for r in rows[i : i + 11] if r[-1]],
            )
        if args.out:
            name = f"height_{seconds:g}s.csv" if args.seconds else "height.csv"
            with (args.out / name).open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file, lineterminator="\n")
                writer.writerow(
                    ["orientation", "levels", "dx_mm", "dy_mm", "retained", "seconds"]
                )
                writer.writerows([*row, seconds] for row in rows)
        return
    for crossed in (False, True):
        mode = "crossed" if crossed else "parallel"
        for n in range(2, 6):
            try:
                model, data, r = run(crossed, n)
            except SupportShiftError as exc:
                print(f"STOP {mode} {n}: {exc}")
                if n < 5 or "during release" not in str(exc):
                    raise
                continue
            print(
                f"PASS {mode} {n} {data.time:.2f}s height {r['height_mm']:.2f} mm "
                f"error {r['error_mm']:.2f} mm "
                f"drift {r['drift_mm']:.2f} mm clearance {r['clearance_mm']:.2f} mm"
            )
            if args.out:
                snapshot(model, data, args.out / f"height_{mode}_{n}.png")


if __name__ == "__main__":
    main()
