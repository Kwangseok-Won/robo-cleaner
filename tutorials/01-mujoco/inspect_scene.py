"""Inspect state arrays, tip Jacobian and the blue block's contact force in desk_v0."""

from pathlib import Path

import mujoco as mj
import numpy as np

SCENE = Path(__file__).resolve().parents[2] / "scenes" / "desk_v0.xml"
BLOCK = "block_blue_0"
TIP = "gripperframe"


def inspect_state(m: mj.MjModel, d: mj.MjData) -> None:
    print(f"nq={m.nq} nv={m.nv} nu={m.nu} nsensor={m.nsensor}")
    np.testing.assert_equal((m.nq, m.nv, m.nu, m.nsensor), (41, 36, 6, 0))

    # An unnamed free joint is found through the first joint index of its body.
    joint_id = int(m.body(BLOCK).jntadr[0])
    q = int(m.jnt_qposadr[joint_id])
    v = int(m.jnt_dofadr[joint_id])
    print(f"{BLOCK}: qpos[{q}:{q + 7}] qvel[{v}:{v + 6}]")
    np.testing.assert_equal((q, v), (34, 30))
    np.testing.assert_allclose(d.qpos[q : q + 3], d.body(BLOCK).xpos)

    actuator_id = m.actuator("shoulder_lift").id
    target = float(d.ctrl[actuator_id])
    print(f"shoulder_lift: ctrl[{actuator_id}]={target:.2f} rad")
    np.testing.assert_allclose(d.joint("shoulder_lift").qpos[0], target)


def check_jacobian(m: mj.MjModel, d: mj.MjData) -> None:
    jac = np.zeros((3, m.nv))
    mj.mj_jacSite(m, d, jac, None, m.site(TIP).id)
    column = int(m.joint("shoulder_pan").dofadr[0])

    # Rotate only the shoulder slightly in separate data and check the tip displacement.
    trial = mj.MjData(m)
    trial.qpos[:] = d.qpos
    delta = 1e-6
    trial.joint("shoulder_pan").qpos[0] += delta
    mj.mj_forward(m, trial)
    slope = (trial.site(TIP).xpos - d.site(TIP).xpos) / delta
    np.testing.assert_allclose(jac[:, column], slope, atol=1e-6)
    print(f"J={jac.shape} dy/dpan={jac[1, column]:.4f} m/rad")


def check_support(m: mj.MjModel, d: mj.MjData) -> None:
    initial = d.body(BLOCK).xpos.copy()
    mj.mj_step(m, d, nstep=100)
    mj.mj_forward(m, d)

    pair = {m.geom("desk").id, m.geom(BLOCK).id}
    force = np.zeros(6)
    normal = 0.0
    for i, contact in enumerate(d.contact):
        if set(contact.geom) == pair:
            mj.mj_contactForce(m, d, i, force)
            normal += float(force[0])

    drift = np.linalg.norm(d.body(BLOCK).xpos - initial)
    print(f"t={d.time:.3f} s drift={drift * 1000:.3f} mm normal={normal:.3f} N")
    weight = float(m.body(BLOCK).mass[0]) * abs(m.opt.gravity[2])
    np.testing.assert_allclose(normal, weight, rtol=0.01)
    np.testing.assert_allclose(d.time, 0.5)
    np.testing.assert_allclose(drift, 0.0, atol=0.001)


def main() -> None:
    m = mj.MjModel.from_xml_path(str(SCENE))
    d = mj.MjData(m)
    mj.mj_resetDataKeyframe(m, d, m.key("ready").id)
    mj.mj_forward(m, d)
    inspect_state(m, d)
    check_jacobian(m, d)
    check_support(m, d)


if __name__ == "__main__":
    main()
