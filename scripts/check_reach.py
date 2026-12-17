"""Check 21 independent SO-101 targets in desk_v0.xml, without moving the scene.

Run after scripts/fetch_model.py and scripts/check_scene.py. This checks a
downward gripper pose on the ready branch, not collisions, paths or grasps.
"""

import math
from itertools import combinations, product

import mujoco as mj
import numpy as np
from check_scene import (
    ARM_JOINTS,
    DEFAULT_SCENE,
    EXPECTED_BINS,
    EXPECTED_BLOCKS,
    GRIPPER_SITE,
)

HOVER = 0.465  # World z in m, 65 mm above the desk
MARGIN = 0.020  # Radial reserve on each side of a target at the hover height
WALL_GAP = 0.037  # From the block centre to the outside of the bin
INNER, OUTER = 0.130, 0.225


class DownwardArm:
    """Use the model's Jacobian for position while keeping local +x downward."""

    def __init__(self, model):
        self.model = model
        self.data = mj.MjData(model)
        self.ready = model.key("ready").id
        mj.mj_resetDataKeyframe(model, self.data, self.ready)
        mj.mj_forward(model, self.data)
        self.axis = self.data.joint("shoulder_pan").xanchor[:2].copy()
        joints = [model.joint(name) for name in ARM_JOINTS]
        self.qpos = [int(j.qposadr[0]) for j in joints]
        self.dofs = [int(j.dofadr[0]) for j in joints]
        self.limits = np.array([j.range for j in joints])

    def reaches(self, xy, z, roll=0.0):
        """Reset for each probe; require a forward-checked pose inside joint limits."""
        m, d = self.model, self.data
        mj.mj_resetDataKeyframe(m, d, self.ready)
        q = d.qpos[self.qpos]
        x, y = xy - self.axis
        q[0] = -math.atan2(y, x)  # shoulder_pan turns about world -z
        q[4] = roll
        target = np.array([*xy, z])
        tip = d.site(GRIPPER_SITE)
        jac = np.empty((3, m.nv))
        for _ in range(20):
            # The three pitch joints are parallel on the SO-101.
            q[3] = math.pi / 2 - q[1] - q[2]
            d.qpos[self.qpos] = q
            mj.mj_forward(m, d)
            error = target - tip.xpos
            if np.linalg.norm(error) < 1e-8:
                down = tip.xmat.reshape(3, 3)[:, 0]
                low, high = self.limits.T
                return bool(
                    np.linalg.norm(down - [0, 0, -1]) < 1e-8
                    and np.all((q >= low) & (q <= high))
                )

            mj.mj_jacSite(m, d, jac, None, tip.id)
            # A unit change in lift or elbow requires -1 in wrist_flex.
            reduced = jac[:, self.dofs[:3]]
            reduced[:, 1:] -= jac[:, [self.dofs[3]]]
            try:
                q[:3] += np.linalg.solve(reduced, error)
            except np.linalg.LinAlgError:
                break
        return False

    def span(self, z, roll=0.0):
        """Estimate both boundaries along +x, bracketing the ready branch."""

        def reachable(r):
            return self.reaches(self.axis + np.array([r, 0]), z, roll)

        def boundary(outside):
            inside = 0.175
            if not reachable(inside) or reachable(outside):
                raise ValueError("The radial search no longer brackets the workspace.")
            while abs(inside - outside) > 1e-6:
                mid = (inside + outside) / 2
                if reachable(mid):
                    inside = mid
                else:
                    outside = mid
            return inside

        return boundary(0.05), boundary(0.30)


def bin_bounds(model, data, name):
    """Get the footprint of this axis-aligned bin, including its walls."""
    ids = np.flatnonzero(model.geom_bodyid == model.body(name).id)
    if not np.allclose(data.geom_xmat[ids], np.eye(3).reshape(9)):
        raise ValueError("Expected axis-aligned bins in desk_v0.xml.")
    pos = data.geom_xpos[ids, :2]
    size = model.geom_size[ids, :2]
    return (pos - size).min(axis=0), (pos + size).max(axis=0)


def gap(xy, bins):
    """Shortest distance to the filled footprints; zero inside a bin."""
    return min(np.linalg.norm(xy - np.clip(xy, lo, hi)) for lo, hi in bins.values())


def ray(angle):
    return np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle))])


