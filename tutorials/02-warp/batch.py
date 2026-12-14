"""SO-101 책상 장면을 여러 월드에서 실행하고 기본 MuJoCo와 비교합니다."""

import argparse
import hashlib
import json
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

import mujoco
import mujoco_warp as mjw
import numpy as np
import warp as wp

SCENE = Path(__file__).resolve().parents[2] / "scenes" / "desk_v0.xml"


def check(model, reference, data, worlds, steps):
    """모든 월드의 시간, 유한성, 오버플로, 블록 중심의 최종 오차를 검사합니다."""
    mujoco.mj_step(model, reference, nstep=steps)
    overflow = data.overflow.numpy()
    if np.any(overflow):
        raise RuntimeError(f"MJWarp overflow bits: {np.unique(overflow)}")

    qpos = data.qpos.numpy()
    if qpos.shape != (worlds, model.nq):
        raise RuntimeError(f"Unexpected shape: {qpos.shape}")
    if not np.isfinite(qpos).all() or not np.isfinite(data.qvel.numpy()).all():
        raise RuntimeError("Non-finite position or velocity")
    # MJWarp 시계는 float32를 누적합니다. 긴 실행에서 생기는 반올림도 맞춥니다.
    clock = np.float32(0)
    dt = np.float32(model.opt.timestep)
    for _ in range(steps):
        clock += dt
    np.testing.assert_allclose(data.time.numpy(), clock, atol=1e-7)
    np.testing.assert_allclose(reference.time, steps * model.opt.timestep)

    # 이 장면에서 자유 관절은 블록 5개입니다. 각 qpos의 앞 세 값은 x,y,z입니다.
    joints = np.flatnonzero(model.jnt_type == int(mujoco.mjtJoint.mjJNT_FREE))
    if len(joints) != 5:
        raise RuntimeError("Expected five free blocks in desk_v0.xml")
    xyz = model.jnt_qposadr[joints, None] + np.arange(3)
    delta = qpos[:, xyz] - reference.qpos[xyz]
    error_mm = 1000 * np.linalg.norm(delta, axis=-1).max()
    if not error_mm <= 1.0:
        raise RuntimeError(f"Block position error: {error_mm:.4f} mm")
    print(f"t={reference.time:.3f} s  max_block_error={error_mm:.4f} mm  overflow=0")
    return float(error_mm)


def simulate(worlds, steps, use_graph):
    model = mujoco.MjModel.from_xml_path(str(SCENE))
    initial = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, initial, model.key("ready").id)
    mujoco.mj_forward(model, initial)
    device_model = mjw.put_model(model)

    data = mjw.put_data(model, initial, nworld=worlds, nconmax=64, njmax=256)
    print(f"Warmup on {data.qpos.device} ({worlds} worlds)", flush=True)
    mjw.step(device_model, data)
    wp.synchronize_device()
    graph = None
    if use_graph:
        with wp.ScopedCapture() as capture:
            mjw.step(device_model, data)
        graph = capture.graph
        wp.capture_launch(graph)
        wp.synchronize_device()

    # 그래프가 참조하는 배열을 유지한 채 예열 후 준비 자세로 되돌립니다.
    mjw.reset_data_keyframe(device_model, data, model.key("ready").id)
    wp.synchronize_device()
    start = perf_counter()
    for _ in range(steps):
        if graph is None:
            mjw.step(device_model, data)
        else:
            wp.capture_launch(graph)
    wp.synchronize_device()
    elapsed = perf_counter() - start

    error_mm = check(model, initial, data, worlds, steps)
    print(
        f"PASS device={data.qpos.device} graph={graph is not None} "
        f"qpos={data.qpos.shape} steps={steps} "
        f"world_steps/s={worlds * steps / elapsed:.1f}"
    )

    return {
        "device": str(data.qpos.device),
        "device_name": data.qpos.device.name,
        "cuda_driver_api": wp.get_cuda_driver_version()
        if data.qpos.device.is_cuda
        else None,
        "graph": graph is not None,
        "worlds": worlds,
        "steps": steps,
        "world_steps_per_second": worlds * steps / elapsed,
        "max_block_error_mm": error_mm,
        "overflow": 0,
        "scene_sha256": hashlib.sha256(SCENE.read_bytes()).hexdigest(),
        "versions": {
            name: version(name) for name in ("mujoco", "mujoco-warp", "warp-lang")
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cuda:0", "cpu"), default="cuda:0")
    parser.add_argument("--worlds", type=int, default=2)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--no-graph", action="store_true")
    parser.add_argument(
        "--report", type=Path, help="검사에 성공하면 새 JSON 파일에 저장"
    )
    args = parser.parse_args()
    if args.report and args.report.exists():
        parser.error("결과 파일이 이미 있습니다. 새 경로를 지정하세요.")
    if args.worlds < 1 or args.steps < 1:
        parser.error("--worlds와 --steps는 양의 정수여야 합니다.")

    wp.config.log_level = wp.LOG_WARNING
    wp.init()
    if args.device == "cuda:0" and not wp.get_cuda_devices():
        parser.error("CUDA 장치가 없습니다. CPU 실습은 --device cpu로 실행하세요.")
    with wp.ScopedDevice(args.device):
        use_graph = wp.get_device().is_cuda and not args.no_graph
        if use_graph and not wp.is_conditional_graph_supported():
            parser.error("조건부 그래프 미지원. --no-graph를 써 보세요.")
        report = simulate(args.worlds, args.steps, use_graph)
    if args.report:
        with args.report.open("x", encoding="utf-8") as out:
            json.dump(report, out, indent=2, allow_nan=False)
            out.write("\n")


if __name__ == "__main__":
    main()
