"""Move block_long_1 into bin_right in the fixed Scene v0 using only actuator inputs.

This is a mechanism test with known poses. MuJoCo contacts are used only for
verification. For a marker-guided transfer, run scripts/pick_place.py.
"""

from dataclasses import dataclass
from functools import cache

import mujoco as mj
import numpy as np
from bin_guard import MotionError
from check_scene import ARM_JOINTS, GRIPPER_JOINT
from check_scene import GRIPPER_SITE as TIP

from robo_cleaner.config import load_config
from robo_cleaner.io.sim import SCENE, load_model

BLOCK = "block_long_1"
JAWS = {"gripper", "moving_jaw_so101_v1"}
CONFIG = load_config()
SAFETY = CONFIG["safety"]
PAN = np.array([SAFETY["axis_x_m"], SAFETY["axis_y_m"]])
RADIUS = SAFETY["radius_max_m"]
OPEN, CLOSED = 0.50, 0.34  # empirical commands for the 40 mm side, radians
PERIOD = 0.02  # D06 provisional control cycle, seconds


@dataclass(frozen=True, eq=False)
class Workspace:
    """R-05 limits measured once for one stationary, axis-aligned tabletop."""

    lower: np.ndarray
    upper: np.ndarray
    top: float

    @classmethod
    def from_model(cls, model):
        desk = model.geom("desk")
        if (
            desk.type[0] != mj.mjtGeom.mjGEOM_BOX
            or desk.bodyid[0] != 0
            or np.any(np.abs(desk.quat[1:]) > 1e-12)
            or not np.isfinite(np.r_[desk.pos, desk.size, desk.quat]).all()
            or not (desk.size > 0).all()
        ):
            raise ValueError("Expected a fixed, axis-aligned box named desk")
        # A world geom has world coordinates. Round only the measured edges
        # to suppress subtraction noise at closed limits (e.g. 0.2 - 0.3).
        low = np.round(desk.pos - desk.size, 12)
        high = np.round(desk.pos + desk.size, 12)
        return cls(low[:2], high[:2], float(high[2]))

    def contains(self, xyz):
        point = np.asarray(xyz)
        xy = point[:2]
        return bool(
            point.shape == (3,)
            and np.isfinite(point).all()
            and point[2] >= self.top
            and (xy >= self.lower).all()
            and (xy <= self.upper).all()
            and np.linalg.norm(xy - PAN) <= RADIUS
        )


@cache
def default_workspace():
    """For standalone probes without a live scene, use the shared Scene v0 table."""
    return Workspace.from_model(mj.MjModel.from_xml_path(str(SCENE)))


def in_workspace(xyz):
    """Check a point against the default table outside an active experiment."""
    return default_workspace().contains(xyz)


def check_workspace(model, data):
    """Check the mounted table and probe the active R-05 limits before motion."""
    area = Workspace.from_model(model)
    desk = data.geom("desk")
    np.testing.assert_allclose(desk.xpos, model.geom("desk").pos)
    np.testing.assert_allclose(desk.xmat.reshape(3, 3), np.eye(3))
    if not area.contains([*PAN, area.top]):
        raise ValueError("Shoulder axis outside the desk")
    if area.contains([*PAN, area.top - 0.001]):
        raise RuntimeError("R-05 accepted a point below the tabletop")
    for edge, step in (
        (np.maximum(area.lower, PAN - RADIUS), -0.001),
        (np.minimum(area.upper, PAN + RADIUS), 0.001),
    ):
        for i, value in enumerate(edge):
            point = np.array([*PAN, area.top])
            point[i] = value
            outside = point.copy()
            outside[i] += step
            if not area.contains(point) or area.contains(outside):
                raise RuntimeError(f"Unexpected R-05 result at {point}")
    print("PASS R-05 desk, radius and height probes")
    return area


