"""평면 2R 팔에서 위치 서보, 모터 PD, 모터 PID의 손끝 오차를 비교합니다."""

import argparse
import json
import math
from pathlib import Path

import mujoco as mj
import numpy as np

HERE = Path(__file__).resolve().parent
L1, L2 = 0.24, 0.16  # m
KP, KD = 14.0, 0.85  # servo.xml과 같은 이득
DEFAULT_KI = 24.0
LOAD = np.array([0.18, -0.10])  # 두 관절에 계속 걸리는 외부 토크 (N·m)


def target(t: float) -> np.ndarray:
    """첫 1초에 직선을 따라 움직이고 이후에는 도착점을 유지합니다."""
    u = min(t, 1.0)
    s = u * u * (3 - 2 * u)
    return np.array([0.30 - 0.18 * s, 0.10 + 0.20 * s])


def inverse(x: float, y: float) -> tuple[float, float]:
    """팔꿈치 각도가 양수인 해를 선택합니다. 관절 한계는 별도로 검사합니다."""
    c = (x * x + y * y - L1 * L1 - L2 * L2) / (2 * L1 * L2)
    if abs(c) > 1 + 1e-12:
        raise ValueError("링크 길이로 닿지 않는 점입니다.")
    elbow = math.acos(max(-1, min(1, c)))
    shoulder = math.atan2(y, x) - math.atan2(
        L2 * math.sin(elbow), L1 + L2 * math.cos(elbow)
    )
    return shoulder, elbow


def simulate(model, goals, *, ki=None):
    """ki=None은 내장 서보, 0은 모터 PD, 양수는 모터 PID를 사용합니다."""
    data = mj.MjData(model)
    data.qpos[:] = goals[0]
    data.qfrc_applied[:] = LOAD
    integral = np.zeros(2)
    angles = np.empty_like(goals)
    tips = np.empty_like(goals)
    for i, goal in enumerate(goals):
        # 현재 시각의 목표와 실제 자세를 먼저 짝짓고 다음 스텝으로 갑니다.
        mj.mj_forward(model, data)
        angles[i] = data.qpos
        tips[i] = data.site("tip").xpos[:2]
        if i == len(goals) - 1:
            break
        if ki is None:
            data.ctrl[:] = goal
        else:
            error = goal - data.qpos
            torque = KP * error + ki * integral - KD * data.qvel
            low, high = model.actuator_ctrlrange.T
            data.ctrl[:] = np.clip(torque, low, high)
            # 토크가 한계에 걸렸을 때 그 방향으로 더 누적하지 않습니다.
            allow = (torque - data.ctrl) * error <= 0
            integral[allow] += error[allow] * model.opt.timestep
        mj.mj_step(model, data)
    np.testing.assert_allclose(data.time, (len(goals) - 1) * model.opt.timestep)
    return angles, tips


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ki", type=float, default=DEFAULT_KI, help="모터 적분 이득")
    parser.add_argument("--html", type=Path, help="인터넷 없이 재생할 새 HTML 경로")
    args = parser.parse_args()
    if not math.isfinite(args.ki) or args.ki < 0:
        parser.error("--ki에는 0 이상의 유한한 수를 입력하세요.")
    if args.html and args.html.exists():
        parser.error("재생 파일이 이미 있습니다. 새 경로를 지정하세요.")
    servo = mj.MjModel.from_xml_path(str(HERE / "servo.xml"))
    motor = mj.MjModel.from_xml_path(str(HERE / "motor.xml"))
    np.testing.assert_allclose([servo.opt.timestep, motor.opt.timestep], 0.002)
    times = np.arange(2001) * servo.opt.timestep
    targets = np.array([target(t) for t in times])
    goals = np.array([inverse(x, y) for x, y in targets])
    low, high = servo.jnt_range.T
    if np.any((goals < low) | (goals > high)):
        raise ValueError("목표 각도가 관절 범위를 벗어났습니다.")
    # 역기구학으로 구한 각도를 실제 MJCF에 넣어 목표 경로를 복원합니다.
    probe = mj.MjData(servo)
    for q, xy in zip(goals, targets, strict=True):
        probe.qpos[:] = q
        mj.mj_forward(servo, probe)
        if np.linalg.norm(probe.site("tip").xpos[:2] - xy) > 1e-9:
            raise ValueError(
                "목표점과 손끝이 다릅니다. 링크 길이와 회전축을 확인하세요."
            )

    servo_q, servo_xy = simulate(servo, goals)
    pd_q, pd_xy = simulate(motor, goals, ki=0.0)
    pid_q, pid_xy = simulate(motor, goals, ki=args.ki)
    np.testing.assert_allclose(servo_q, pd_q, rtol=0, atol=1e-10)
    np.testing.assert_allclose(servo_q[-1] - goals[-1], LOAD / KP, atol=1e-8)
    if args.ki == DEFAULT_KI:
        np.testing.assert_array_less(np.linalg.norm(pid_xy[-1] - targets[-1]), 0.0001)
    print(f"Ki={args.ki:g}")
    for name, xy in [("servo", servo_xy), ("motor PD", pd_xy), ("motor PID", pid_xy)]:
        mm = 1000 * np.linalg.norm(xy - targets, axis=1)
        if not np.isfinite(mm).all():
            raise ValueError(f"{name} 결과에 유효하지 않은 좌표가 있습니다.")
        print(
            f"{name:9}  peak={mm.max():.3f} mm  "
            f"t=1s {mm[500]:.3f} mm  final={mm[-1]:.3f} mm"
        )

    if args.html:
        # 5스텝(0.01초)마다 한 프레임을 내보냅니다.
        rows = np.column_stack([times, targets, servo_q, pid_q])[::5]
        trace = json.dumps(rows.round(10).tolist(), allow_nan=False)
        template = (HERE / "replay.html").read_text(encoding="utf-8")
        template = template.replace("__KI__", f"{args.ki:g}")
        with args.html.open("x", encoding="utf-8") as output:
            output.write(template.replace("__TRACE_JSON__", trace))
        print(args.html)


if __name__ == "__main__":
    main()
