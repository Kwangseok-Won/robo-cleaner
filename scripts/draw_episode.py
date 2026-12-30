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

A file that is there is never replaced, not even a page of this script. Nobody can make
the photographs and poses of an episode again.
"""

import argparse
import hashlib
import html
import json
import os
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import mujoco as mj
import numpy as np
import viser
from mjviser import ViserMujocoScene

RUNS = Path("results/runs")
# What a page is made of. The last one tells whether the others belong together.
PARTS = "frames.jsonl", "model.mjb", "summary.json", "recording.json"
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


def look(path):
    """The size of a file and when it was written.

    Both are 0 without it. Somebody may tidy up between two looks, so there is only one.
    """
    try:
        found = path.stat()
    except OSError:
        return 0, 0
    return found.st_size, found.st_mtime


def missing(folder):
    """The first part of an episode that is not there or empty, or nothing."""
    return next((name for name in PARTS if not look(folder / name)[0]), None)


def begun(run):
    """When the runner wrote its first file here. The first of all is a photograph.

    Its page may be new, and a picture that somebody has laid beside it may be old.
    """
    found = map(look, (run / name for name in ("top.png", *PARTS)))
    return min((time for size, time in found if size), default=look(run)[1])


def newest():
    """The newest episode that can be drawn, and why it is not the newest run.

    A run that still goes on, or that broke off, has not left everything. One that
    stops before the grasp leaves no poses.
    """
    runs = [path for path in RUNS.glob("*") if path.is_dir()]
    words = why = ""
    for run in sorted(runs, key=begun, reverse=True):
        lost = missing(run)
        if not lost:
            return run, words
        words = words or f"{run} is newer, but it has no {lost}"
        if lost != PARTS[0]:
            why = why or f"{run} has no {lost}, so it cannot be drawn. Record it again"
    return None, why or f"no poses in {RUNS}. Record a run with --record"


def read(folder):
    """The model of an episode, its result and its poses, just as they were recorded.

    A lost pose would put the reason of a failure beside another moment, and so would
    the files of another episode. Many of them take equally long, so they look alike.
    Each file is read only once. Another program may change it as soon as it is checked.
    """
    *parts, record = ((folder / name).read_bytes() for name in PARTS)
    record = json.loads(record)
    for name, part in zip(PARTS, parts, strict=False):
        if hashlib.sha256(part).hexdigest() != record["sha256"][name]:
            raise ValueError(f"{name} is not what was recorded")
    poses, model, result = parts
    result = json.loads(result)
    for name, one in (("recording.json", record), ("summary.json", result)):
        if one["episode_id"] != folder.name:
            raise ValueError(f"{name} is of episode {one['episode_id']}")
    return (
        mj.MjModel.from_binary_path("model.mjb", {"model.mjb": model}),
        result,
        list(map(json.loads, poses.splitlines())),
    )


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
    title = f"<title>{html.escape(title)}</title>"
    return page.replace("<title>Viser</title>", title)


def save(page, out):
    """Write the page, unless another file has come there while it was drawn.

    It is whole before it gets its name. So nothing is left of it if the disk is full.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as own:
        ready = Path(own) / "page.html"
        ready.write_text(page, encoding="utf-8", newline="\n")
        # Neither of them takes the place of a file that is there, as replace() does.
        give = os.rename if os.name == "nt" else os.link
        try:
            give(ready, out)
        except OSError:  # on some memory sticks and servers a file has one name only
            with out.open("xb") as stream:  # but not over another file
                stream.write(ready.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        help="results/runs/ID of an episode. Without it, the newest one that has poses",
    )
    parser.add_argument(
        "--contacts", action="store_true", help="show where things touch each other"
    )
    parser.add_argument(
        "--out", type=Path, help="a new file. Without it, episode.html in the folder"
    )
    args = parser.parse_args()
    if folder := args.folder:
        if not folder.is_dir():
            parser.error(f"there is no folder {folder}")
        lost = missing(folder)
        if lost == PARTS[0]:
            # A robot that stops before it moves leaves no poses.
            parser.error(f"no poses in {folder}. Record a run with --record")
        if lost:
            parser.error(
                f"{folder} has no {lost}, so it cannot be drawn. Record it again"
            )
    else:
        folder, words = newest()
        if not folder:
            parser.error(words)
        if words:
            print(words, file=sys.stderr)
    # A link may lead to another episode before this one is drawn.
    folder = folder.resolve()
    out = args.out or folder / "episode.html"
    if os.path.lexists(out):
        parser.error(f"{out} is there, and it stays. Give a new name with --out")
    try:
        with redirect_stdout(StringIO()):  # viser tells the address of its server
            page = draw(folder, args.contacts)
    except (KeyError, OSError, TypeError, ValueError, mj.FatalError) as broken:
        parser.exit(1, f"{folder} cannot be drawn: {broken}\n")
    try:
        save(page, out)
    except OSError as fault:
        parser.exit(1, f"{out} cannot be written: {fault}\n")
    print(f"{out.as_posix()} ({len(page) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
