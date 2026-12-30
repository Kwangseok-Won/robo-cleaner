# /// script
# requires-python = ">=3.15"
# dependencies = ["mjviser==0.0.17", "mujoco==4.1.0", "viser==1.1.1"]
#
# [tool.uv]
# exclude-newer = "2026-12-30T00:00:00Z"
# ///
"""Write a recorded episode as one page that can be turned and wound back.

With --record the runner keeps the model and every pose. This draws them in 3D with
viser, with a time bar. The page needs neither a server nor the internet. Open it with
a double click, on a phone, or give it to somebody else. docs/monitoring.md shows one.

uv gives this script an environment of its own, because viser needs an older version of
websockets than the lock file has. So the command has neither --locked nor python in it.

Usage (from the repository root):
    uv run --locked robo-cleaner --seed 200 --condition layout --record
    uv run scripts/draw_episode.py                 # the newest episode with --record
    uv run scripts/draw_episode.py results/runs/ID --contacts --out page.html
"""

import argparse
import html
import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import mujoco as mj
import numpy as np
import viser
from mjviser import ViserMujocoScene

RUNS = Path("results/runs")
# What a page is made of. The last one only tells which episode it was.
PARTS = "frames.jsonl", "model.mjb", "summary.json", "episode.json"
EVERY = 4  # Two poses are 5 ms apart. The page gets one of four, and the last one.
HOLD = 2.0  # s for the last pose. An episode that failed ends there.
ABOVE = 0.0005  # m from a marker to its picture, or one would flicker in the other
LOOK_AT, EYE, FOV = (0.12, 0.0, 0.51), (0.80, 0.48, 1.06), 40  # m, m and degrees
LABEL = (0.05, 0.0, 0.76)  # m, above the arm


def pictures(server, model):
    """The markers on their boxes, and how far the top of each is above its middle.

    mjviser leaves the pictures of boxes out.
    """
    found = {}
    for i in np.flatnonzero(model.geom_type == mj.mjtGeom.mjGEOM_BOX):
        geom, texture = model.geom(i), -1
        if geom.matid[0] >= 0:
            texture = model.mat_texid[geom.matid[0], mj.mjtTextureRole.mjTEXROLE_RGB]
        if texture < 0:
            continue
        own = model.tex(texture)
        image = own.data.reshape(own.height[0], own.width[0], own.nchannel[0])
        width, height = 2 * geom.size[:2]
        name = f"/markers/{geom.name}"
        handle = server.scene.add_image(name, image, width, height)
        found[geom.name] = handle, geom.size[2]
    return found


def lay(handle, top, geom):
    """Put a picture on top of its marker.

    viser shows it to somebody who looks along z, with y downwards, as in a camera.
    """
    marker, turned = np.empty(4), np.empty(4)
    mj.mju_mat2Quat(marker, geom.xmat)
    mj.mju_mulQuat(turned, marker, [0, 1, 0, 0])  # half a turn about x
    handle.wxyz = turned
    handle.position = geom.xpos + (top + ABOVE) * geom.xmat[2::3]


def missing(folder):
    """The first part of an episode that is not there or empty, or nothing."""
    for name in PARTS:
        part = folder / name
        if not part.is_file() or not part.stat().st_size:
            return name


def turns(model):
    """Which numbers of a pose are the quaternions of bodies that can turn freely."""
    free = model.jnt_type == mj.mjtJoint.mjJNT_FREE  # three numbers for the place first
    ball = model.jnt_type == mj.mjtJoint.mjJNT_BALL
    return (model.jnt_qposadr + 3 * free)[free | ball][:, None] + np.arange(4)


