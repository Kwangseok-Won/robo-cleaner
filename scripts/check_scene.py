"""Check scene v0 against the scene table in docs/scene.md.

Edit it together with docs/scene.md.

Usage (from the repository root):
    uv run python scripts/check_scene.py
    uv run python scripts/check_scene.py scenes/desk_v0.xml

The first printed line is the pair the scene table expects: the number of blocks
and their total mass in kg ("5 0.5"). The lines after it start with PASS or FAIL,
and the last line names the MuJoCo version and the scene file. The exit code is 1
when a line fails.

After the two numbers it checks
    - the names and the numbers of the arm joints, actuators, sites, cameras and
      keyframes
    - the arm model files against the digests recorded when they were fetched
    - the options, joint ranges, actuator gains and force limits against so101.xml
    - the two bins of the tidying rule and their floor geoms
    - overlap and bounce: from the state the scene file describes and from every
      keyframe, one second of simulated time. A block that moves more than 1 mm or
      a contact other than a block on the desk fails.

The scene reads the arm from the folder .menagerie/. When that folder is missing,
the script prints a FAIL line and the command that fills the folder
(scripts/fetch_model.py), and stops.
Loading prints one warning about an empty prefix on the error stream. It concerns
saving the model to a file, which this project does not do.
"""

import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import mujoco_menagerie as mm
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCENE = ROOT / "scenes" / "desk_v0.xml"

ARM_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
GRIPPER_JOINT = "gripper"
GRIPPER_SITE = "gripperframe"

EXPECTED_BLOCKS = {
    "block_red_0",
    "block_red_1",
    "block_green_0",
    "block_green_1",
    "block_blue_0",
}
EXPECTED_CAMERAS = {"top", "overview", "wrist_cam"}
EXPECTED_KEYFRAMES = {"ready", "standby"}
BLOCK_MASS_KG = 0.1
EXPECTED_ACTUATORS = 6
SETTLE_S = 1.0
MAX_DRIFT_M = 0.001
DESK_TOP_Z = 0.40
BIN_INNER_HALF_M = 0.055
EXPECTED_BINS = ("bin_red", "bin_green")  # the bins the tidying rule of R-01 names
OPTION_FIELDS = (
    "timestep",
    "integrator",
    "cone",
    "impratio",
    "iterations",
    "ls_iterations",
)

Result = tuple[bool, str]


def arm_file(scene: Path) -> Path:
    """The arm model file that the scene attaches (asset/model in the scene file)."""
    element = ET.parse(scene).getroot().find("./asset/model")
    return (scene.parent / element.get("file")).resolve()


def check_arm_files(folder: Path) -> Result:
    """Compare the arm model files with the digests recorded when they were fetched."""
    record = json.loads((folder / ".complete").read_text())
    if record["oid"] != mm.get("robotstudio_so101").oid:
        return False, "unexpected SO-101 version, run scripts/fetch_model.py again"
    changed = [
        name
        for name, digest in record["files"].items()
        if not (folder / name).is_file()
        or hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest
    ]
    text = f"arm model {folder.name}: {len(record['files'])} files match their digests"
    return (not changed, text if not changed else f"{text}: NOT {changed}")


def check_arm_copy(model: mujoco.MjModel, alone: mujoco.MjModel) -> list[Result]:
    """The arm inside the scene must be the arm of so101.xml, options included."""
    options = all(
        getattr(model.opt, name) == getattr(alone.opt, name) for name in OPTION_FIELDS
    )
    names = [*ARM_JOINTS, GRIPPER_JOINT]
    same = all(
        np.array_equal(model.joint(name).range, alone.joint(name).range)
        and np.array_equal(model.actuator(name).gainprm, alone.actuator(name).gainprm)
        and np.array_equal(model.actuator(name).biasprm, alone.actuator(name).biasprm)
        and np.array_equal(
            model.actuator(name).forcerange, alone.actuator(name).forcerange
        )
        for name in names
    )
    step = model.opt.timestep
    return [
        (options, f"options equal those of so101.xml (timestep {step} s)"),
        (same, "joint ranges, actuator gains and force limits equal so101.xml"),
    ]


def block_names(model: mujoco.MjModel) -> list[str]:
    """Names of the block bodies: every body whose name starts with block_."""
    names = [model.body(i).name for i in range(model.nbody)]
    return [name for name in names if name.startswith("block_")]


def check_bins(model: mujoco.MjModel) -> list[Result]:
    """Every bin must be there under its name, with its floor geom inside."""
    bodies = [model.body(i).name for i in range(model.nbody)]
    geoms = [model.geom(i).name for i in range(model.ngeom)]
    found = [name for name in bodies if name.startswith("bin_")]
    side = 2 * BIN_INNER_HALF_M
    results = []
    # The bins the tidying rule names must exist. A bin of another name is checked too.
    for name in [*EXPECTED_BINS, *(n for n in found if n not in EXPECTED_BINS)]:
        if name not in bodies:
            results.append((False, f"{name}: no body of this name in the scene"))
            continue
        floor = f"{name}_floor"
        inside = floor in geoms and np.allclose(
            model.geom(floor).size[:2], BIN_INNER_HALF_M
        )
        text = f"floor geom {floor} of {side} x {side} m"
        results.append((inside, f"{name}: {text}" if inside else f"{name}: no {text}"))
    return results


def contact_pairs(
    model: mujoco.MjModel, data: mujoco.MjData, desk: int
) -> set[tuple[str, str]]:
    """Return a set of sorted body-name pairs currently in contact.

    Label the desk geom separately from the other geoms in the world body.
    """
    pairs = set()
    for contact in data.contact[: data.ncon]:
        names = [
            "desk" if geom == desk else model.body(model.geom_bodyid[geom]).name
            for geom in (contact.geom1, contact.geom2)
        ]
        pairs.add(tuple(sorted(names)))
    return pairs


