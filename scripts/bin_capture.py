"""Correlate a top-camera response with its request before choosing a bin."""

import math
from dataclasses import dataclass

import numpy as np
from check_scene import ARM_JOINTS, GRIPPER_JOINT
from find_blocks import HEIGHT, WIDTH, K


@dataclass(frozen=True)
class Frame:
    episode_id: str
    capture_seq: int
    time_s: float
    rgb: np.ndarray
    camera_time_s: float
    intrinsics: np.ndarray
    joint_time_s: float
    angles: np.ndarray


def expose(renderer, data, episode_id, capture_seq):
    """Sample each stream on the same paused MuJoCo clock."""
    camera_time = data.time
    calibration = K.copy()
    joint_time = data.time
    angles = np.array([data.joint(j).qpos[0] for j in (*ARM_JOINTS, GRIPPER_JOINT)])
    renderer.update_scene(data, camera="top")
    return Frame(
        episode_id,
        capture_seq,
        data.time,
        renderer.render(),
        camera_time,
        calibration,
        joint_time,
        angles,
    )


def read(renderer, data, episode_id, capture_seq):
    """Only release pixels from this request, with matching sensor samples."""
    requested = data.time
    frame = expose(renderer, data, episode_id, capture_seq)
    if (
        frame.episode_id != episode_id
        or frame.capture_seq != capture_seq
        or not math.isfinite(requested)
        or not requested == frame.time_s == frame.camera_time_s == frame.joint_time_s
        or data.time != requested
    ):
        raise ValueError("Mismatched capture ID, sequence or timestamp")
    if (
        not np.array_equal(frame.intrinsics, K)
        or frame.angles.shape != (len(ARM_JOINTS) + 1,)
        or not np.isfinite(frame.angles).all()
        or frame.rgb.shape != (HEIGHT, WIDTH, 3)
        or frame.rgb.dtype != np.uint8
    ):
        raise ValueError("Invalid capture data")
    return frame.rgb
