"""Choose a visible empty bin, then verify the simulated motion independently."""

import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
import top_box
from pick_poc import (
    JAWS,
    PAN,
    PERIOD,
    TIP,
    Workspace,
    drive_stage,
    touching,
)


class MotionError(RuntimeError):
    """A physical criterion failed during the trial."""


def _rest(model, data, name, floor):
    try:
        stack.check_rest(model, data, name, floor)
    except RuntimeError as exc:
        raise MotionError(str(exc)) from exc


def body_name(i):
    return "bin" if i == pick.DESTINATION else f"bin{i}"


def _moves(spot, yaw, goal, tower, area):
    if not area.contains([*goal, area.top]):
        raise ValueError("Destination outside workspace")
    if tower:
        # top_box compensates for drift towards +y on the original -y route.
        # Keep the x correction only when carrying to the other side.
        adjusted = goal.copy()
        if goal[1] > PAN[1]:
            adjusted[1] -= top_box.TOP["straight_offset_m"][1]
        return top_box.plan("bin", 0, (spot, yaw, adjusted), area)
    heading = np.copysign(np.pi / 2, goal[1] - PAN[1])
    return pick.joint_targets(
        pick.arm_model(pick.READY),
        spot,
        yaw,
        goal,
        "wider",
        workspace=area,
        place_yaw=heading,
    )


def plan(observation, target, tower, area):
    """Use only the image and known workspace. An explicit ID never falls back."""
    centers, spot = observation.bins, observation.spot
    if target is not None:
        if target not in centers:
            raise ValueError("Unknown destination")
        if target not in observation.empty:
            raise ValueError("Selected bin is occupied or obscured")
        candidates = [target]
    else:
        if not observation.empty:
            raise ValueError("No empty bin")
        candidates = sorted(
            observation.empty, key=lambda i: (np.linalg.norm(centers[i] - spot), i)
        )
    for number in candidates:
        try:
            moves = _moves(spot, observation.yaw, centers[number], tower, area)
        except ValueError, np.linalg.LinAlgError:
            continue
        return number, moves
    raise ValueError("No reachable empty bin")


def _inside(model, data, name, floor):
    """Check the footprint against all four edges of an axis-aligned tray."""
    box = data.geom(name)
    delta = abs(box.xpos[:2] - data.geom(floor).xpos[:2])
    extent = abs(box.xmat.reshape(3, 3)) @ model.geom(name).size
    if not np.all(delta + extent[:2] <= model.geom(floor).size[:2]):
        raise MotionError(f"{name} overhangs {floor}")
    return np.linalg.norm(delta)


def check_result(model, data, target):
    floor = body_name(target) + "_floor"
    _rest(model, data, "box", floor)
    error = _inside(model, data, "box", floor)
    if error > stack.STACK["center_max_m"]:
        raise MotionError(f"Off centre {error * 1000:.2f} mm")
    return error


def _check_contacts(model, data, stage, floor, stored):
    """Only allow the expected support surfaces and the two gripper jaws."""
    for contact in data.contact:
        if contact.efc_address < 0:
            continue
        a, b = contact.geom
        first, second = model.geom(a).name, model.geom(b).name
        if stored.get(first) == second or stored.get(second) == first:
            continue
        if {first, second} == {"support", "desk"}:
            continue
        if "box" in (first, second):
            other = b if first == "box" else a
            surface = model.geom(other).name
            if model.body(model.geom_bodyid[other]).name in JAWS:
                continue
            if surface in ("desk", "support") and stage in (
                "unfold",
                "prepare",
                "approach",
                "descend",
                "close",
                "hold",
                "lift",
            ):
                continue
            if surface == floor and stage in ("lower", "release", "retreat", "settle"):
                continue
        # The trays' walls have no geom names. Include their parent bin and ID.
        first = first or f"{model.body(model.geom_bodyid[a]).name} geom {a}"
        second = second or f"{model.body(model.geom_bodyid[b]).name} geom {b}"
        raise MotionError(f"Unexpected contact during {stage}: {first}, {second}")


