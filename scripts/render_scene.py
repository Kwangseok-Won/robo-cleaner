"""Render scene v0 to a PNG file without opening the viewer.

Usage (from the repository root):
    uv run python scripts/render_scene.py
    uv run python scripts/render_scene.py --key standby --camera top --out <file>
    (add --width 640 --height 480 for the size of the second picture below)

The picture is written with the standard library only (zlib and struct), so the
project needs no image package. The deck asks for a screenshot of the viewer.
This file is a second way to get a picture of the same scene.

src/robo_cleaner/io/sim.py puts the arm into the scene. Loading prints one warning
about an empty prefix on the error stream. scripts/view_scene.py opens the viewer.

What was run on 2026-12-01: this script with MuJoCo 4.0.1 on Windows 11, under
Python 3.14.10 and Python 3.15.2. It wrote docs/img/scene_v0.png (keyframe ready,
camera overview) and docs/img/scene_v0_top.png (keyframe standby, camera top).
The top picture was the same file in every run. The overview picture was not: in
twelve runs, up to 16 pixels on the arm differed by one level of one colour. So do
not compare the pictures by checksum.

What was run on 2026-12-07: this script with MuJoCo 4.1.0 on Windows 11, under
Python 3.15.2. It drew both pictures into another folder. They show the same scene
as the committed files, but pixels differ, most of them by one or two levels. 1,143
pixels of the overview picture and 654 of the top picture differ by more than ten
levels (at most 94 and 66), mostly on the edges of the arm.

Both comparisons predate the AM7T-106MP tabletop. The current pictures were
rendered with that table on Linux using MuJoCo 4.1.0.
"""

import argparse
import struct
import zlib
from pathlib import Path

import mujoco
import numpy as np

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import SCENE, load_model

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    """One PNG chunk: length, kind, payload, checksum."""
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def write_png(path: Path, image: np.ndarray) -> None:
    """Write an (height, width, 3) uint8 array as an RGB PNG file."""
    height, width, _ = image.shape
    rows = b"".join(b"\x00" + image[row].tobytes() for row in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunks = [
        png_chunk(b"IHDR", header),
        png_chunk(b"IDAT", zlib.compress(rows, 9)),
        png_chunk(b"IEND", b""),
    ]
    path.write_bytes(PNG_SIGNATURE + b"".join(chunks))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render one keyframe to a PNG file.")
    parser.add_argument("--scene", type=Path, default=SCENE)
    parser.add_argument("--key", default="ready", help="keyframe name")
    parser.add_argument("--camera", default="overview", help="camera name")
    parser.add_argument("--out", default=str(ROOT / "docs" / "img" / "scene_v0.png"))
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=720)
    args = parser.parse_args()

    model = load_model(args.scene)
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, model.key(args.key).id)
    mujoco.mj_forward(model, data)
    with mujoco.Renderer(model, args.height, args.width) as renderer:
        renderer.update_scene(data, camera=args.camera)
        image = renderer.render()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_png(out, image)
    size = f"{args.width} x {args.height}"
    print(f"wrote {out.name}: {size}, keyframe {args.key}, camera {args.camera}")


if __name__ == "__main__":
    main()
