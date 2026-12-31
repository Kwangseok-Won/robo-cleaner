"""Draw the desk with one printed mark, see docs/one_mark.md.

  side   a person's view: the arm, the phone on its holder and everything on the desk
  phone  the photograph that the robot gets
  found  the same with the box, the bins and the mark that the robot has found in it

Everything lies as somebody has put it down by eye. Another --seed is another layout,
and --level goes from one box and one bin up to a tower and three bins.

Usage (from the repository root):
    uv run --locked python scripts/draw_desk.py --out results/desk.png
    uv run --locked python scripts/draw_desk.py --level 1 --view phone --out photo.png
    uv run --locked python scripts/draw_desk.py --seed 1100 --view found --out found.jpg
"""

import argparse
from pathlib import Path

import bin_layout
import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
import plain_desk
import see_desk
from pick_poc import default_workspace

from robo_cleaner.perception import perception

EYE = {"lookat": (0.19, 0.02, 0.64), "distance": 1.28, "azimuth": 146, "elevation": -22}


def world(level, seed, condition="layout"):
    """The scene of this layout, as the robot meets it in the evaluation."""
    stage, desk = bin_layout.LEVELS[level], plain_desk.PlainDesk()
    layout = bin_layout.of_level(bin_layout.draw(seed, condition), level)
    tower = stage.boxes == 2
    known = "apriltag", stage.bins, tower, False, layout.occupied
    model = bins.build(*known, plain=desk)
    plain_desk.hang_phone(model)
    if not tower:
        bin_layout.turn_like_a_tower(model)
    bin_layout.arrange(model, layout)
    plain_desk.by_eye(model, layout, seed)
    return model, bins.start(model), desk


def side(level, seed, width):
    model, data, _ = world(level, seed)
    height = round(width * 0.625)
    model.vis.global_.offwidth, model.vis.global_.offheight = width, height
    camera = mj.MjvCamera()
    camera.type = mj.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = EYE["lookat"]
    camera.distance, camera.azimuth = EYE["distance"], EYE["azimuth"]
    camera.elevation = EYE["elevation"]
    with mj.Renderer(model, height, width) as renderer:
        renderer.update_scene(data, camera=camera)
        return plain_desk.expose(renderer)[0].clip(0, 255).astype(np.uint8)


def phone(level, seed, found=False):
    """The photograph, or a copy with lines around everything that was found."""
    model, data, desk = world(level, seed)
    with desk, mj.Renderer(model, *desk.size) as renderer:
        photo, joints = desk.photograph(renderer, model, data)
        if not found:
            return photo
        arm, area = plain_desk.ArmView().bend(joints), default_workspace()
        boxes, edges = bin_layout.LEVELS[level].boxes, (area.lower[:2], area.upper[:2])
        seen = perception.detect(photo, plain_desk.LENS, arm, edges, boxes)
        arm.close()
    return see_desk.draw(photo, plain_desk.LENS, seen, boxes)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--level", type=int, choices=bin_layout.LEVELS, default=5)
    parser.add_argument("--seed", type=int, default=1009)
    parser.add_argument("--view", choices=("side", "phone", "found"), default="side")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--out", type=Path, required=True, help="a .png or a .jpg file")
    args = parser.parse_args()
    if args.seed < 0:
        parser.error("--seed must be non-negative")
    if args.out.suffix not in (".png", ".jpg"):  # known before the picture is drawn
        parser.error("--out has to end in .png or .jpg")
    if args.view == "side":
        picture = side(args.level, args.seed, args.width)
    else:
        picture = phone(args.level, args.seed, args.view == "found")
        factor = args.width / picture.shape[1]
        if factor < 1:
            picture = cv2.resize(picture, None, None, factor, factor, cv2.INTER_AREA)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    picture = cv2.cvtColor(picture, cv2.COLOR_RGB2BGR)
    data = cv2.imencode(args.out.suffix, picture, [cv2.IMWRITE_JPEG_QUALITY, 88])[1]
    args.out.write_bytes(data.tobytes())  # imwrite cannot open Korean paths on Windows
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
