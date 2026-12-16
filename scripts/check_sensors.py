"""Check scene v0 camera geometry and joint feedback without a graphics context.

Run after scripts/fetch_model.py. Ray tests use the known scene to assess the
sensor layout. They do not detect objects in an image or run a task episode.
"""

from pathlib import Path

import mujoco as mj
import numpy as np

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "desk_v0.xml"
WIDTH, HEIGHT = 640, 480
PRINCIPAL = np.array([(WIDTH - 1) / 2, (HEIGHT - 1) / 2])
BLOCKS = (
    "block_red_0",
    "block_green_0",
    "block_red_1",
    "block_green_1",
    "block_blue_0",
)
FLOORS = ("bin_red_floor", "bin_green_floor")


def focal_length(model: mj.MjModel) -> float:
    """Focal length in pixels for the centered, square-pixel top view."""
    cam = model.camera("top").id
    if (
        model.cam_projection[cam] != mj.mjtProjection.mjPROJ_PERSPECTIVE
        or model.cam_sensorsize[cam].any()
        or model.cam_distortion[cam].any()
    ):
        raise ValueError("Expected the top camera to use an undistorted fovy lens.")
    return HEIGHT / (2 * np.tan(np.deg2rad(model.cam_fovy[cam]) / 2))


def check_face(model: mj.MjModel, data: mj.MjData, name: str, focal: float) -> int:
    """Project a horizontal box top. Count pixels hidden by the first ray hit."""
    eye = data.camera("top").xpos
    geom = model.geom(name).id
    if model.geom_type[geom] != mj.mjtGeom.mjGEOM_BOX:
        raise ValueError(f"{name} must be a box.")
    rotation = data.geom_xmat[geom].reshape(3, 3)
    np.testing.assert_allclose(rotation[:, 2], [0, 0, 1], atol=1e-9)
    axes = rotation[:2, :2]
    half = model.geom_size[geom]
    pos = data.geom_xpos[geom]
    depth = eye[2] - (pos[2] + half[2])
    if depth <= 0:
        raise ValueError(f"{name} is behind the camera.")
    pitch = depth / focal
    center = PRINCIPAL + (pos[:2] - eye[:2]) * [1, -1] / pitch
    radius = np.abs(axes) @ half[:2] / pitch
    if np.any(np.abs(center - PRINCIPAL) + radius > [WIDTH / 2, HEIGHT / 2]):
        raise ValueError(f"{name} extends outside the image.")

    # Start with the bounding rectangle, then keep only the rotated top face.
    u, v = np.ceil(center - radius).astype(int)
    end_u, end_v = np.floor(center + radius).astype(int)
    rows, cols = np.mgrid[v : end_v + 1, u : end_u + 1]
    xy = (np.column_stack([cols.ravel(), rows.ravel()]) - center) * [1, -1] * pitch
    xy = xy[np.all(np.abs(xy @ axes) <= half[:2], axis=1)]
    count = len(xy)
    if not count:
        raise ValueError(f"No pixel center on {name}.")
    rays = np.column_stack((xy + pos[:2] - eye[:2], np.full(count, -depth)))
    length = np.linalg.norm(rays, axis=1)
    rays /= length[:, None]
    hits = np.empty(count, dtype=np.int32)
    distance = np.empty(count)
    # Include static geometry. Default visual groups exclude collision proxies.
    mj.mj_multiRay(
        model,
        data,
        eye,
        rays.ravel(),
        mj.MjvOption().geomgroup,
        True,
        -1,
        hits,
        distance,
        None,
        count,
        float(length.max()) + 1,
    )
    visible = hits == geom
    np.testing.assert_allclose(distance[visible], length[visible], atol=1e-9)
    if (hits < 0).any() or not visible.any():
        raise ValueError(f"Missed rays or fully hidden face on {name}.")
    seen = int(visible.sum())
    print(
        f"{name:16} uv=({center[0]:6.2f},{center[1]:6.2f})  "
        f"{pitch * 1000:.3f} mm/px  visible={seen}/{count} ({100 * seen / count:.2f}%)"
    )
    return count - seen


def main() -> None:
    model = mj.MjModel.from_xml_path(str(SCENE))
    data = mj.MjData(model)
    focal = focal_length(model)
    print(f"top {WIDTH}x{HEIGHT}, f={focal:.3f} px")
    # Actuator force is joint torque here only because each hinge is directly
    # driven by one actuator with a unit gear.
    np.testing.assert_equal(model.nu, 6)
    np.testing.assert_equal(model.nsensor, 0)
    for i in range(model.nu):
        joint = model.joint(model.actuator(i).name).id
        np.testing.assert_equal(model.jnt_type[joint], int(mj.mjtJoint.mjJNT_HINGE))
        np.testing.assert_equal(model.actuator_trntype[i], int(mj.mjtTrn.mjTRN_JOINT))
        np.testing.assert_equal(model.actuator_trnid[i, 0], joint)
        np.testing.assert_equal(model.actuator_gear[i, 0], 1)
    for pose in ("standby", "ready"):
        mj.mj_resetDataKeyframe(model, data, model.key(pose).id)
        mj.mj_forward(model, data)
        np.testing.assert_allclose(
            data.camera("top").xmat.reshape(3, 3), np.eye(3), atol=1e-9
        )
        print(pose)
        for name in BLOCKS + FLOORS:
            hidden = check_face(model, data, name, focal)
            if pose == "standby" and name in BLOCKS and hidden:
                raise ValueError(f"{name} has {hidden} hidden top pixels in standby.")
    print("PASS fixed-layout top view and six direct drives")


if __name__ == "__main__":
    main()
