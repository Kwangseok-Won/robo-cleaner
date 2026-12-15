"""Compare the pendulum angle and tip position for two inputs."""

from pathlib import Path

import mujoco as mj
import numpy as np


def main() -> None:
    path = Path(__file__).with_name("pendulum.xml")
    model = mj.MjModel.from_xml_path(str(path))
    data = mj.MjData(model)
    for torque in (0.0, 0.2):
        mj.mj_resetDataKeyframe(model, data, model.key("start").id)
        data.ctrl[model.actuator("drive").id] = torque
        mj.mj_forward(model, data)
        start = data.sensor("angle").data[0]
        np.testing.assert_allclose(start, 0.5)
        mj.mj_step(model, data, nstep=100)
        mj.mj_forward(model, data)
        angle = data.sensor("angle").data[0]
        tip = data.site("tip").xpos
        # The pivot is at (0, 0, 0.35) and the bar tip is 0.2 m from it.
        expected = [-0.2 * np.sin(angle), 0, 0.35 - 0.2 * np.cos(angle)]
        np.testing.assert_allclose(tip, expected, atol=1e-8)
        np.testing.assert_allclose(data.time, 0.2)
        print(f"torque={torque:.1f} t={data.time:.3f} angle={angle:.4f} z={tip[2]:.4f}")
        if (torque == 0 and angle >= start) or (torque > 0 and angle <= start):
            raise ValueError("Unexpected angle change. Check the axis and the torque.")


if __name__ == "__main__":
    main()
