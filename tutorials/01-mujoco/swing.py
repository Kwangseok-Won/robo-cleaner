"""진자의 회전각과 끝점 좌표를 두 가지 입력으로 비교합니다."""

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
        # 회전축은 (0, 0, 0.35), 축에서 막대 끝까지의 거리는 0.2 m입니다.
        expected = [-0.2 * np.sin(angle), 0, 0.35 - 0.2 * np.cos(angle)]
        np.testing.assert_allclose(tip, expected, atol=1e-8)
        np.testing.assert_allclose(data.time, 0.2)
        print(f"torque={torque:.1f} t={data.time:.3f} angle={angle:.4f} z={tip[2]:.4f}")
        if (torque == 0 and angle >= start) or (torque > 0 and angle <= start):
            raise ValueError("각도 변화가 예상과 다릅니다. 축과 토크를 확인하세요.")


if __name__ == "__main__":
    main()
