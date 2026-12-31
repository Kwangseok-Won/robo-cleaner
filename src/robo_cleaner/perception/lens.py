"""One photograph, and how its camera turns places of the desk into pixels.

A camera pose is a 4 x 4 matrix in the axes of the robot: x of the camera points to the
right in the picture, y downwards and z away from it. A photograph of a real lens has to
be straightened before.
"""

from dataclasses import dataclass, replace
from functools import cached_property

import cv2
import numpy as np

from robo_cleaner.config import load_config

SETUP = load_config()["perception"]
WAYS = 12  # an edge counts only where it gets brighter in nearly the same direction


@dataclass(frozen=True)
class Lens:
    """The focal length in pixels and the size of the picture. It looks through its
    middle."""

    focal: float
    width: int
    height: int

    @classmethod
    def of(cls, fovy_deg, width, height):
        """fovy_deg: the angle of view from the upper to the lower edge."""
        return cls(height / 2 / np.tan(np.deg2rad(fovy_deg) / 2), width, height)

    @property
    def size(self):
        return np.array([self.width, self.height])

    @property
    def matrix(self):
        u, v = (self.size - 1) / 2  # the centre of the first pixel is at 0
        return np.array([[self.focal, 0, u], [0, self.focal, v], [0, 0, 1]])

    def pixels(self, camera, points):
        """Where this camera sees points of the world."""
        seen = (points - camera[:3, 3]) @ camera[:3, :3]
        return seen[..., :2] / seen[..., 2:] * self.focal + (self.size - 1) / 2

    def places(self, camera, pixels, away):
        """The points of the world behind some pixels, so many metres away along z."""
        rays = (pixels - (self.size - 1) / 2) / self.focal
        seen = np.concatenate((rays, np.ones((*rays.shape[:-1], 1))), axis=-1)
        return seen * away[..., None] @ camera[:3, :3].T + camera[:3, 3]

    def inside(self, pixels, border=0):
        """Which pixels lie in the picture and not in its border."""
        return ((pixels >= border) & (pixels <= self.size - 1 - border)).all(axis=-1)

    def nearest(self, pixels):
        """Column and row of the pixel of the picture next to each of these."""
        near = np.clip(np.rint(pixels).astype(int), 0, self.size - 1)
        return near[..., 0], near[..., 1]


def resized(photo, lens, factor):
    """The photograph in another size, and its lens."""
    height = max(round(factor * lens.height), 1)
    width = max(round(factor * lens.width), 1)
    way = cv2.INTER_AREA if factor < 1 else cv2.INTER_CUBIC
    small = cv2.resize(photo, (width, height), interpolation=way)
    return small, Lens(lens.focal * height / lens.height, width, height)


@dataclass(frozen=True)
class View:
    """A photograph, the same as in white light of the usual brightness, the pose of
    its camera, and the pixels where the arm may hide something."""

    image: np.ndarray
    white: np.ndarray
    lens: Lens
    camera: np.ndarray
    hidden: np.ndarray

    def pixels(self, points):
        return self.lens.pixels(self.camera, points)

    def but(self, **changes):
        """The same photograph with another camera pose, or with more hidden.

        What was measured in it stays.
        """
        other = replace(self, **changes)
        for name in ("slopes", "away", "light"):
            if name in vars(self):
                vars(other)[name] = vars(self)[name]
        return other

    @cached_property
    def light(self):
        """The brightness in white light, that of the brightest colour."""
        return self.white.max(axis=2)

    @cached_property
    def slopes(self):
        """How much the picture changes for every pixel to the right and downwards.

        Of the colours, the one that changes most. Wood is as bright as some floors.
        """
        image = cv2.GaussianBlur(
            self.white.astype(np.float32), (0, 0), SETUP["blur_px"]
        )
        right, down = (
            cv2.Scharr(image, cv2.CV_32F, *way) / 32 for way in ((1, 0), (0, 1))
        )
        most = np.hypot(right, down).argmax(axis=2)[..., None]
        return tuple(
            np.take_along_axis(slope, most, axis=2)[..., 0] for slope in (right, down)
        )

    @cached_property
    def away(self):
        """Pixels from every place to the next edge, for each of the directions in which
        it may get brighter there."""
        right, down = self.slopes
        steep = np.hypot(right, down)
        angle = np.arctan2(down, right)
        # The highest places of the slope, seen across the edge
        ways = np.rint(np.mod(angle, np.pi) / (np.pi / 4)).astype(int) % 4
        peak = np.zeros(steep.shape, bool)
        for number, step in enumerate(((1, 0), (1, 1), (0, 1), (-1, 1))):
            one, other = (
                np.roll(steep, (s * step[1], s * step[0]), (0, 1)) for s in (1, -1)
            )
            peak |= (ways == number) & (steep >= one) & (steep > other)
        edge = peak & (steep >= SETUP["slope_min"])
        way = np.mod(angle, 2 * np.pi) / (2 * np.pi) * WAYS
        layers = []
        for number in range(WAYS):
            off = np.abs(np.mod(way - number + WAYS / 2, WAYS) - WAYS / 2)
            blank = (~(edge & (off <= 1))).astype(np.uint8)
            layers.append(cv2.distanceTransform(blank, cv2.DIST_L2, 3))
        return np.stack(layers)

    def distance(self, pixels, across, either=True):
        """From every pixel to the next edge that runs in its direction.

        across: the direction from one side of the expected edge to the other.
        either: whether it may get darker in this direction as well as brighter.
        """
        way = np.mod(np.arctan2(across[..., 1], across[..., 0]), 2 * np.pi)
        way = np.rint(way / (2 * np.pi) * WAYS).astype(int) % WAYS
        u, v = self.lens.nearest(pixels)
        near = self.away[way, v, u]
        other = self.away[(way + WAYS // 2) % WAYS, v, u]
        return np.where(either, np.minimum(near, other), near)

    def steepest(self, pixels, across, reach, steps, either=True):
        """How far beside every pixel the steepest place is, and how steep it is.

        What is nearer counts a little more. reach: how far to look to both sides.
        """
        line = np.linspace(-reach, reach, steps)
        spots = (pixels[:, None] + line[:, None] * across[:, None]).astype(np.float32)
        right, down = (
            cv2.remap(slope, spots[..., 0], spots[..., 1], cv2.INTER_LINEAR)
            for slope in self.slopes
        )
        steep = right * across[:, None, 0] + down * across[:, None, 1]
        either = np.broadcast_to(either, len(pixels))[:, None]
        steep = np.where(either, np.abs(steep), np.maximum(steep, 0))
        best = (steep * (1 - 0.3 * abs(line) / reach)).argmax(axis=1)
        best, row = np.clip(best, 1, steps - 2), np.arange(len(best))
        a, b, c = (steep[row, best + k] for k in (-1, 0, 1))
        bend = a - 2 * b + c
        part = np.where(bend < 0, (a - c) / np.where(bend < 0, 2 * bend, 1), 0)
        return line[best] + np.clip(part, -1, 1) * (line[1] - line[0]), b
