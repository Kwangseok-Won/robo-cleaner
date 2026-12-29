"""Move one box into one bin using six markers in one RGB frame.

Run with --tag apriltag (default) or --tag 4x4. Use --out results to keep
snapshots, or --sheet markers.svg to print the same markers without a display.
"""

import argparse
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
from find_blocks import (
    DESK_TAGS,
    HEIGHT,
    PAPER,
    TAGS,
    WIDTH,
    arm_model,
    find_markers,
    find_small_markers,
    in_picture,
    look_again,
    on_plane,
    print_marker,
)
from pick_by_camera import READY, joint_targets
from pick_poc import check_workspace, execute

from robo_cleaner.config import ROOT, load_config
from robo_cleaner.io.sim import load_spec

CONFIG = load_config()
TASK = CONFIG["pick_place"]
DESK = CONFIG["desk_top_m"]
BOX, DESTINATION = 5, 6
SQUARE = np.array([[-1, 1], [1, 1], [1, -1], [-1, -1]]) / 2


def sizes(number, stack=False):
    """Side lengths of the black square and of the cutout, in metres."""
    if number == BOX or (stack and number not in DESK_TAGS):
        return TASK["box_marker_m"], TASK["box_paper_m"]
    return TASK["marker_m"], TASK["paper_m"]


