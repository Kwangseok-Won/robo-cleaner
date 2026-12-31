"""Compare one to three ideal cameras before a pick. Never drive the arm."""

import argparse
from pathlib import Path

import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
import pick_place as pick
from find_blocks import LIGHTS, TAGS, K, find_markers
from pick_poc import default_workspace

SETUP = pick.CONFIG["bin_views"]
VIEWS = ("s8", "s7", "grand")
DEFAULT_VIEWS = 1
PRESETS = ("lamp", "warm", "cold", "dim")
WIDTH, HEIGHT = SETUP["size_px"]
PAPER_TOP = pick.DESK + pick.PAPER


def illuminate(model, preset):
    """Scale the lamp and headlight once on a new scene."""
    if preset not in PRESETS:
        raise ValueError(f"Unknown light: {preset}")
    head, light = model.vis.headlight, LIGHTS[preset]
    for channel in (model.light_diffuse, model.light_specular, head.diffuse):
        channel[:] = channel * light.level * light.color
    head.ambient[:] = head.ambient * light.level * light.color


def axes_of(position, above):
    """Axes of a camera that looks at P: right in its picture, up in it, and backwards.

    The camera above has x on the right of its picture, as on a plan. It is nearly level
    in every direction, so half a step of its stand would turn a level picture around.
    """
    back = np.subtract(position, SETUP["aim_m"])
    back /= np.linalg.norm(back)
    right = np.cross([0, 1, 0] if above else [0, 0, 1], back)
    right /= np.linalg.norm(right)
    return np.column_stack((right, np.cross(back, right), back))


def capture(tag, tower, occupied, views=DEFAULT_VIEWS, light="lamp"):
    """Render successive views of one frozen scene with no physics steps."""
    if views not in (1, 2, 3):
        raise ValueError("Expected one to three views")
    model = bins.build(tag, bins.BIN_IDS, tower, False, occupied)
    illuminate(model, light)
    data = bins.start(model)
    camera = model.camera("top")
    images = {}
    with mj.Renderer(model, HEIGHT, WIDTH) as renderer:
        for name in VIEWS[:views]:
            settings = SETUP[name]
            position = settings["position_m"]
            axes = axes_of(position, above=name == "s8")
            mj.mju_mat2Quat(camera.quat, axes.ravel())
            camera.pos[:] = np.add(position, (0, 0, pick.DESK))
            camera.fovy[0] = settings["fovy_deg"]
            mj.mj_forward(model, data)
            renderer.update_scene(data, camera="top")
            images[name] = renderer.render()
    return images


def intrinsic(name):
    """Pinhole intrinsics, with pixel centers at integer coordinates."""
    f = HEIGHT / (2 * np.tan(np.deg2rad(SETUP[name]["fovy_deg"]) / 2))
    return np.array([[f, 0, (WIDTH - 1) / 2], [0, f, (HEIGHT - 1) / 2], [0, 0, 1]])


def check_projection(projection, world, pixels):
    points = world @ projection[:, :3].T + projection[:, 3]
    if not np.isfinite(points).all() or (points[:, 2] <= 0).any():
        raise ValueError("Point behind the camera")
    errors = np.linalg.norm(points[:, :2] / points[:, 2:] - pixels, axis=1)
    if errors.max() > pick.TASK["max_reprojection_px"]:
        raise ValueError("Inconsistent corner projections")


def observe(image, name, tag):
    """Estimate extrinsics only from the four measured tabletop squares."""
    found = find_markers(image, TAGS[tag], unique=True)
    missing = {*pick.DESK_TAGS, pick.BOX} - found.keys()
    if missing:
        raise ValueError(f"{name}: missing markers {sorted(missing)}")
    corners = np.concatenate(
        [xy + pick.SQUARE * pick.TASK["marker_m"] for xy in pick.TASK["desk_xy_m"]]
    )
    world = np.column_stack((corners, np.full(len(corners), PAPER_TOP)))
    pixels = np.concatenate([found[i] for i in pick.DESK_TAGS])
    matrix = intrinsic(name)
    ok, turn, shift = cv2.solvePnP(world, pixels, matrix, None)
    if not ok:
        raise ValueError(f"{name}: camera pose unavailable")
    rot = cv2.Rodrigues(turn)[0]
    projection = matrix @ np.column_stack((rot, shift))
    check_projection(projection, world, pixels)
    return projection, found[pick.BOX]


def measure(top, other, expected):
    """Check corresponding corners of marker 5, not just its center."""
    top_proj, top_pixels = top
    aux_proj, aux_pixels = other
    xyzw = cv2.triangulatePoints(top_proj, aux_proj, top_pixels.T, aux_pixels.T).T
    if not np.isfinite(xyzw).all() or np.any(np.abs(xyzw[:, 3]) < 1e-10):
        raise ValueError("Unresolved viewing rays")
    points = xyzw[:, :3] / xyzw[:, 3:]
    check_projection(top_proj, points, top_pixels)
    check_projection(aux_proj, points, aux_pixels)
    heights = points[:, 2] - PAPER_TOP
    if np.max(np.abs(heights - expected)) > SETUP["height_tolerance_m"]:
        raise ValueError("Unexpected box height")
    return float(heights.mean())


def inspect_views(frames, tag, tower):
    """Only the top view can clear a floor. Check every enabled pair."""
    if not frames or frames.keys() != set(VIEWS[: len(frames)]):
        raise ValueError("Expected the overhead view first, then front, then side")
    for name, image in frames.items():
        if image.shape != (HEIGHT, WIDTH, 3) or image.dtype != np.uint8:
            raise ValueError(f"{name}: wrong camera image format")
    # Remap only the overhead view to the existing 50-degree bin detector.
    photo = cv2.warpPerspective(
        frames["s8"],
        K @ np.linalg.inv(intrinsic("s8")),
        (pick.WIDTH, pick.HEIGHT),
        flags=cv2.INTER_CUBIC,
    )
    seen = bins.sense(photo, tag, bins.BIN_IDS, tower)
    heights = {}
    if len(frames) > 1:
        top = observe(frames["s8"], "s8", tag)
        expected = pick.TASK["box_size_m"][2] * (1 + tower)
        for name in VIEWS[1 : len(frames)]:
            other = observe(frames[name], name, tag)
            heights[name] = measure(top, other, expected)
    return seen, heights


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--views",
        type=int,
        choices=(1, 2, 3),
        default=DEFAULT_VIEWS,
        help="Start with the overhead S8+ alone, then add front and side views.",
    )
    parser.add_argument("--tag", choices=TAGS, default="apriltag")
    parser.add_argument("--light", choices=PRESETS, default="lamp")
    parser.add_argument("--tower", action="store_true")
    parser.add_argument(
        "--occupied", type=int, nargs="+", choices=bins.BIN_IDS, default=()
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    frames = capture(args.tag, args.tower, args.occupied, args.views, args.light)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, image in frames.items():
            bins.save(args.out / f"{name}.png", image)
    try:
        seen, heights = inspect_views(frames, args.tag, args.tower)
        for name, height in heights.items():
            print(f"s8 + {name}: box top {height * 1000:.2f} mm")
        print(f"Verified empty bins: {seen.empty}")
        target, _ = bins.plan(seen, None, args.tower, default_workspace())
        print(f"Proposed bin: {target} (no motion)")
    except (ValueError, cv2.error) as exc:
        parser.exit(1, f"STOP: {exc}\n")


if __name__ == "__main__":
    main()