def reach_targets(arm):
    """Return the 21 independent sites and their heights from the initial pose."""
    data = arm.data
    blocks = {name: data.body(name).xpos.copy() for name in sorted(EXPECTED_BLOCKS)}
    targets = {b: (xyz[:2], (xyz[2], HOVER)) for b, xyz in blocks.items()}
    for name in EXPECTED_BINS:
        targets[name] = (data.body(name).xpos[:2].copy(), (HOVER,))
    # The inner arc omits +/-40 and +/-50 degrees due to bin clearance.
    for radius, angles in [
        (INNER, [-30, -20, -10, 0, 10, 20, 30]),
        (OUTER, [-50, -40, -20, 0, 20, 40, 50]),
    ]:
        for angle in angles:
            xy = arm.axis + radius * ray(angle)
            targets[f"r={radius:.3f} a={angle:+d}"] = (xy, (0.420, 0.425, HOVER))
    return targets


def check_layout_limits(arm, bins):
    """Distinguish reach-only landmarks from valid block placements."""
    for name in EXPECTED_BINS:
        floor = arm.model.geom(f"{name}_floor")
        center = arm.data.geom(floor.id).xpos[:2].copy()
        for signs in product((-1, 1), repeat=2):
            xy = center + floor.size[:2] * signs
            if not arm.reaches(xy, HOVER):
                raise RuntimeError(f"Unreachable floor corner at {xy} for {name}")
    print("Checked eight bin floor corners at hover height (no reserve required)")
    for angle in (-50, 50):
        xy = arm.axis + INNER * ray(angle)
        distance = gap(xy, bins)
        if not (arm.reaches(xy, HOVER) and distance < WALL_GAP):
            raise RuntimeError("Expected reachable but obstructed inner arc ends.")
        print(f"Excluded r=130 mm a={angle:+d}: bin gap={distance * 1000:.2f} mm")

    if arm.reaches(arm.axis + np.array([0.5, 0]), HOVER):
        raise RuntimeError("Unexpected solution at r=500 mm.")


def main() -> int:
    model = mj.MjModel.from_xml_path(str(DEFAULT_SCENE))
    arm = DownwardArm(model)
    data = arm.data
    blocks = {name: data.body(name).xpos.copy() for name in sorted(EXPECTED_BLOCKS)}
    bins = {name: bin_bounds(model, data, name) for name in EXPECTED_BINS}
    separation = min(
        np.linalg.norm(a[:2] - b[:2]) for a, b in combinations(blocks.values(), 2)
    )
    print(f"Minimum fixed block spacing: {1000 * separation:.1f} mm")
    if separation < 0.10:
        print("FAIL fixed block centres are less than 0.10 m apart")
        return 1
    half_diag = max(np.linalg.norm(model.geom(b).size[:2]) for b in blocks)
    print(f"Half diagonal: {half_diag * 1000:.3f} mm; wall gap: {WALL_GAP * 1000:g} mm")
    if half_diag >= WALL_GAP:
        print("FAIL wall clearance does not cover arbitrary block rotation")
        return 1

    # The projection of the near red-bin corner is a counterexample to using
    # only radius and azimuth as placement constraints.
    corner = bins["bin_red"][1]
    direction = ray(-50)
    r = np.clip((corner - arm.axis) @ direction, INNER, OUTER)
    distance = gap(arm.axis + r * direction, bins)
    print(f"Edge -50 deg at r={r:.6f} m: bin gap={1000 * distance:.3f} mm")

    targets = reach_targets(arm)
    check_layout_limits(arm, bins)

    for z, deg in [(0.425, 0), (HOVER, 0), (HOVER, 60), (0.48, 0), (0.48, 60)]:
        inner, outer = arm.span(z, math.radians(deg))
        print(f"z={z:.3f} m, roll={deg:+d} deg: {inner:.6f} to {outer:.6f} m")
        if z == HOVER:
            print(
                f"Outer reserve at {1000 * OUTER:g} / 230 mm: "
                f"{1000 * (outer - OUTER):.1f} / {1000 * outer - 230:.1f} mm"
            )

    passed = 0
    for name, (xy, heights) in targets.items():
        v = xy - arm.axis
        radius = np.linalg.norm(v)
        shift = MARGIN * v / radius
        room = name in EXPECTED_BINS or bool(gap(xy, bins) >= WALL_GAP)
        pose = all(arm.reaches(xy, z) for z in heights)
        reserve = arm.reaches(xy - shift, HOVER) and arm.reaches(xy + shift, HOVER)
        ok = room and pose and reserve
        passed += int(ok)
        print(
            "PASS" if ok else "FAIL",
            f"{name:15} r={radius:.4f} m {room=} {pose=} {reserve=}",
            f"xy=({xy[0]:.6f}, {xy[1]:.6f}) m",
        )

    print(f"Downward reach at roll=0: {passed}/{len(targets)}")
    return 0 if passed == len(targets) == 21 else 1


if __name__ == "__main__":
    raise SystemExit(main())
