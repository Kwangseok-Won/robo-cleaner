"""예제 진자를 MJCF → URDF → MJCF로 옮기고 운동학을 확인합니다."""

import argparse
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np
from mjcf_to_urdf import mjcf_file_to_urdf

SOURCE = Path(__file__).with_name("pendulum.xml")


def export_pendulum(target: Path) -> None:
    """MuJoCo 모터의 토크 한계는 유지하고 예제용 속도 한계를 추가합니다."""
    robot = ET.fromstring(mjcf_file_to_urdf(SOURCE))
    joint = robot.find("./joint[@name='pivot']")
    if joint is None or joint.get("type") != "revolute":
        raise ValueError("pivot 회전 관절을 찾을 수 없습니다.")
    limit = joint.find("limit")
    if limit is None or "effort" not in limit.attrib:
        raise ValueError("URDF에 토크 한계가 없습니다.")
    # 원본에는 속도 한계가 없습니다. 이 값은 예제에서 별도로 정했습니다.
    limit.set("velocity", "2.0")
    # 이 버전의 변환기는 관절 감쇠를 내보내지 않습니다.
    model = mujoco.MjModel.from_xml_path(str(SOURCE))
    damping = model.dof_damping[model.joint("pivot").dofadr[0]]
    ET.SubElement(joint, "dynamics", damping=str(damping))
    ET.indent(robot)
    with target.open("xb") as out:
        ET.ElementTree(robot).write(out, encoding="utf-8", xml_declaration=False)


def import_urdf(source: Path, target: Path) -> None:
    """URDF의 고정 링크를 보존하고 컴파일한 MJCF를 새 경로에 저장합니다."""
    spec = mujoco.MjSpec.from_file(str(source))
    spec.compiler.fusestatic = False
    spec.compile()
    with target.open("x", encoding="utf-8") as out:
        out.write(spec.to_xml())


def check_pendulum(target: Path) -> None:
    original = mujoco.MjModel.from_xml_path(str(SOURCE))
    restored = mujoco.MjModel.from_xml_path(str(target))
    if (restored.nq, restored.nv) != (1, 1):
        raise ValueError("예상한 자유도와 다릅니다.")
    for field in ("jnt_axis", "jnt_range", "dof_damping", "body_mass", "body_ipos"):
        np.testing.assert_allclose(getattr(restored, field), getattr(original, field))
    np.testing.assert_allclose(
        restored.jnt_actfrcrange[restored.joint("pivot").id], [-0.2, 0.2]
    )
    np.testing.assert_allclose(restored.geom("bar").size, original.geom("bar").size)

    before, after = mujoco.MjData(original), mujoco.MjData(restored)
    for angle in (-0.5, 0.0, 0.5):
        for model, data in ((original, before), (restored, after)):
            data.joint("pivot").qpos[0] = angle
            mujoco.mj_forward(model, data)
        for attr in ("xpos", "xmat"):
            np.testing.assert_allclose(
                getattr(after.geom("bar"), attr),
                getattr(before.geom("bar"), attr),
                atol=1e-8,
            )
        np.testing.assert_allclose(after.M, before.M, rtol=1e-5)

    counts = (restored.nu, restored.nsensor, restored.nsite, restored.nkey)
    if counts != (0, 0, 0, 0):
        raise ValueError(f"변환 결과를 다시 확인하세요. {counts=}")
    print("PASS pivot, mass, damping, inertia and bar pose at 3 angles")
    print("motor, sensor, site, keyframe: 1 each -> 0 each")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="결과를 보관할 새 디렉터리")
    out = parser.parse_args().out
    if out:
        out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        folder = out or Path(tmp)
        urdf = folder / "pendulum.urdf"
        mjcf = folder / "roundtrip.xml"
        export_pendulum(urdf)
        import_urdf(urdf, mjcf)
        check_pendulum(mjcf)
        if out:
            print(urdf, mjcf, sep="\n")


if __name__ == "__main__":
    main()
