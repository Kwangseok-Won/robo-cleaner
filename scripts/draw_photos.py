"""Draw the photos that a phone would take of the printed pages, for a trial.

scripts/check_camera.py needs a printer and a camera. This script plays both: MuJoCo
shows the pages and the blocks, and the picture then gets the distortion, the blur and
the noise of a lens and a sensor. So the check can be tried, and its own errors show,
before anybody prints anything. The true lens of every camera is written below.

Usage (from the repository root):
    uv run --locked python scripts/draw_photos.py results/drawn --camera webcam
    uv run --locked python scripts/check_camera.py results/drawn/webcam
It draws pictures, so it needs a graphics context (see scripts/find_blocks.py).
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import cv2
import mujoco as mj
import numpy as np
from check_camera import INK, PAGE, blocks_page, board_page, true_box
from find_blocks import from_vector

WIDE = 3000, 2250  # pixels of the drawn picture before the lens bends it
PHOTOS = {"lens": 20, "blocks": 12}


@dataclass(frozen=True)
class Camera:
    size: tuple  # pixels
    focal: float  # pixels
    middle: tuple  # how far the lens sits off the middle of the picture, pixels
    bend: tuple  # distortion k1, k2, p1, p2
    noise: float  # standard deviation, brightness from 0 to 255
    drift: float = 0.0  # standard deviation of the middle between photos, pixels
    breath: float = 0.0  # standard deviation of the focal length, as a share of it


CAMERAS = {
    "webcam": Camera((1280, 720), 915, (-14, 8), (0.09, -0.18, 1e-3, 5e-4), 4),
    "phone": Camera((2000, 1500), 1530, (12, -9), (0.02, -0.03, 4e-4, -3e-4), 3),
    # Its lens floats by about half a degree, and it focuses again for every photo.
    "restless_phone": Camera(
        (2000, 1500), 1530, (12, -9), (0.02, -0.03, 4e-4, -3e-4), 3, 15, 0.01
    ),
}


def desk(page, blocks) -> mj.MjModel:
    """A brown desk with one page and, if wanted, the blocks in their places."""
    spec = mj.MjSpec()
    spec.visual.global_.offwidth, spec.visual.global_.offheight = WIDE
    spec.visual.quality.offsamples = 8
    spec.visual.map.znear = 0.01
    spec.visual.headlight.ambient = [0.45] * 3
    spec.visual.headlight.diffuse = [0.35] * 3
    spec.visual.headlight.specular = [0] * 3
    spec.worldbody.add_light(pos=[0.5, 0.6, 1.8], dir=[-0.25, -0.3, -0.9])
    height, width = page.shape[:2]
    texture = spec.add_texture(
        name="page",
        type=mj.mjtTexture.mjTEXTURE_2D,
        width=width,
        height=height,
        nchannel=3,
    )
    texture.data = page.tobytes()
    paper = spec.add_material(name="page", rgba=[0.92, 0.92, 0.92, 1])
    paper.textures[mj.mjtTextureRole.mjTEXROLE_RGB] = "page"
    cube = mj.mjtGeom.mjGEOM_BOX
    spec.worldbody.add_geom(
        type=cube, size=[1, 1, 0.01], pos=[0, 0, -0.0101], rgba=[0.7, 0.55, 0.4, 1]
    )
    half = [*PAGE / 2000, 0.00005]
    spec.worldbody.add_geom(type=cube, size=half, pos=[0, 0, -0.00005], material="page")
    for name in INK if blocks else ():
        x, y, yaw, *size = true_box(name)
        ink = np.array(INK[name]) / 255
        spec.worldbody.add_geom(
            type=cube,
            size=np.array(size) / 2,
            pos=[x, y, size[2] / 2],
            quat=[np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)],
            rgba=[*(0.12 + 0.75 * ink), 1],  # printed ink is duller than a screen
        )
    return spec.compile()


class Studio:
    """A page on a desk, and a camera that can be put anywhere above it."""

    def __init__(self, camera, page, blocks):
        self.camera, self.model = camera, desk(page, blocks)
        self.data = mj.MjData(self.model)
        self.model.vis.global_.fovy = 75
        mj.mj_forward(self.model, self.data)
        self.renderer = mj.Renderer(self.model, WIDE[1], WIDE[0])

    def photo(self, pose, rng) -> np.ndarray:
        """A photo from a camera pose: x right, y down, z forward."""
        view = mj.MjvCamera()
        view.type = mj.mjtCamera.mjCAMERA_FREE
        self.renderer.update_scene(self.data, view)
        for eye in self.renderer.scene.camera:
            eye.pos, eye.forward, eye.up = pose[:3, 3], pose[:3, 2], -pose[:3, 1]
        drawn = self.renderer.render()
        (width, height), focal = self.camera.size, self.camera.focal
        focal *= 1 + rng.normal(0, self.camera.breath)
        middle = np.array([width - 1, height - 1]) / 2 + self.camera.middle
        middle += rng.normal(0, self.camera.drift, 2)
        lens = np.array([[focal, 0, middle[0]], [0, focal, middle[1]], [0, 0, 1]])
        grid = np.stack(np.meshgrid(np.arange(width), np.arange(height)), axis=-1)
        rays = cv2.undistortPoints(
            grid.reshape(-1, 1, 2).astype(np.float64), lens, np.array(self.camera.bend)
        )[:, 0]
        far = WIDE[1] / (2 * np.tan(np.deg2rad(self.model.vis.global_.fovy) / 2))
        spots = rays * far + (np.array(WIDE) - 1) / 2
        spots = spots.reshape(height, width, 2).astype(np.float32)
        photo = cv2.remap(drawn, spots, None, cv2.INTER_LINEAR).astype(np.float32)
        photo = cv2.GaussianBlur(photo, (0, 0), width / 1600)
        photo += rng.normal(0, self.camera.noise, photo.shape)
        return np.clip(photo, 0, 255).astype(np.uint8)


def look_at(spot, distance, tilt, turn, rng) -> np.ndarray:
    """A camera pose with a spot on the desk in the middle of its view."""
    down = from_vector([np.pi, 0, 0, 0, 0, 0])
    swing = rng.uniform(0, 2 * np.pi)
    lean = from_vector([tilt * np.cos(swing), tilt * np.sin(swing), 0, 0, 0, 0])
    roll = from_vector([0, 0, turn, 0, 0, 0])
    pose = roll @ lean @ down
    pose[:3, 3] = [*spot, 0] - distance * pose[:3, 2]
    return pose


def draw_camera(folder, camera) -> None:
    rng = np.random.default_rng(1)
    reach = np.array(camera.size) / camera.focal * 0.7  # metres seen from 0.70 m
    room = np.maximum(reach - PAGE / 1000, 0) / 2  # where the whole page is in view
    for part, page in (("lens", board_page()), ("blocks", blocks_page())):
        studio = Studio(camera, page, part == "blocks")
        (folder / part).mkdir(parents=True, exist_ok=True)
        for number in range(PHOTOS[part]):
            if part == "lens":
                spot, distance = (
                    rng.uniform(-0.4, 0.4, 2) * reach,
                    rng.uniform(0.45, 0.7),
                )
                tilt, turn = rng.uniform(0.1, 0.6), rng.uniform(-3, 3)
            else:
                spot, distance = rng.uniform(-1, 1, 2) * room, rng.uniform(0.65, 0.75)
                tilt, turn = rng.uniform(0, 0.15), rng.normal(0, 0.1)
            pose = look_at(spot, distance, tilt, turn, rng)
            photo = cv2.cvtColor(studio.photo(pose, rng), cv2.COLOR_RGB2BGR)
            quality = [cv2.IMWRITE_JPEG_QUALITY, 92]
            path = folder / part / f"{number:02}.jpg"
            cv2.imencode(".jpg", photo, quality)[1].tofile(path)
        studio.renderer.close()
    print(f"Drew {folder}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="gets one folder per camera")
    parser.add_argument("--camera", choices=CAMERAS, help="draw only this one")
    args = parser.parse_args()
    for name, camera in CAMERAS.items():
        if args.camera in (None, name):
            draw_camera(args.folder / name, camera)


if __name__ == "__main__":
    main()