def read(folder):
    """The model of an episode, its result and its poses. Nothing of them may be lost.

    A page that ends too early would show the reason of a failure beside another pose.
    So would files of two episodes: many of them take equally long.
    """
    model = mj.MjModel.from_binary_path(str(folder / "model.mjb"))
    result, record = (
        json.loads((folder / name).read_text(encoding="utf-8")) for name in PARTS[2:]
    )
    if result["episode_id"] != record["episode_id"]:
        raise ValueError(f"{PARTS[2]} belongs to {result['episode_id']}")
    lines = (folder / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    frames, step = [json.loads(line) for line in lines], model.opt.timestep
    turning = turns(model)
    for number, frame in enumerate(frames):
        pose = np.array(frame["qpos"], float)
        # A comparison with NaN is false. So these ask for what has to be true.
        if not abs(frame["t"] - number * step) <= step / 2:
            raise ValueError(f"the pose at {number * step:.3f} s is missing")
        fits = pose.shape == (model.nq,) and np.isfinite(pose).all()
        if not fits or (abs(np.linalg.norm(pose[turning], axis=1) - 1) > 1e-6).any():
            raise ValueError(f"the pose at {frame['t']} s does not fit the model")
    if not np.array_equal(frames[0]["qpos"], model.key("standby").qpos):
        raise ValueError("the poses do not begin where the model does")
    if not abs(frames[-1]["t"] - result["elapsed_s"]) <= step / 2:
        end = f"{frames[-1]['t']} s, and not at {result['elapsed_s']} s"
        raise ValueError(f"the poses end at {end}")
    return model, result, frames


def draw(folder, contacts=False):
    """The whole episode as the text of a page."""
    model, result, frames = read(folder)
    data = mj.MjData(model)
    # Nobody has to open this server. viser only collects what it would send.
    server = viser.ViserServer(host="127.0.0.1", port=0)
    try:
        camera = server.initial_camera
        camera.look_at, camera.position, camera.fov = LOOK_AT, EYE, np.deg2rad(FOV)
        scene, markers = ViserMujocoScene(server, model, 1), pictures(server, model)
        scene.show_contact_points = contacts
        label = server.scene.add_label(
            "/stage", "", position=LABEL, anchor="bottom-center", font_screen_scale=1.5
        )
        film = server.get_scene_serializer()
        last = len(frames) - 1
        shown = [*range(0, last, EVERY), last]
        for i, following in zip(shown, [*shown[1:], None], strict=True):
            data.qpos[:] = frames[i]["qpos"]
            mj.mj_forward(model, data)
            scene.update_from_mjdata(data)
            for name, marker in markers.items():
                lay(*marker, data.geom(name))
            words = [frames[i]["stage"]]
            if following is None and result["reason"]:
                words.append(result["reason"])
            label.text = ": ".join(words)
            film.insert_sleep(
                frames[following]["t"] - frames[i]["t"] if following else HOLD
            )
        page = film.as_html()
    finally:
        server.stop()
    title = f"{result['seed']} {result['outcome']}"
    if result["reason"]:
        title += f": {result['reason']}"
    return page.replace("<title>Viser</title>", f"<title>{html.escape(title)}</title>")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        help="results/runs/ID of an episode. Without it, the newest one with --record",
    )
    parser.add_argument(
        "--contacts", action="store_true", help="show where things touch each other"
    )
    parser.add_argument("--out", type=Path, help="the page, episode.html in the folder")
    args = parser.parse_args()
    if args.folder:
        folder, lost = args.folder, missing(args.folder)
        if lost == PARTS[0]:
            # A robot that stops before it moves leaves no poses.
            parser.error(f"no poses in {folder}. Record a run with --record")
        if lost:
            parser.error(f"{folder} has no {lost}, so it cannot be drawn")
    else:
        # A run that still goes on, or that broke off, has not left everything.
        runs = [path.parent for path in RUNS.glob(f"*/{PARTS[0]}")]
        runs = [run for run in runs if not missing(run)]
        if not runs:
            parser.error(f"no poses in {RUNS}. Record a run with --record")
        folder = max(runs, key=lambda run: (run / PARTS[0]).stat().st_mtime)
    out = args.out or folder / "episode.html"
    kept = [path for path in folder.iterdir() if path.suffix != ".html"]
    kept = [path for path in kept if path.exists()]  # a link may lead to nothing
    if out.exists() and any(out.samefile(path) for path in kept):
        parser.error(f"--out {out} would take the place of a part of the episode")
    try:
        with redirect_stdout(StringIO()):  # viser tells the address of its server
            page = draw(folder, args.contacts)
    except (KeyError, TypeError, ValueError, mj.FatalError) as broken:
        parser.exit(1, f"{folder} cannot be drawn: {broken}\n")
    out.write_text(page, encoding="utf-8")
    print(f"{out.as_posix()} ({len(page) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
