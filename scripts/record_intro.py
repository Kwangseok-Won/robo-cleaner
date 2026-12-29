"""Record what the introduction page shows: the fixture and three moves of the arm.

The page replays joint angles that MuJoCo gives here. Its boxes move by another physics
engine, so nothing on that page is a result. docs/monitoring.md

Usage (from the repository root):
    uv run --locked python scripts/record_intro.py
"""

import json
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
from check_scene import ARM_JOINTS, GRIPPER_JOINT
from find_blocks import HEIGHT, TAGS, TIP, WIDTH

from robo_cleaner.config import ROOT
from robo_cleaner.io.sim import ARM

OUTPUT = ROOT / "web/pages/src/intro/scene.json"
TAG = "apriltag"
JOINTS = (*ARM_JOINTS, GRIPPER_JOINT)
EVERY = 8  # physics steps, so 25 samples in a second
# The bins that are full, and the nearest empty one that the arm has to choose then.
CASES = {(): 6, (6,): 8, (6, 8): 7}


def rounded(values, digits=6):
    return np.round(np.asarray(values, dtype=float), digits).tolist()


def pose(thing):
    """Metres, and a quaternion with the real part last, as three.js has it."""
    turn = np.asarray(thing.quat) / np.linalg.norm(thing.quat)
    return {"at": rounded(thing.pos), "turn": rounded(np.roll(turn, -1))}


def links():
    """Every body of the arm with the meshes that a viewer draws."""
    spec = mj.MjSpec.from_file(str(ARM))
    colours = {material.name: material.rgba[:3] for material in spec.materials}
    found = []

    def walk(body, parent):
        joint = next(iter(body.joints), None)
        if joint and (list(joint.axis) != [0, 0, 1] or any(joint.pos)):
            raise RuntimeError(f"{joint.name} does not turn about the z axis")
        parts = [
            {"mesh": g.meshname, **pose(g), "colour": rounded(colours[g.material], 3)}
            for g in body.geoms
            if g.classname.name == "visual"
        ]
        number = JOINTS.index(joint.name) if joint else None
        link = {"name": body.name, "parent": parent, **pose(body), "joint": number}
        found.append(link | {"parts": parts})
        for child in body.bodies:
            walk(child, body.name)

    walk(spec.body("base"), None)
    return found


def fixture():
    """Everything that does not belong to the arm, from the model of the experiment."""
    model = bins.build(TAG, bins.BIN_IDS, True, False)
    names = {bins.body_name(number): number for number in bins.BIN_IDS}
    words = cv2.aruco.getPredefinedDictionary(TAGS[TAG])

    def solid(geom):
        return {"at": rounded(geom.pos), "half": rounded(geom.size)}

    def parts(body):
        first = model.body(body).geomadr[0]
        geoms = map(model.geom, range(first, first + model.body(body).geomnum[0]))
        return [solid(geom) for geom in geoms if geom.contype[0]]

    def marker(number):
        geom = model.geom(f"marker_{number}")
        body = model.body(geom.bodyid[0]).name
        black, paper = bins.pick.sizes(5 if body in names else number)
        cells = cv2.aruco.generateImageMarker(words, number, words.markerSize + 2)
        return {
            "number": number,
            "on": names.get(body, body),
            "at": rounded(geom.pos),
            "black": black,
            "paper": paper,
            "cells": ["".join("1" if c else "0" for c in row) for row in cells],
        }

    def box(name):
        body, geom = model.body(name), model.geom(name)
        return {
            **pose(body),
            "half": rounded(geom.size),
            "mass": round(body.mass[0], 6),
            "friction": geom.friction[0],
            "colour": rounded(geom.rgba[:3], 3),
        }

    camera, desk, tip = model.camera("top"), model.geom("desk"), model.site(TIP)
    height = camera.pos[2] - desk.pos[2] - desk.size[2]
    half = height * np.tan(np.deg2rad(camera.fovy[0]) / 2)
    return {
        "arm": pose(model.body("arm_mount")),
        "tip": {"on": model.body(tip.bodyid[0]).name, "at": rounded(tip.pos)},
        "desk": solid(desk),
        "bins": {
            number: {"at": rounded(model.body(name).pos), "parts": parts(name)}
            for name, number in names.items()
        },
        "floor": {
            "top": bins.FLOOR,
            "cells": bins.TASK["grid_cells"],
            "cell": bins.TASK["cell_m"],
        },
        "boxes": [box("support"), box("box")],  # the lower one first
        "markers": [marker(n) for n in (*bins.pick.DESK_TAGS, 5, *bins.BIN_IDS)],
        "camera": {
            "at": rounded(camera.pos),
            # Half of what it sees of the desk along x and y.
            "sees": rounded([half * WIDTH / HEIGHT, half]),
        },
    }


def move(occupied, expected):
    """One episode: when each stage begins, the joint angles in radians and, to check
    the arm of the page, where MuJoCo has the gripper after the last sample."""
    stages, joints, hand, step = [], [], [], [0]

    def sample(stage, _, data):
        if not stages or stages[-1][0] != stage:
            stages.append([stage, round(data.time, 3)])
        if step[0] % EVERY == 0:
            joints.append(rounded(data.qpos[: len(JOINTS)], 4))
            hand[:] = rounded(data.body("gripper").xpos, 5)
        step[0] += 1

    # Samples come with a log. It goes to the current folder and is not wanted here.
    with TemporaryDirectory() as folder, chdir(folder):
        model, _, _ = bins.run(tower=True, occupied=occupied, sample=sample, log=True)
        first = Path("logs/events.jsonl").read_text(encoding="utf-8").splitlines()[0]
    if (chosen := json.loads(first)["bin_id"]) != expected:
        raise RuntimeError(f"Bin {chosen} instead of {expected}")
    step_s = round(model.opt.timestep * EVERY, 6)
    return {"step_s": step_s, "stages": stages, "joints": joints, "hand": hand}


def check_way_home(moves):
    """The page goes back to the first posture by itself, with every place taken."""
    model = bins.build(TAG, bins.BIN_IDS, True, False, bins.BIN_IDS)
    data = bins.start(model)
    arm = {model.body(link["name"]).id for link in links()}
    for number, one in moves.items():
        first, last = np.array(one["joints"][0]), np.array(one["joints"][-1])
        for share in np.linspace(0, 1, 101):
            data.qpos[: len(JOINTS)] = last + (first - last) * share
            mj.mj_forward(model, data)
            pairs = model.geom_bodyid[data.contact.geom]
            if any((a in arm) != (b in arm) for a, b in pairs):
                raise RuntimeError(f"Something is in the way back from bin {number}")


def record():
    moves = {number: move(occupied, number) for occupied, number in CASES.items()}
    check_way_home(moves)
    return {**fixture(), "links": links(), "moves": moves}


def main():
    scene = record()
    text = json.dumps(scene, separators=(",", ":"))
    OUTPUT.write_text(text + "\n", encoding="utf-8", newline="\n")
    print({number: len(one["joints"]) for number, one in scene["moves"].items()})


if __name__ == "__main__":
    main()