def sheet(path, tag, *, stack=False, extra_faces=None):
    """A4, vector cells on white paper. Keep all labels outside the cutouts."""
    words = cv2.aruco.getPredefinedDictionary(TAGS[tag])
    cells = words.markerSize + 2
    label = "AprilTag 36h11" if tag == "apriltag" else "ArUco 4x4_50"
    lines = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
            'viewBox="0 0 210 297" font-family="sans-serif">'
        ),
        '<rect width="210" height="297" fill="white"/>',
        f'<text x="22" y="14" font-size="5">SO-101  /  {label}  /  A4 at 100%</text>',
    ]
    names = {BOX: "BOX", DESTINATION: "SUPPORT" if stack else "BIN"}
    rows = (60, 145, 230)
    if extra_faces:
        names.update(extra_faces)
        rows = (58, 134, 196, 246)
    for i, number in enumerate((*DESK_TAGS, *names)):
        x, y = 58 + 94 * (i % 2), rows[i // 2]
        black, paper = np.multiply(sizes(number, stack), 1000)
        name = names.get(number, "DESK")
        label_y = -paper / 2 - 3 if extra_faces else -35
        image = cv2.aruco.generateImageMarker(words, number, cells)
        # One path avoids hairline gaps between adjacent cells when printing.
        ink = "".join(f"M{c} {r}h1v1h-1z" for r, c in np.argwhere(image == 0))
        lines += [
            f'<g transform="translate({x} {y})">',
            (
                f'<text y="{label_y}" text-anchor="middle" font-size="4">'
                f"{number}   {name}   /   {black:g} mm</text>"
            ),
            (
                f'<rect x="{-paper / 2}" y="{-paper / 2}" '
                f'width="{paper}" height="{paper}" '
                'fill="white" stroke="#aaa" stroke-width="0.15"/>'
            ),
            (
                f'<path transform="scale({black / cells}) '
                f'translate({-cells / 2} {-cells / 2})" '
                f'd="{ink}"/></g>'
            ),
        ]
    lines += [
        '<path stroke="black" stroke-width="0.3" d="M25 275h50M25 273v4M75 273v4"/>',
        '<text x="80" y="276" font-size="4">50 mm    /    Check before cutting</text>',
        "</svg>",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def stick(spec, tag, body, number, position, *, stack, quat=(1, 0, 0, 0), small=False):
    """Attach massless, visual-only paper at its centre pose."""
    name = f"marker_{number}"
    black, paper = sizes(BOX if small else number, stack)
    print_marker(spec, name, TAGS[tag], number, paper / black)
    body.add_geom(
        name=name,
        type=mj.mjtGeom.mjGEOM_BOX,
        size=[paper / 2, paper / 2, PAPER / 2],
        pos=position,
        quat=quat,
        material=name,
        contype=0,
        conaffinity=0,
        mass=0,
    )


def make_model(tag, *, stack=False, spec=None):
    """Only the simulation knows where the camera, box and bin start."""
    scene = "stack_boxes.xml" if stack else "pick_place.xml"
    if spec is None:
        spec = load_spec(ROOT / "scenes" / scene)

    for number, xy in zip(DESK_TAGS, TASK["desk_xy_m"], strict=True):
        stick(spec, tag, spec.worldbody, number, [*xy, DESK + PAPER / 2], stack=stack)
    boxes = {"box": BOX}
    if stack:
        boxes["support"] = DESTINATION
    else:
        stick(
            spec,
            tag,
            spec.body("bin"),
            DESTINATION,
            [0, 0, CONFIG["bin_floor_height_m"] + PAPER / 2],
            stack=False,
        )
    for body, number in boxes.items():
        stick(
            spec,
            tag,
            spec.body(body),
            number,
            [0, 0, (TASK["box_size_m"][2] + PAPER) / 2],
            stack=stack,
        )
    model = spec.compile()
    for name in boxes:
        np.testing.assert_allclose(model.body(name).mass[0], TASK["box_mass_kg"])
        np.testing.assert_allclose(model.geom(name).size * 2, TASK["box_size_m"])
    if not stack:
        np.testing.assert_allclose(
            model.geom("bin_floor").size[:2] * 2, CONFIG["bin_inside_m"]
        )
    return model


def calibrate_frame(image, tag, required, max_height):
    """Check marker IDs and estimate camera pose from measured desk corners."""
    if image.shape != (HEIGHT, WIDTH, 3):
        raise ValueError("Wrong image size for this camera calibration")
    found = find_markers(image, TAGS[tag], unique=True)
    missing = {*DESK_TAGS, *required} - found.keys()
    if missing:
        found |= find_small_markers(image, TAGS[tag], missing)
        missing -= found.keys()
    if missing:
        raise ValueError(f"Missing marker IDs: {sorted(missing)}")
    desk = {
        number: np.column_stack((xy + SQUARE * sizes(number)[0], [DESK + PAPER] * 4))
        for number, xy in zip(DESK_TAGS, TASK["desk_xy_m"], strict=True)
    }
    camera = look_again(found, desk)
    if not np.isfinite(camera).all() or camera[2, 3] <= DESK + max_height + PAPER:
        raise ValueError("Invalid camera pose")
    for number, corners in desk.items():
        residual = in_picture(camera, corners) - found[number]
        error = np.linalg.norm(residual, axis=1).max()
        if not np.isfinite(error) or error > TASK["max_reprojection_px"]:
            raise ValueError("Inconsistent desk markers")

    return camera, found


def marker_pose(camera, found, number, height, side, *, verify_height=False):
    """Recover one square center and heading on the measured plane."""
    points = on_plane(camera, found[number], DESK + height + PAPER)[:, :2]
    if verify_height:
        # The known square shrinks when projected onto a plane too high.
        # Estimate its actual plane by similar triangles. Require the
        # intended tier to be closer than either neighbouring tier.
        sides = np.linalg.norm(np.roll(points, 1, axis=0) - points, axis=1)
        scale = sides.mean() / side
        if not np.isfinite(scale) or scale <= 0:
            raise ValueError("Invalid box marker scale")
        lens = camera[2, 3] - DESK - PAPER
        estimate = lens - (lens - height) / scale
        if not abs(estimate - height) < TASK["box_size_m"][2] / 2:
            raise ValueError("Ambiguous box height")
    center = points.mean(axis=0)
    axis = points[1] - points[0] + points[2] - points[3]
    yaw = np.arctan2(axis[1], axis[0])
    c, s = np.cos(yaw), np.sin(yaw)
    expected = center + side * SQUARE @ [[c, s], [-s, c]]
    error = np.linalg.norm(expected - points, axis=1).max()
    if not np.isfinite(error) or error > TASK["max_marker_error_m"]:
        raise ValueError(f"Inconsistent marker {number}")
    return center, yaw


def marker_poses(
    image, tag, *, stack=False, box_id=BOX, planes=None, verify_box_height=False
):
    """Unproject marker corners onto their measured planes. No colour or depth."""
    box_height = TASK["box_size_m"][2]
    if planes is None:
        planes = (box_height, box_height if stack else CONFIG["bin_floor_height_m"])
    camera, found = calibrate_frame(image, tag, (box_id, DESTINATION), max(planes))
    source = marker_pose(
        camera,
        found,
        box_id,
        planes[0],
        sizes(box_id, stack)[0],
        verify_height=verify_box_height,
    )
    goal = marker_pose(
        camera, found, DESTINATION, planes[1], sizes(DESTINATION, stack)[0]
    )
    return (*source, *goal)


def locate(image, tag):
    spot, yaw, goal, angle = marker_poses(image, tag)
    # Require enough space for the box in any orientation beside the bin.
    c, s = np.cos(angle), np.sin(angle)
    offset = (spot - goal) @ [[c, -s], [s, c]]
    half = CONFIG["bin_inside_m"] / 2 + TASK["wall_thickness_m"]
    gap = np.linalg.norm(np.maximum(np.abs(offset) - half, 0))
    if gap <= np.linalg.norm(TASK["box_size_m"][:2]) / 2:
        raise ValueError("Box too close to the bin")
    return spot, yaw, goal


def move(model, data, observation, snapshot=None):
    """Plan with the arm alone, then verify the motion in the full simulation."""
    spot, yaw, goal = observation
    workspace = check_workspace(model, data)
    steps = joint_targets(
        arm_model(READY), spot, yaw, goal, "wider", workspace=workspace
    )
    print(
        f"Box {spot.round(5)} m, yaw {np.rad2deg(yaw):.2f} deg, bin {goal.round(5)} m"
    )
    if sum(duration for _, duration, _ in steps) > CONFIG["episode_limit_s"]:
        raise ValueError("Planned episode too long")
    execute(model, data, steps, "box", single=TASK, snapshot=snapshot)


def run(tag, out=None):
    model = make_model(tag)
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    mj.mj_forward(model, data)
    with mj.Renderer(model, HEIGHT, WIDTH) as renderer:
        renderer.update_scene(data, camera="top")
        image = renderer.render()
        observation = locate(image, tag)

        def save(name, frame):
            if not cv2.imwrite(
                str(out / f"{name}.png"), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            ):
                raise OSError(f"Could not write {name}.png")

        def snapshot(stage):
            if stage in ("lift", "carry", "settle"):
                renderer.update_scene(data, camera="overview")
                save(stage, renderer.render())

        if out:
            out.mkdir(parents=True, exist_ok=True)
            save("top", image)
        move(model, data, observation, snapshot if out else None)
    print(f"PASS one box in one bin ({tag}, {data.time:.2f} s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", choices=TAGS, default="apriltag")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="Save the input and three snapshots")
    output.add_argument("--sheet", type=Path, help="Write an A4 SVG instead of running")
    args = parser.parse_args()
    if args.sheet:
        sheet(args.sheet, args.tag)
        return
    try:
        run(args.tag, args.out)
    except (ValueError, RuntimeError, cv2.error) as error:
        parser.exit(1, f"STOP: {error}\n")


if __name__ == "__main__":
    main()