def is_block_on_desk(pair: tuple[str, str]) -> bool:
    """True for the one kind of contact the scene expects: a block on the desk."""
    return pair[1] == "desk" and pair[0].startswith("block_")


def check_state(
    model: mujoco.MjModel, key: int | None, blocks: list[str], desk: int
) -> list[Result]:
    """Start from one state, run SETTLE_S of simulated time, look at the result.

    With a key the start is that keyframe. With key None the start is the state the
    body elements describe: every arm joint at 0 (the arm reaches forward at elbow
    height), blocks where their pos attributes put them.
    """
    data = mujoco.MjData(model)
    if key is None:
        name = "as written"
        mujoco.mj_resetData(model, data)
    else:
        name = model.key(key).name
        mujoco.mj_resetDataKeyframe(model, data, key)
    mujoco.mj_forward(model, data)

    block_ids = [model.body(block).id for block in blocks]
    start = data.xpos[block_ids].copy()
    gaps = np.linalg.norm(start - model.body_pos[block_ids], axis=1)
    gap_mm = float(gaps.max()) * 1000
    frame_start = data.site(GRIPPER_SITE).xpos.copy()
    drift_mm = frame_mm = 0.0
    contacts = contact_pairs(model, data, desk)
    for _ in range(round(SETTLE_S / model.opt.timestep)):
        mujoco.mj_step(model, data)
        # Refresh derived positions and contacts for the just-completed step.
        mujoco.mj_forward(model, data)
        moves = np.linalg.norm(data.xpos[block_ids] - start, axis=1)
        drift_mm = max(drift_mm, float(moves.max()) * 1000)
        frame_move = np.linalg.norm(data.site(GRIPPER_SITE).xpos - frame_start)
        frame_mm = max(frame_mm, float(frame_move) * 1000)
        contacts.update(contact_pairs(model, data, desk))

    pairs = contact_pairs(model, data, desk)
    resting = {pair[0] for pair in pairs if is_block_on_desk(pair)}
    other = sorted(pair for pair in contacts if not is_block_on_desk(pair))
    lowest = min(float(data.body(block).xpos[2]) for block in blocks)
    frame = "({:.3f}, {:.3f}, {:.3f})".format(*frame_start)
    limit_mm = MAX_DRIFT_M * 1000

    return [
        (gap_mm <= 1e-6, f"{name}: blocks start where the body elements put them"),
        (resting == set(blocks), f"{name}: {len(resting)} blocks rest on the desk"),
        (drift_mm <= limit_mm, f"{name}: blocks moved at most {drift_mm:.3f} mm"),
        (
            frame_mm <= limit_mm,
            f"{name}: gripper frame {frame} m moved {frame_mm:.3f} mm",
        ),
        (not other, f"{name}: contacts other than block on desk: {other or 'none'}"),
        (lowest > DESK_TOP_Z, f"{name}: lowest block centre at z = {lowest:.3f} m"),
    ]


def main() -> int:
    scene = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SCENE
    arm_xml = arm_file(scene)
    if not (arm_xml.parent / ".complete").is_file():
        print(f"FAIL arm model folder {arm_xml.parent.name} is missing or incomplete:")
        print(
            "     run  uv run python scripts/fetch_model.py  (needs the network once)"
        )
        return 1
    # A syntax error in the scene file stops here with a message.
    model = mujoco.MjModel.from_xml_path(str(scene))
    blocks = block_names(model)
    masses = [float(model.body(block).mass[0]) for block in blocks]
    print(len(blocks), round(sum(masses), 3))

    joints = [model.joint(i).name for i in range(model.njnt)]
    cameras = [model.camera(i).name for i in range(model.ncam)]
    sites = [model.site(i).name for i in range(model.nsite)]
    keyframes = [model.key(i).name for i in range(model.nkey)]
    actuators = model.nu
    mass_ok = bool(masses) and np.allclose(masses, BLOCK_MASS_KG, rtol=0, atol=1e-6)
    arm_ok = all(name in joints for name in ARM_JOINTS)
    results: list[Result] = [
        (set(blocks) == EXPECTED_BLOCKS, f"blocks {blocks}"),
        (mass_ok, f"block masses {masses} kg, expected {BLOCK_MASS_KG} kg each"),
        (arm_ok, f"arm joints {list(ARM_JOINTS)}"),
        (GRIPPER_JOINT in joints, f"gripper joint {GRIPPER_JOINT}"),
        (actuators == EXPECTED_ACTUATORS, f"{actuators} actuators"),
        (GRIPPER_SITE in sites, f"sites {sites}"),
        (EXPECTED_CAMERAS.issubset(cameras), f"cameras {cameras}"),
        (EXPECTED_KEYFRAMES.issubset(keyframes), f"keyframes {keyframes}"),
        check_arm_files(arm_xml.parent),
        *check_arm_copy(model, mujoco.MjModel.from_xml_path(str(arm_xml))),
        *check_bins(model),
    ]
    desk = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "desk")
    if desk < 0:
        results.append((False, "missing geom named 'desk', skipping settling checks"))
    elif blocks:
        for key in [None, *range(model.nkey)]:
            results.extend(check_state(model, key, blocks, desk))

    for passed, text in results:
        print("PASS" if passed else "FAIL", text)
    print(f"MuJoCo {mujoco.__version__}, scene {scene.name}")
    return 0 if all(passed for passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
