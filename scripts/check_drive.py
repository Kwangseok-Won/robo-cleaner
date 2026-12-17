"""Check static SO-101 loads, without commanding the arm or stepping the scene."""

from pathlib import Path

import mujoco as mj
import numpy as np
from check_reach import DownwardArm, reach_targets
from check_scene import ARM_JOINTS
from numpy.typing import NDArray

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "desk_v0.xml"
FACTOR = 2.0  # Design assumption for comparison, not a measured safety factor.


def horizontal(model: mj.MjModel, data: mj.MjData) -> None:
    """Align the shoulder, elbow and wrist axes for an off-task load case."""
    mj.mj_resetData(model, data)
    mj.mj_forward(model, data)
    shoulder = data.joint("shoulder_lift").xanchor
    elbow = data.joint("elbow_flex").xanchor
    wrist = data.joint("wrist_flex").xanchor
    upper = elbow - shoulder
    lower = wrist - elbow
    a = np.arctan2(upper[2], upper[0])
    b = np.arctan2(lower[2], lower[0])
    data.joint("shoulder_lift").qpos[0] = a
    data.joint("elbow_flex").qpos[0] = b - a
    data.joint("wrist_flex").qpos[0] = -b
    mj.mj_forward(model, data)
    # The anchor views above now reflect the horizontal configuration.
    roll = data.joint("wrist_roll").xanchor
    np.testing.assert_allclose([elbow[2], wrist[2], roll[2]], shoulder[2], atol=1e-8)


def front_edge(model: mj.MjModel, data: mj.MjData) -> float:
    """Use the foremost point of the base mesh as an optimistic support edge."""
    mesh = model.mesh("base_so101_v2")
    (geom,) = np.flatnonzero(
        (model.geom_bodyid == model.body("base").id)
        & (model.geom_type == mj.mjtGeom.mjGEOM_MESH)
        & (model.geom_dataid == mesh.id)
    )
    start = mesh.vertadr[0]
    vertices = model.mesh_vert[start : start + mesh.vertnum[0]]
    x_axis = data.geom_xmat[geom].reshape(3, 3)[0]
    return float(data.geom_xpos[geom, 0] + (vertices @ x_axis).max())


def arm_load(model: mj.MjModel, data: mj.MjData, payload: float) -> NDArray[np.float64]:
    """Return joint torques compensating gravity for a tip point load."""
    jac = np.zeros((3, model.nv))
    mj.mj_jacSite(model, data, jac, None, model.site("gripperframe").id)
    return data.qfrc_bias + payload * -model.opt.gravity[2] * jac[2]


def check_targets(
    model: mj.MjModel, payload: float, horizontal_load: NDArray[np.float64]
) -> None:
    """Compare all day 6 target heights and the horizontal reference posture."""
    arm = DownwardArm(model)
    targets = reach_targets(arm)
    np.testing.assert_equal(len(targets), 21)
    loads = []
    for name, (xy, heights) in targets.items():
        for z in heights:
            if not arm.reaches(xy, z):
                raise ValueError(f"Unreachable target {name} at {z} m.")
            loads.append(np.abs(arm_load(model, arm.data, payload)[arm.dofs]))
    peak = np.max(loads, axis=0)
    print(f"Static comparison: {len(targets)} sites, {len(loads)} poses (N m)")
    for i, name in enumerate(ARM_JOINTS):
        actuator = model.actuator(name)
        np.testing.assert_equal(actuator.trnid[0], model.joint(name).id)
        np.testing.assert_allclose(actuator.gear[0], 1)
        low, high = actuator.forcerange
        flat = abs(horizontal_load[arm.dofs[i]])
        demand = FACTOR * max(peak[i], flat)
        print(f"  {name}: peak={peak[i]:.4f} flat={flat:.4f} x{FACTOR:g}={demand:.4f}")
        if not actuator.forcelimited[0] or not demand <= min(-low, high):
            raise ValueError(f"{name}: invalid or exceeded model torque limit.")


def main() -> None:
    model = mj.MjModel.from_xml_path(str(SCENE))
    data = mj.MjData(model)
    payload = model.body("block_red_0").mass[0]
    robot_mass = model.body("base").subtreemass[0]
    g = -model.opt.gravity[2]
    np.testing.assert_allclose(model.opt.gravity, [0, 0, -9.81])
    actuator = model.actuator("shoulder_lift")
    np.testing.assert_allclose(actuator.gear[0], 1)
    low, high = actuator.forcerange
    if not actuator.forcelimited[0] or not low < 0 < high:
        raise ValueError("Expected a torque-limited shoulder actuator.")
    limit = min(-low, high)
    dof = model.joint("shoulder_lift").dofadr[0]
    print(f"arm={robot_mass:.5f} kg payload={payload:.3f} kg limit={limit:.3f} N m")
    for name in ("standby", "ready", "horizontal"):
        if name == "horizontal":
            horizontal(model, data)
        else:
            mj.mj_resetDataKeyframe(model, data, model.key(name).id)
            mj.mj_forward(model, data)

        # Add a point load at the gripper site. The scene blocks stay on the desk.
        tip = data.site("gripperframe").xpos
        torques = arm_load(model, data, payload)
        unloaded = data.qfrc_bias[dof]
        loaded = torques[dof]
        if name == "horizontal":
            check_targets(model, payload, torques)
        # Independent check from the two gravity moments about the shoulder axis.
        shoulder = data.joint("shoulder_lift")
        distal_mass = model.body("upper_arm").subtreemass[0]
        offset = data.body("upper_arm").subtree_com - shoulder.xanchor
        moment = np.cross(
            distal_mass * offset + payload * (tip - shoulder.xanchor),
            -model.opt.gravity,
        )
        np.testing.assert_allclose(loaded, moment @ shoulder.xaxis, atol=1e-9)

        radius = np.linalg.norm(tip[:2] - data.joint("shoulder_pan").xanchor[:2])
        front = front_edge(model, data)
        overhang = data.body("base").subtree_com[0] - front
        tipping = g * (robot_mass * overhang + payload * (tip[0] - front))
        demand = FACTOR * abs(loaded)
        print(
            f"{name}: r={radius:.4f} m "
            f"shoulder={abs(unloaded):.4f} loaded={abs(loaded):.4f} "
            f"x{FACTOR:g}={demand:.4f} margin={limit - demand:.4f} N m"
        )
        print(
            f"  front_x={front:.6f} m unloaded_com_offset={1000 * overhang:+.2f} mm "
            f"loaded_tipping={tipping:+.4f} N m"
        )
        if not np.isfinite([demand, overhang, tipping]).all() or demand > limit:
            raise ValueError(f"{name}: invalid load or shoulder torque over limit.")
    print("PASS static shoulder comparison for three poses and arm target loads")


if __name__ == "__main__":
    main()