def waypoint(model, xyz, yaw, gap, *, workspace=None, pitch_offset=0.0):
    """Solve the five arm angles, with pitch offset in radians from down.

    Yaw is the jaw axis heading in the downward pose. With a tilted tool it
    specifies the same nominal roll, not the projected world heading.
    """
    if workspace is None:
        workspace = Workspace.from_model(model)
    if not workspace.contains(xyz):
        raise ValueError(f"Target outside workspace: {xyz}")
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("ready").id)
    q = data.qpos[:6]
    site = data.site(TIP)
    # At pitch sum pi/2 the tip points down. Its local +z is the closing axis.
    q[3] = np.pi / 2 + pitch_offset - q[1] - q[2]
    q[0] = q[4] = 0
    mj.mj_forward(model, data)
    axis = site.xmat.reshape(3, 3)[:, 2]
    offset = np.arctan2(axis[1], axis[0])
    q[0] = -np.arctan2(xyz[1], xyz[0] - PAN[0])
    q[5] = gap
    jac = np.empty((3, model.nv))
    for _ in range(12):
        # Opposite pan and roll axes. Eliminate two unknowns before solving.
        q[3] = np.pi / 2 + pitch_offset - q[1] - q[2]
        q[4] = yaw + q[0] - offset
        mj.mj_forward(model, data)
        delta = xyz - site.xpos
        if np.linalg.norm(delta) < 1e-8:
            if not np.all(
                (model.actuator_ctrlrange[:, 0] <= q)
                & (q <= model.actuator_ctrlrange[:, 1])
            ):
                raise ValueError(f"Joint command out of range: {q}")
            return q.copy()
        mj.mj_jacSite(model, data, jac, None, site.id)
        jac[:, 0] += jac[:, 4]
        jac[:, 1:3] -= jac[:, 3:4]
        q[:3] += np.linalg.solve(jac[:, :3], delta)
    raise ValueError(f"IK did not converge: {xyz}")


def plan(
    model,
    block=(0.165, -0.055),
    yaw=-np.pi / 6,
    goal=(0.07, -0.17),
    *,
    workspace=None,
    opened=OPEN,
    closed=CLOSED,
    shift=0.005,
    lift=0.48,
    place_z=0.431,
    place_yaw=-np.pi / 2,
):
    """Joint targets that move a 40 mm high block. The jaws close along yaw.

    The defaults are the fixed layout of desk_v0.xml, where the short axis of the long
    block is at -30 degrees, and the jaw angles and heights of the day 6 experiment.
    """
    if workspace is None:
        workspace = Workspace.from_model(model)
    # Offset toward the fixed jaw to clear the block on descent.
    x, y = np.asarray(block) - shift * np.array([np.cos(yaw), np.sin(yaw)])

    def pick(z, gap):
        return waypoint(model, [x, y, z], yaw, gap, workspace=workspace)

    def place(z, gap):
        return waypoint(model, [*goal, z], place_yaw, gap, workspace=workspace)

    return [
        ("approach", 1.0, pick(lift, opened)),
        ("descend", 0.6, pick(0.42, opened)),
        ("close", 0.4, pick(0.42, closed)),
        ("hold", 0.1, pick(0.42, closed)),
        ("lift", 0.6, pick(lift, closed)),
        ("carry", 1.2, place(lift, closed)),
        ("lower", 0.6, place(place_z, closed)),
        ("release", 0.3, place(place_z, opened)),
        ("retreat", 0.5, place(lift, opened)),
        ("settle", 0.5, place(lift, opened)),
    ]


def touching(model, data, name=BLOCK):
    """Return the names of bodies and geoms touching the selected block."""
    block = model.geom(name).id
    bodies, geoms = set(), set()
    force = np.zeros(6)
    for i, contact in enumerate(data.contact):
        a, b = contact.geom
        if block in (a, b) and contact.efc_address >= 0:
            mj.mj_contactForce(model, data, i, force)
            if force[0] <= 0:
                continue
            other = b if a == block else a
            bodies.add(model.body(model.geom_bodyid[other]).name)
            geoms.add(model.geom(other).name)
    return bodies, geoms


