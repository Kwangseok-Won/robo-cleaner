"""Project a point on a block and recover its XY coordinates at two heights."""

import argparse
from pathlib import Path

import mujoco as mj
import numpy as np

SCENE = Path(__file__).resolve().parents[2] / "scenes" / "desk_v0.xml"


def top_center(model, data, name):
    """These boxes only rotate about the vertical axis."""
    geom = data.geom(name)
    np.testing.assert_allclose(geom.xmat.reshape(3, 3)[:, 2], [0, 0, 1])
    point = geom.xpos.copy()
    point[2] += model.geom(name).size[2]
    return point


def project(point, eye, center, focal):
    depth = eye[2] - point[2]
    if depth <= 0:
        raise ValueError("Point must be in front of the top camera.")
    return center + (point[:2] - eye[:2]) * [1, -1] * focal / depth


def on_plane(uv, z, eye, center, focal):
    return eye[:2] + (uv - center) * [1, -1] * (eye[2] - z) / focal


def first_hit(model, data, eye, point):
    ray = point - eye
    hit = np.empty(1, dtype=np.int32)
    groups = mj.MjvOption().geomgroup
    distance = mj.mj_ray(
        model, data, eye, ray / np.linalg.norm(ray), groups, True, -1, hit
    )
    if distance < 0:
        raise RuntimeError("The ray missed the scene.")
    body = model.geom_bodyid[hit[0]]
    return model.body(body).name, distance


def compare_planes(uv, point, desk_z, eye, center, focal):
    """Separate height error from pixel rounding."""
    xy = on_plane(uv, point[2], eye, center, focal)
    wrong = on_plane(uv, desk_z, eye, center, focal)
    rounded = on_plane(np.rint(uv), point[2], eye, center, focal)
    pitch = (eye[2] - point[2]) / focal
    print(f"  z={point[2]:.3f} m  xy={xy} m  pitch={pitch * 1000:.3f} mm/px")
    error = np.linalg.norm(wrong - xy) * 1000
    print(f"  desk plane: xy={wrong} m  error={error:.3f} mm")
    print(f"  rounded pixel: error={np.linalg.norm(rounded - xy) * 1000:.3f} mm")
    np.testing.assert_allclose(xy, point[:2], rtol=0, atol=1e-12)
    radius = np.linalg.norm(point[:2] - eye[:2])
    expected = radius * (point[2] - desk_z) / (eye[2] - point[2])
    np.testing.assert_allclose(error, expected * 1000)
    if np.max(np.abs(rounded - xy)) > pitch / 2 + 1e-12:
        raise RuntimeError("Rounding moved a coordinate by over half a pixel.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    blocks = ("blue_0", "red_0", "red_1", "green_0", "green_1")
    parser.add_argument("--block", choices=blocks, default="blue_0")
    parser.add_argument("--width", type=int, choices=(320, 640, 960), default=640)
    args = parser.parse_args()
    name = f"block_{args.block}"
    width, height = args.width, args.width * 3 // 4
    center = np.array([(width - 1) / 2, (height - 1) / 2])

    model = mj.MjModel.from_xml_path(str(SCENE))
    data = mj.MjData(model)
    fovy = model.cam_fovy[model.camera("top").id]
    focal = height / (2 * np.tan(np.deg2rad(fovy) / 2))
    print(f"top {width}x{height}  focal={focal:.3f} px")

    for pose in ("standby", "ready"):
        mj.mj_resetDataKeyframe(model, data, model.key(pose).id)
        mj.mj_forward(model, data)
        camera = data.camera("top")
        np.testing.assert_allclose(camera.xmat.reshape(3, 3), np.eye(3), atol=1e-9)
        eye = camera.xpos
        point = top_center(model, data, name)
        uv = project(point, eye, center, focal)
        if not (0 <= uv[0] < width and 0 <= uv[1] < height):
            raise RuntimeError("The block center is outside the top view.")
        # The 640 x 480 baseline in docs/sensors.md checks the image axis signs.
        if width == 640 and args.block == "green_1":
            np.testing.assert_allclose(uv, [375.26, 381.04], rtol=0, atol=0.005)
        body, distance = first_hit(model, data, eye, point)
        print(
            f"{pose:7}  uv=({uv[0]:.2f}, {uv[1]:.2f})  "
            f"first={body}  range={distance:.4f} m"
        )
        if pose == "ready" and args.block == "blue_0":
            np.testing.assert_equal(body, "lower_arm")
            continue
        np.testing.assert_equal(body, name)
        np.testing.assert_allclose(distance, np.linalg.norm(point - eye))

        if pose == "standby":
            desk_z = top_center(model, data, "desk")[2]
            compare_planes(uv, point, desk_z, eye, center, focal)
    print("PASS projection, recovery and first hits")


if __name__ == "__main__":
    main()
