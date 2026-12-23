"""Compare a world-space jaw yaw with a wrist joint angle on Scene v0.

These are static probes at z=465 mm along world +x. They neither validate
the path between poses nor measure any clearance on a real robot.
"""

import math

import mujoco as mj
import numpy as np
from check_reach import HOVER, DownwardArm
from check_scene import GRIPPER_JOINT, GRIPPER_SITE
from pick_poc import waypoint

from robo_cleaner.io.sim import load_model


def probe(arm, radius_mm, *, yaw_deg=None, roll_deg=None):
    """Solve one pose and return the signed camera-to-upper-arm distance."""
    if (yaw_deg is None) == (roll_deg is None):
        raise ValueError("Specify exactly one angle.")
    model, data = arm.model, arm.data
    xy = arm.axis + np.array([radius_mm / 1000, 0.0])
    xyz = np.array([*xy, HOVER])
    if yaw_deg is not None:
        mj.mj_resetDataKeyframe(model, data, arm.ready)
        joints = waypoint(model, xyz, math.radians(yaw_deg), 1.0)
        data.qpos[:6] = joints
    elif not arm.reaches(xy, HOVER, math.radians(roll_deg)):
        raise RuntimeError("Fixed-roll probe has no solution.")

    mj.mj_forward(model, data)
    tip = data.site(GRIPPER_SITE)
    rotation = tip.xmat.reshape(3, 3)
    np.testing.assert_allclose(tip.xpos, xyz, atol=1e-8, rtol=0)
    np.testing.assert_allclose(rotation[:, 0], [0, 0, -1], atol=1e-8)
    np.testing.assert_allclose(data.joint(GRIPPER_JOINT).qpos, 1.0)
    yaw = math.degrees(math.atan2(rotation[1, 2], rotation[0, 2]))
    roll = math.degrees(data.joint("wrist_roll").qpos[0])
    if yaw_deg is not None:
        np.testing.assert_allclose(yaw, yaw_deg, atol=1e-6)
    else:
        np.testing.assert_allclose(roll, roll_deg, atol=1e-6)

    camera = model.geom("camera_box2").id
    upper = np.flatnonzero(
        (model.geom_bodyid == model.body("upper_arm").id) & (model.geom_contype != 0)
    )
    gap = min(mj.mj_geomDistance(model, data, g, camera, 1.0, None) for g in upper)
    root = model.body("base").rootid[0]
    contact = False
    for c in data.contact:
        if c.dist >= 0 or root not in model.body_rootid[model.geom_bodyid[c.geom]]:
            continue
        if camera not in c.geom or not any(g in upper for g in c.geom):
            raise RuntimeError(f"Unexpected arm contact: {c.geom}")
        contact = True
    if contact != (gap < 0):
        raise RuntimeError("Signed distance and contact results disagree.")
    print(
        f"r={radius_mm} mm  yaw={yaw:+.3f} deg  roll={roll:+.3f} deg  "
        f"camera_box2 to upper_arm={gap * 1000:+.3f} mm"
    )
    return gap


def main():
    arm = DownwardArm(load_model())
    straight = probe(arm, 130, yaw_deg=0)
    rotated = probe(arm, 130, yaw_deg=60)
    farther = probe(arm, 131, yaw_deg=60)
    fixed_roll = probe(arm, 130, roll_deg=60)
    if not (rotated < 0 < min(straight, farther, fixed_roll)):
        raise RuntimeError("Expected interference only at r=130 mm, yaw=+60 deg.")
    print("PASS static jaw direction and camera mount clearance probes")


if __name__ == "__main__":
    main()