def drive_stage(
    model, data, duration, goal, steps, *, before_step=None, start=None, correct=None
):
    """Interpolate joint commands. Yield after each physics step, before mj_forward.

    correct(command, speed, acceleration) gets the plan of one control cycle and returns
    what to add to the command of the five arm joints. The jaws always stay as planned,
    because an empty hand shows in how far they are from their command. As data.ctrl is
    not the plan any more, the next stage has to be told where the plan stands: start.
    Anything but five real numbers ends the motion before it reaches the arm. np.clip()
    would let NaN pass, and one number would count for all five joints.
    """
    if start is None:
        start = data.ctrl.copy()
    cycles = round(duration / PERIOD)
    for cycle in range(1, cycles + 1):
        u = cycle / cycles
        for step in range(steps):
            if before_step is not None:
                before_step()
            if step == 0:
                command = start + u * u * (3 - 2 * u) * (goal - start)
                if correct is not None:
                    speed = 6 * u * (1 - u) / duration * (goal - start)
                    acceleration = (6 - 12 * u) / duration**2 * (goal - start)
                    try:
                        # A copy: whatever is done to it, the plan stays as it is
                        extra = correct(command.copy(), speed, acceleration)
                        extra = np.asarray(extra)
                    except ValueError as fault:  # a matrix without an answer as well
                        raise MotionError("Unsafe correction") from fault
                    real = extra.shape == (5,) and extra.dtype.kind in "iuf"
                    if not (real and np.isfinite(extra).all()):
                        raise MotionError("Unsafe correction")
                    if before_step is not None:  # it may have taken too long
                        before_step()
                    low, high = model.actuator_ctrlrange[:5].T
                    command[:5] = np.clip(command[:5] + extra, low, high)
                data.ctrl[:] = command
            mj.mj_step(model, data)
            yield


