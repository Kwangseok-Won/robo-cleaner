"""Fetch the SO-101 model of MuJoCo Menagerie into the folder .menagerie/.

Usage (from the repository root, once after cloning and after every upgrade of the
mujoco-menagerie package):
    uv run python scripts/fetch_model.py

Menagerie checks the archive against its registry and caches each model version
separately. After verifying the files, link the scene's stable directory name to
that version so that so101.xml and its relative mesh paths stay together.

The first run needs the network (about 4 MB from the GitHub release of Menagerie).
Later runs find the folder and download nothing.

After two lines that name the package version and the model, each check prints one
line that starts with PASS or FAIL. The exit code is 1 when one fails.
"""

import json
import sys
import xml.etree.ElementTree as ET
from importlib import metadata
from pathlib import Path

import mujoco_menagerie as mm

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / ".menagerie"
SCENE = ROOT / "scenes" / "desk_v0.xml"
ROBOT = "robotstudio_so101"
ENTRY = "so101"


def link_model(folder: Path) -> Path:
    """Point the scene at a verified cache directory without copying the assets."""
    link = folder.with_name(ROBOT)
    if link.resolve() == folder.resolve():
        return link
    if link.is_junction():
        link.rmdir()
    elif link.is_symlink():
        link.unlink()
    elif link.exists():
        raise FileExistsError(f"Refusing to replace {link}")
    if sys.platform == "win32":
        # Directory junctions work without Developer Mode or administrator rights.
        import _winapi

        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder.name, target_is_directory=True)
    return link


def main() -> int:
    robot = mm.get(ROBOT)
    cache = mm.Cache(dir=MODELS)
    version = metadata.version("mujoco-menagerie")
    print(f"mujoco-menagerie {version}, Menagerie commit {mm.commit()}")
    print(f"{robot.display_name}: licence {robot.license}, oid {robot.oid}")

    was_there = cache.is_cached(robot)
    try:
        folder = robot.path(cache, progress=None)
        if folder != cache.model_path(robot):
            print("FAIL unset MENAGERIE_ROOT to use the project cache")
            return 1
        how = "found" if was_there else "downloaded"
        print(f"PASS {how} {folder.relative_to(ROOT).as_posix()}")
        record = json.loads((folder / ".complete").read_text())
        entry = robot.entry(ENTRY).file
        if record["oid"] != robot.oid or entry not in record["files"]:
            print(f"FAIL unexpected model or missing entry in {folder.name}/.complete")
            return 1
        changed = cache.verify(robot)
        if changed:
            print(f"FAIL missing or changed files: {changed}")
            return 1
        print("PASS files match the digests recorded at download")
        wanted = (link_model(folder) / entry).relative_to(ROOT).as_posix()
    except (mm.MenagerieError, OSError, ValueError, KeyError) as error:
        print(f"FAIL could not prepare {ROBOT}: {error}")
        return 1
    named = ET.parse(SCENE).find("./asset/model").get("file")
    if named != f"../{wanted}" or not (SCENE.parent / named).samefile(folder / entry):
        print(f"FAIL {SCENE.name} should attach ../{wanted}")
        return 1
    print(f"PASS {SCENE.name} attaches {wanted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
