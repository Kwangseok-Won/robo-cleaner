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
    - the arm model files against the digest of the folder in MuJoCo Menagerie
    - the options, joint ranges, actuator gains and force limits against so101.xml
    - the two calibration bins and their floor geoms
    - overlap and bounce: from the state the scene file describes and from every
      keyframe, one second of simulated time. A block that moves more than 1 mm or
      a contact other than a block on the desk fails.

src/robo_cleaner/io/sim.py puts the arm of models/ into the scene. Loading prints one
warning about an empty prefix on the error stream. It concerns saving the model to a
file, which this project does not do.
"""

import hashlib
import sys
from pathlib import Path

import mujoco
import numpy as np

from robo_cleaner.io.sim import ARM, SCENE, load_model

# SHA-256 over the name and the bytes of every file in models/robotstudio_so101, as
# commit 79a68d43 of MuJoCo Menagerie has them.
ARM_DIGEST = "8f00b2c907770e62dae57aa27b80338de4f8de1367880babc81be74b3ae184e0"

ARM_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
GRIPPER_JOINT = "gripper"
GRIPPER_SITE = "gripperframe"

EXPECTED_BLOCKS = {
    "block_long_0",
    "block_long_1",
    "block_tall_0",
    "block_tall_1",
    "block_square_0",
}
EXPECTED_CAMERAS = {"top", "overview", "wrist_cam"}
EXPECTED_KEYFRAMES = {"ready", "standby"}
BLOCK_MASS_KG = 0.1
EXPECTED_ACTUATORS = 6
SETTLE_S = 1.0
MAX_DRIFT_M = 0.001
BIN_INNER_HALF_M = 0.055
EXPECTED_BINS = ("bin_right", "bin_left")
OPTION_FIELDS = (
    "timestep",
    "integrator",
    "cone",
    "impratio",
    "iterations",
    "ls_iterations",
)

Result = tuple[bool, str]


def check_arm_files(folder: Path) -> Result:
    """The folder of the arm model must be the one of Menagerie, unchanged."""
    names = sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file()
    )
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode() + b"\0" + (folder / name).read_bytes())
    found = digest.hexdigest()
    same = found == ARM_DIGEST
    verdict = "as in Menagerie" if same else f"NOT as in Menagerie, digest {found}"
    return same, f"arm model {folder.name}: {len(names)} files {verdict}"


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
    # Check the two fixture bins and any additional bins in a custom scene.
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


def contact_pairs(data: mujoco.MjData) -> set[tuple[int, int]]:
    """Return the IDs of the two geoms of every contact there is now."""
    return {(contact.geom1, contact.geom2) for contact in data.contact[: data.ncon]}


def block_on_desk(
    model: mujoco.MjModel, pair: tuple[int, int], desk: int
) -> str | None:
    """Name the block of the one kind of contact the scene expects: a block on the desk.

    None for every other contact. The ID of the desk geom decides. A body may be called
    desk too, and a name would take everything on that body for the desk top.
    """
    if desk not in pair:
        return None
    other = next(geom for geom in pair if geom != desk)
    body = model.body(model.geom_bodyid[other]).name
    return body if body.startswith("block_") else None


def pair_names(
    model: mujoco.MjModel, pair: tuple[int, int], desk: int
) -> tuple[str, ...]:
    """Name both sides by their body for the report. Only the desk top is "desk"."""
    names = []
    for geom in pair:
        name = model.body(model.geom_bodyid[geom]).name
        if geom == desk:
            name = "desk"
        elif name == "desk":
            name = "body desk"
        names.append(name)
    return tuple(sorted(names))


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
    contacts = contact_pairs(data)
    for _ in range(round(SETTLE_S / model.opt.timestep)):
        mujoco.mj_step(model, data)
        # Refresh derived positions and contacts for the just-completed step.
        mujoco.mj_forward(model, data)
        moves = np.linalg.norm(data.xpos[block_ids] - start, axis=1)
        drift_mm = max(drift_mm, float(moves.max()) * 1000)
        frame_move = np.linalg.norm(data.site(GRIPPER_SITE).xpos - frame_start)
        frame_mm = max(frame_mm, float(frame_move) * 1000)
        contacts.update(contact_pairs(data))

    resting = {block_on_desk(model, pair, desk) for pair in contact_pairs(data)}
    resting.discard(None)
    other = {
        pair_names(model, pair, desk)
        for pair in contacts
        if block_on_desk(model, pair, desk) is None
    }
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
        (
            not other,
            f"{name}: contacts other than block on desk: {sorted(other) or 'none'}",
        ),
        (
            lowest > model.geom_pos[desk, 2] + model.geom_size[desk, 2],
            f"{name}: lowest block centre at z = {lowest:.3f} m",
        ),
    ]


def main() -> int:
    scene = Path(sys.argv[1]) if len(sys.argv) > 1 else SCENE
    # A syntax error in the scene file stops here with a message.
    model = load_model(scene)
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
        check_arm_files(ARM.parent),
        *check_arm_copy(model, mujoco.MjModel.from_xml_path(str(ARM))),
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