def execute(model, data, targets, name=BLOCK, *, single=None, snapshot=None):
    """Drive the joint targets from the current state and check the selected block.

    The check reads the true state of the simulation. It raises RuntimeError when the
    tip leaves the workspace, a block falls, the grip is lost, another block moves by
    more than 5 mm or the block does not rest in the bin.
    Pass the pick_place settings for the single-box scene, otherwise check Scene v0.
    """
    # The commands below use the fixed order of the attached arm.
    np.testing.assert_equal(model.nu, 6)
    for i, joint_name in enumerate((*ARM_JOINTS, GRIPPER_JOINT)):
        joint = model.joint(joint_name)
        np.testing.assert_equal(joint.qposadr[0], i)
        np.testing.assert_equal(joint.dofadr[0], i)
        np.testing.assert_equal(model.actuator_trnid[i, 0], joint.id)
    steps = round(PERIOD / model.opt.timestep)
    np.testing.assert_allclose(steps * model.opt.timestep, PERIOD)
    begin = data.time
    tip = data.site(TIP).xpos
    block = data.geom(name)
    size = model.geom(name).size
    if single is None:
        blocks = [
            i for i in range(model.nbody) if model.body(i).name.startswith("block_")
        ]
        if len(blocks) != 5:
            raise ValueError("Expected five blocks of Scene v0")
        bin_name = "bin_right"
    else:
        blocks = [model.body(name).id]
        bin_name = "bin"
    workspace = Workspace.from_model(model)
    if not workspace.contains(tip):
        raise ValueError("Tip outside the workspace")
    others = [i for i in blocks if i != model.geom(name).bodyid[0]]
    others_start = data.xpos[others].copy()
    floor_name = bin_name + "_floor"
    bin_ids = np.flatnonzero(model.geom_bodyid == model.body(bin_name).id)
    bin_ids = bin_ids[model.geom_contype[bin_ids] != 0]
    np.testing.assert_allclose(
        data.geom_xmat[bin_ids], np.eye(3).reshape(1, 9).repeat(len(bin_ids), axis=0)
    )
    wall_top = np.max(data.geom_xpos[bin_ids, 2] + model.geom_size[bin_ids, 2])
    max_r = np.linalg.norm(tip[:2] - PAN)
    min_z = tip[2]
    clearance = np.inf
    held = 0
    # Count clamped torques for each integration step, including the gripper.
    limits = model.actuator_forcerange
    np.testing.assert_equal(model.actuator_forcelimited, 1)
    simultaneous = np.zeros(model.nu + 1, dtype=int)
    peak_speed = np.zeros(model.nu)
    peak_axes = []
    peak_stage = None
    for stage, duration, goal in targets:
        for _ in drive_stage(model, data, duration, goal, steps):
            # With implicitfast, read the applied torques before mj_forward
            # recomputes them for the next state.
            saturated = np.any(data.actuator_force[:, None] == limits, axis=1)
            count = int(saturated.sum())
            simultaneous[count] += 1
            if count > len(peak_axes):
                peak_stage = stage
                peak_axes = [model.actuator(i).name for i in np.flatnonzero(saturated)]
            peak_speed = np.maximum(peak_speed, np.abs(data.qvel[: model.nu]))
            mj.mj_forward(model, data)
            if (
                not workspace.contains(tip)
                or np.min(data.xpos[blocks, 2]) < workspace.top
            ):
                raise RuntimeError(f"Workspace violation or fall at {data.time:.3f} s")
            max_r = max(max_r, np.linalg.norm(tip[:2] - PAN))
            min_z = min(min_z, tip[2])
            if stage == "carry":
                bodies, _ = touching(model, data, name)
                if not JAWS.issubset(bodies):
                    raise RuntimeError(f"Lost jaw contact at {data.time:.3f} s")
                held += 1
                bottom = block.xpos[2] - abs(block.xmat.reshape(3, 3)[2]) @ size
                clearance = min(clearance, bottom - wall_top)
        if stage == "lift" and single is not None:
            bottom = block.xpos[2] - abs(block.xmat.reshape(3, 3)[2]) @ size
            if bottom - workspace.top < single["lift_min_m"]:
                raise RuntimeError("Box did not clear the desk")
            print(f"Lift: {(bottom - workspace.top) * 1000:.2f} mm above desk")
        if snapshot is not None:
            snapshot(stage)
        print(f"{stage:8}  t={data.time:.2f} s  {name}={block.xpos.round(5)} m")

    np.testing.assert_allclose(data.time - begin, sum(t for _, t, _ in targets))
    # Test the entire box footprint, floor support, release and final rest.
    floor = data.geom(floor_name)
    extent = abs(block.xmat.reshape(3, 3)) @ size
    bounds = abs(block.xpos[:2] - floor.xpos[:2]) + extent[:2]
    inside = np.all(bounds <= model.geom(floor_name).size[:2])
    bodies, geoms = touching(model, data, name)
    placed = inside and floor_name in geoms and not (bodies & JAWS)
    # Bound the speed of any corner by translation plus angular speed times radius.
    velocity = data.joint(model.body(name).jntadr[0]).qvel
    speed = np.linalg.norm(velocity[:3]) + np.linalg.norm(
        velocity[3:]
    ) * np.linalg.norm(size)
    print(f"Peak joint speeds (rad/s): {peak_speed.round(4)}")
    print(
        f"Peak simultaneous torque limits: {len(peak_axes)} axes, "
        f"{simultaneous[len(peak_axes)]}/{simultaneous.sum()} steps, "
        f"first in {peak_stage}: {', '.join(peak_axes)}"
    )
    print(f"carry: {held} steps with both jaws, above wall {clearance * 1000:.2f} mm")
    print(f"tip: min z={min_z:.5f} m, max r={max_r:.5f} m")
    if single is not None:
        print(f"Box speed bound={speed:.2e} m/s, placed={placed}")
        if not (held and clearance > 0 and placed and speed < single["rest_speed_m_s"]):
            raise RuntimeError("Pick or placement check failed")
        return
    drift = np.linalg.norm(data.xpos[others] - others_start, axis=1).max()
    print(f"Max other block drift={drift * 1000:.3f} mm, speed bound={speed:.2e} m/s")
    if drift > CONFIG["mechanism"]["other_shift_max_m"]:
        raise RuntimeError("Another block moved too far")
    if not (
        held
        and clearance > 0
        and placed
        and speed < CONFIG["pick_place"]["rest_speed_m_s"]
    ):
        raise RuntimeError("Pick or placement check failed")


def main():
    model = load_model()
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("ready").id)
    mj.mj_forward(model, data)
    check_workspace(model, data)
    execute(model, data, plan(model))
    print("PASS one-block mechanism check (known poses)")


if __name__ == "__main__":
    main()