def trial(m, d, moves, ids, target, tower, *, observe=None):
    """Drive actuators and monitor all free boxes at each physics step."""
    area = Workspace.from_model(m)
    dt = m.opt.timestep
    steps = round(PERIOD / dt)
    np.testing.assert_allclose(steps * dt, PERIOD)
    floor = body_name(target) + "_floor"
    stored = {
        f"stored_{i}": body_name(i) + "_floor"
        for i in ids
        if mj.mj_name2id(m, mj.mjtObj.mjOBJ_GEOM, f"stored_{i}") >= 0
    }
    starts = {name: d.geom(name).xpos.copy() for name in stored}
    box = d.geom("box")
    home = box.xpos.copy()
    if tower:
        support = d.geom("support")
        base = support.xpos.copy()
    upright = np.cos(np.deg2rad(stack.STACK["alignment_max_deg"]))
    initial_yaw = np.arctan2(box.xmat[3], box.xmat[0])
    clearance = np.inf
    stable = carry = 0
    error = drift = stored_shift = 0.0
    lo, hi = m.actuator_ctrlrange.T
    for stage, duration, q in moves:
        if not np.all((lo <= q) & (q <= hi)):
            raise ValueError("Unsafe joint goal")
        for _ in drive_stage(m, d, duration, q, steps):
            mj.mj_forward(m, d)
            if observe is not None:
                observe(stage, m, d)
            if not area.contains(d.site(TIP).xpos):
                raise MotionError("Workspace violation")
            if d.time > pick.CONFIG["episode_limit_s"]:
                raise MotionError("Episode timeout")
            if box.xpos[2] < area.top:
                raise MotionError("Box fell off the desk")
            _check_contacts(m, d, stage, floor, stored)
            for name, surface in stored.items():
                other = d.geom(name)
                stored_shift = max(
                    stored_shift, np.linalg.norm(other.xpos - starts[name])
                )
                if (
                    stored_shift > stack.STACK["support_shift_max_m"]
                    or other.xmat[8] < upright
                ):
                    raise MotionError(f"Disturbed {name}")
                _inside(m, d, name, surface)
                if stage == "settle":
                    _rest(m, d, name, surface)
            if tower:
                drift = max(drift, np.linalg.norm(support.xpos - base))
                if (
                    drift > stack.STACK["support_shift_max_m"]
                    or support.xmat[8] < upright
                ):
                    raise MotionError("Disturbed lower box")
                if (
                    stage in ("close", "hold", "lift")
                    and np.linalg.norm(home[:2] - box.xpos[:2])
                    > stack.STACK["center_max_m"]
                ):
                    raise MotionError("Not a vertical lift")
                yaw = np.arctan2(box.xmat[3], box.xmat[0])
                if np.cos(yaw - initial_yaw) < upright or box.xmat[8] < upright:
                    raise MotionError("Upper box turned")
            if (
                stage in ("lift", "carry", "lower")
                and not touching(m, d, "box")[0] >= JAWS
            ):
                raise MotionError(f"Lost grip at {stage}")
            bottom = box.xpos[2] - abs(box.xmat[6:]) @ stack.SIZE / 2
            surface = area.top
            if tower:
                surface = support.xpos[2] + abs(support.xmat[6:]) @ stack.SIZE / 2
            if stage == "carry":
                clearance = min(
                    clearance, bottom - area.top - pick.CONFIG["bin_wall_height_m"]
                )
                if clearance <= 0 or bottom <= surface:
                    raise MotionError("Insufficient clearance")
                carry += 1
            if stage == "settle":
                error = max(error, check_result(m, d, target))
                if tower:
                    _rest(m, d, "support", "desk")
                stable += 1
        if stage == "lift" and bottom - surface < pick.TASK["lift_min_m"]:
            raise MotionError("Incomplete lift")
    if not carry or stable * dt < stack.STACK["stable_s"]:
        raise MotionError("Missing carry or hold")
    return {
        "target": target,
        "time_s": round(d.time, 2),
        "max_error_mm": round(error * 1000, 3),
        "min_gap_mm": round(clearance * 1000, 3),
        "support_shift_mm": round(drift * 1000, 3) if tower else "",
        "stored_shift_mm": round(stored_shift * 1000, 3),
        "settle_steps": stable,
    }
