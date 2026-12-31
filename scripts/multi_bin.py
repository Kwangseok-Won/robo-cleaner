"""Choose an open bin from a single image of its rim ID and floor pattern."""

import argparse
import json
from contextlib import nullcontext
from copy import copy
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from uuid import uuid4

import bin_capture
import cv2
import mujoco as mj
import numpy as np
import pick_place as pick
import stack_boxes as stack
from bin_guard import JudgedError, MotionError, StartError
from bin_motion import body_name, plan, trial
from bin_record import BinRecord
from pick_poc import Workspace

TASK = pick.CONFIG["multi_bin"]
FLOOR = pick.CONFIG["bin_floor_height_m"]
RIM = pick.CONFIG["bin_wall_height_m"]
HALF = pick.CONFIG["bin_inside_m"] / 2 + pick.TASK["wall_thickness_m"]
OFFSET = HALF + TASK["tab_m"] / 2
BIN_IDS = (6, 7, 8)


@dataclass(frozen=True)
class Observation:
    spot: np.ndarray
    yaw: float
    bins: dict[int, np.ndarray]
    empty: tuple[int, ...]


def grid(n=TASK["grid_cells"]):
    """Return centers of floor cells relative to the bin and their polarity."""
    cells = np.indices((n, n)).reshape(2, -1).T
    return (cells - (n - 1) / 2) * TASK["cell_m"], cells.sum(axis=1) % 2 == 1


def marker_sheet(path, tag):
    """Desk markers, the marker of the box and one small marker for every rim."""
    rims = dict.fromkeys(BIN_IDS, "BIN RIM")
    pick.sheet(path, tag, stack=True, extra_faces=rims)


def floor_sheet(path):
    """The floor patterns of three bins, A4. The arrow says which side is +x."""
    centers, bright = grid()
    cell = 1000 * TASK["cell_m"]
    half = cell * TASK["grid_cells"] / 2
    corners = 1000 * centers[~bright] * (1, -1) - cell / 2  # y points down in an SVG
    ink = "".join(f"M{x:g} {y:g}h{cell:g}v{cell:g}h-{cell:g}z" for x, y in corners)
    lines = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
            'viewBox="0 0 210 297" font-family="sans-serif">'
        ),
        '<rect width="210" height="297" fill="white"/>',
        '<text x="12" y="14" font-size="5">SO-101  /  BIN FLOORS  /  A4 at 100%</text>',
    ]
    for number, x, y in zip(BIN_IDS, (57, 153, 57), (78, 78, 190), strict=True):
        lines += [
            f'<g transform="translate({x} {y})">',
            (
                f'<text y="{-half - 4:g}" text-anchor="middle" font-size="4">'
                f"BIN {number}   /   {2 * half:g} mm</text>"
            ),
            f'<path d="{ink}"/>',
            (
                f'<rect x="{-half:g}" y="{-half:g}" width="{2 * half:g}" '
                f'height="{2 * half:g}" fill="none" stroke="#aaa" stroke-width="0.15"/>'
            ),
            (
                f'<path d="M-8 {half + 5:g}h14m-3 -2l3 2l-3 2" fill="none" '
                'stroke="black" stroke-width="0.5"/>'
            ),
            f'<text x="9" y="{half + 6.5:g}" font-size="4">+x</text></g>',
        ]
    lines += [
        '<path stroke="black" stroke-width="0.3" d="M25 275h50M25 273v4M75 273v4"/>',
        (
            '<text x="80" y="276" font-size="4">50 mm    /    Check, and mark +x on'
            " the back before cutting</text>"
        ),
        "</svg>",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def decorate(spec, body, tag, number):
    """A rigid exterior tab supports a small tag. The floor has no identity."""
    thickness = TASK["tab_thickness_m"]
    body.add_geom(
        name=f"tab_{number}",
        type=mj.mjtGeom.mjGEOM_BOX,
        pos=[-OFFSET, 0, RIM - thickness / 2],
        size=[TASK["tab_m"] / 2, TASK["tab_m"] / 2, thickness / 2],
        rgba=[0.82, 0.82, 0.85, 1],
    )
    pick.stick(
        spec,
        tag,
        body,
        number,
        [-OFFSET, 0, RIM + pick.PAPER / 2],
        stack=False,
        small=True,
    )
    cells, bright = grid()
    for index, (xy, white) in enumerate(zip(cells, bright, strict=True)):
        value = 0.95 if white else 0.025
        body.add_geom(
            name=f"grid_{number}_{index}",
            type=mj.mjtGeom.mjGEOM_BOX,
            pos=[*xy, FLOOR + pick.PAPER / 2],
            size=[TASK["cell_m"] / 2, TASK["cell_m"] / 2, pick.PAPER / 2],
            contype=0,
            conaffinity=0,
            mass=0,
            rgba=[value, value, value, 1],
        )


def counts(plain):
    """How many bins there may be. The marks of a single one are in pick_place.py."""
    return (1, 2, 3) if plain else (2, 3)


def build(tag, ids, tower, swap, occupied=(), rebuild=None, plain=None):
    """Construct a test fixture. The controller gets a photograph only.

    rebuild() may change the scene before it is compiled.
    plain: the desk with one mark, see plain_desk.py. Without it there are eight.
    """
    if tuple(ids) not in [BIN_IDS[:count] for count in counts(plain)]:
        raise ValueError("Expected bins 6, 7 and optionally 8")
    if not set(occupied) <= set(ids) or len(occupied) != len(set(occupied)):
        raise ValueError("Invalid occupied bins")
    scene = "top_box.xml" if tower else "pick_place.xml"
    spec = pick.load_spec(pick.ROOT / "scenes" / scene)
    layout = dict(zip(ids, TASK["sites_m"][: len(ids)], strict=True))
    if swap:
        layout[6], layout[7] = layout[7], layout[6]
    primary = spec.body("bin")
    primary.pos[:2] = layout[6]
    walls = list(primary.geoms)
    for number, xy in layout.items():
        body = primary
        if number != 6:
            body = spec.worldbody.add_body(name=body_name(number), pos=[*xy, pick.DESK])
            for g in walls:
                body.add_geom(
                    name=body_name(number) + "_floor" if g.name else "",
                    type=g.type,
                    pos=g.pos,
                    size=g.size,
                    rgba=g.rgba,
                )
        if plain is None:
            decorate(spec, body, tag, number)
        if number in occupied:
            name = f"stored_{number}"
            stored = spec.worldbody.add_body(
                name=name, pos=[*xy, pick.DESK + FLOOR + stack.HEIGHT / 2]
            )
            stored.add_freejoint(name=name + "_free")
            prototype = spec.geom("box")
            stored.add_geom(
                name=name,
                type=prototype.type,
                size=prototype.size,
                mass=pick.TASK["box_mass_kg"],
                friction=prototype.friction,
                rgba=prototype.rgba,
            )
    if plain is None:
        for number, xy in zip(pick.DESK_TAGS, pick.TASK["desk_xy_m"], strict=True):
            pick.stick(
                spec,
                tag,
                spec.worldbody,
                number,
                [*xy, pick.DESK + pick.PAPER / 2],
                stack=False,
            )
        pick.stick(
            spec,
            tag,
            spec.body("box"),
            pick.BOX,
            [0, 0, (stack.HEIGHT + pick.PAPER) / 2],
            stack=False,
        )
    else:
        plain.furnish(spec)
    if rebuild is not None:
        rebuild(spec)
    return spec.compile()


def start(model, rested=False):
    """The state in which an episode begins.

    rested: the arm has been holding its posture for a while. With a wrong zero or play
    it does not stand where it was told to. If it only went there now, its first
    readings would give away what a real arm cannot know.
    """
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, model.key("standby").id)
    # MuJoCo fills the memory of a servo that gets its commands late with 0 rad.
    for servo, count in enumerate(model.actuator_history[:, 0]):
        if count:
            held = np.full((count, 1), data.ctrl.copy()[servo])
            mj.mj_initCtrlHistory(model, data, servo, None, held)
    if rested:
        later = copy(data)
        seconds = pick.CONFIG["evaluation"]["rest_s"]
        mj.mj_step(model, later, round(seconds / model.opt.timestep))
        arm = model.jnt_qposadr[model.jnt_type == mj.mjtJoint.mjJNT_HINGE]
        data.qpos[arm] = later.qpos[arm]
    mj.mj_forward(model, data)
    return data


def turned(points, heading):
    """Turn points in the frame of a bin into the axes of the desk."""
    c, s = np.cos(heading), np.sin(heading)
    return points @ np.array([[c, s], [-s, c]])


def floor_visible(gray, camera, center, heading):
    """Every projected patch must show its expected bright or dark cell."""
    cells, bright = grid()
    points = np.column_stack(
        (
            center + turned(cells, heading),
            np.full(len(cells), pick.DESK + FLOOR + pick.PAPER),
        )
    )
    uv = np.rint(pick.in_picture(camera, points))
    r = TASK["sample_radius_px"]
    if (
        not np.isfinite(uv).all()
        or (uv < r).any()
        or (uv >= np.array(gray.shape[::-1]) - r).any()
    ):
        return False
    offsets = np.indices((2 * r + 1, 2 * r + 1)).reshape(2, -1) - r
    x, y = uv.astype(int).T[:, :, None] + offsets[:, None, :]
    samples = gray[y, x]
    return bool(
        (samples[bright] >= TASK["bright_min"]).all()
        and (samples[~bright] <= TASK["dark_max"]).all()
    )


def floor_center(gray, camera, center, heading):
    """Measure the middle again at the 25 inner corners of the floor pattern.

    The rim marker is 30 mm wide and 80 mm away. An error of 1.5 degrees in its heading
    moves the middle by 2 mm. The corners lie around the middle. None if they do not
    form the printed pattern.
    """
    corners, _ = grid(TASK["grid_cells"] - 1)
    height = FLOOR + pick.PAPER
    points = np.column_stack(
        (center + turned(corners, heading), np.full(len(corners), pick.DESK + height))
    )
    start = pick.in_picture(camera, points)[:, None].astype(np.float32)
    window = (TASK["corner_window_px"],) * 2
    stop = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01)
    found = cv2.cornerSubPix(gray, start.copy(), window, (-1, -1), stop)[:, 0]
    seen = pick.on_plane(camera, found.astype(float), pick.DESK + height)[:, :2]
    middle = seen.mean(axis=0)
    printed, measured = corners @ [1, 1j], (seen - middle) @ [1, 1j]
    turn = np.angle(np.vdot(printed, measured))
    if abs(measured - printed * np.exp(1j * turn)).max() > TASK["corner_error_max_m"]:
        return None
    return middle


def too_near(spot, center):
    """Whether the open jaws may touch this bin when they come down for the box."""
    beside = np.maximum(abs(spot - center) - HALF, 0)
    return np.linalg.norm(beside) <= np.linalg.norm(stack.SIZE[:2]) / 2


def sense(image, tag, ids, tower):
    """Use measured marker planes, never the positions used to build the scene."""
    height = stack.HEIGHT * (1 + tower)
    camera, found = pick.calibrate_frame(image, tag, (*ids, pick.BOX), max(height, RIM))
    if set(found) != {*pick.DESK_TAGS, pick.BOX, *ids}:
        raise ValueError("Unexpected marker IDs")
    side = pick.TASK["box_marker_m"]
    spot, yaw = pick.marker_pose(
        camera, found, pick.BOX, height, side, verify_height=True
    )
    centers, headings = {}, {}
    for number in ids:
        rim, heading = pick.marker_pose(camera, found, number, RIM, side)
        if abs(heading) > np.deg2rad(stack.STACK["alignment_max_deg"]):
            raise ValueError("Rim marker is not aligned")
        # The marker is 80 mm from the middle. 3 degrees move the middle by 4 mm.
        centers[number] = rim + turned(np.array([OFFSET, 0]), heading)
        headings[number] = heading
    for a, b in combinations(centers.values(), 2):
        if np.max(abs(a - b)) <= 2 * HALF:
            raise ValueError("Overlapping bins")
    if any(too_near(spot, center) for center in centers.values()):
        raise ValueError("Box too near a bin")
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    empty = []
    for i in ids:
        if not floor_visible(gray, camera, centers[i], headings[i]):
            continue
        middle = floor_center(gray, camera, centers[i], headings[i])
        if middle is not None:
            centers[i] = middle
            empty.append(i)
    return Observation(spot, yaw, centers, tuple(empty))


def save(path, image):
    if not cv2.imwrite(str(path), cv2.cvtColor(image, cv2.COLOR_RGB2BGR)):
        raise OSError(path)


class Episode:
    """Own one run's photos. Readers only need the last complete JSON record."""

    def __init__(self, root):
        self.root = Path(root)
        self.directory = self.root / str(uuid4())
        self.directory.mkdir(parents=True)
        self.started_at = datetime.now(UTC).isoformat()
        self.photos = {"top": None, "settled": None}

        # Keep pre-episode outputs, but never attribute them to a new run.
        legacy = self.root / f"legacy-{self.directory.name}"
        for name in self.photos:
            old = self.root / f"{name}.png"
            if old.is_file() and not old.is_symlink():
                legacy.mkdir(exist_ok=True)
                old.rename(legacy / old.name)

    def capture(self, name, image, sim_time):
        timestamp = datetime.now(UTC).isoformat()
        path = self.directory / f"{name}.png"
        pending = path.with_suffix(".tmp.png")
        save(pending, image)
        pending.replace(path)
        self.photos[name] = {
            "path": path.relative_to(self.root).as_posix(),
            "captured_at": timestamp,
            "sim_time_s": float(sim_time),
        }

    def publish(self, status, *, result=None, reason=None, observations=None):
        if status != "PASS":
            self.photos["settled"] = None
        record = {
            "episode_id": self.directory.name,
            "started_at": self.started_at,
            "finished_at": datetime.now(UTC).isoformat(),
            "status": status,
            "stop_reason": reason,
            "result": result,
            "photos": self.photos,
        }
        if observations is not None:
            record["observations"] = observations
        payload = json.dumps(record, indent=2, allow_nan=False) + "\n"
        # The temporary file belongs to this run, including for concurrent writers.
        pending = self.directory / "pending.json"
        for path in (self.directory / "episode.json", self.root / "latest.json"):
            pending.write_text(payload, encoding="utf-8", newline="\n")
            pending.replace(path)
        return record


def run(
    tag="apriltag",
    count=3,
    tower=False,
    swap=False,
    occupied=(),
    target=None,
    out=None,
    *,
    log=False,
    sample=None,
    change_moves=None,
    record_factory=BinRecord,
    save_artifacts=None,
    arrange=None,
    spoil=None,
    rebuild=None,
    push=None,
    rested=False,
    steer=None,
    room=None,
    plain=None,
):
    """Keep output optional, including for callers that expect an exception.

    rebuild() may change the scene before it is compiled.
    arrange() may move the fixture of the compiled model before the first photograph.
    spoil() may change every photograph from above before the robot sees it.
    push() gets the first moves. What it returns may push the arm after every step.
    rested: see start().
    steer: see trial() in bin_motion.py. room: see plan() in top_box.py.
    plain: see build(). The bins get their numbers from the left then, from 1 on.
    """
    record = Episode(out) if out is not None else None
    trace = record_factory(record, sample=sample) if log else None

    def publish(status, **fields):
        if record is None:
            return
        # The motion verdict survives storage failures, but the run is incomplete.
        ended = trace and (trace.result or trace.stop)
        if save_artifacts and status != "ERROR" and ended:
            try:
                save_artifacts(trace)
            except Exception as exc:
                record.publish("ERROR", reason=str(exc) or type(exc).__name__)
                raise
        record.publish(status, **fields)

    try:
        model, data, result = _execute(
            tag,
            count,
            tower,
            swap,
            occupied,
            target,
            record,
            trace,
            change_moves,
            arrange,
            spoil,
            rebuild,
            push,
            rested,
            steer,
            room,
            plain,
        )
    except (ValueError, RuntimeError) as exc:
        publish("STOP", reason=str(exc))
        raise
    except Exception as exc:
        publish("ERROR", reason=str(exc) or type(exc).__name__)
        raise
    if "unconfirmed" in result:
        publish("ERROR", reason=result["unconfirmed"])
    else:
        publish("PASS", result=result)
    return model, data, result


def _execute(
    tag,
    count,
    tower,
    swap,
    occupied,
    target,
    record,
    trace,
    change_moves,
    arrange=None,
    spoil=None,
    rebuild=None,
    push=None,
    rested=False,
    steer=None,
    room=None,
    plain=None,
):
    """Set up an independent episode. Fixture occupancy is never passed to plan."""
    if count not in counts(plain):
        raise ValueError("Use two or three bins")
    ids = BIN_IDS[:count]
    model = build(tag, ids, tower, swap, occupied, rebuild, plain)
    if arrange is not None:
        arrange(model)
    data = start(model, rested=True) if rested else start(model)
    size = plain.size if plain else (pick.HEIGHT, pick.WIDTH)
    with mj.Renderer(model, *size) as renderer, plain or nullcontext():
        key = (
            trace.episode_id
            if trace
            else record.directory.name
            if record
            else str(uuid4())
        )
        area = Workspace.from_model(model)

        def scan(sequence, name):
            if plain:
                image, joints = plain.photograph(renderer, model, data)
            else:
                image = bin_capture.read(renderer, data, key, sequence)
            if spoil is not None:
                image = spoil(image)
            if record:
                record.capture(name, image, data.time)
            if plain:
                return plain.sense(image, joints, tower)
            return sense(image, tag, ids, tower)

        try:
            observation = scan(1, "top")
            chosen, moves = plan(observation, target, tower, area, room)
        except ValueError as exc:
            reason = str(exc) or type(exc).__name__  # the log needs one
            if trace:
                trace.stop = reason
                trace.emit("SELECT", "stopped", reason)
            raise StartError(reason, key) from exc
        body, judged = chosen, {}
        if plain:  # the robot counts them by itself. The judge knows which one it is
            goal = observation.bins[chosen]
            body = plain.body(model, goal)
            judged = {"body": body}
        if trace:
            trace.selected(observation, chosen, model, data, **judged)

        def replan(attempt):
            # Stay on this clock. Never move on an old observation or after CHECK.
            name = f"rescan_{attempt}"
            photo = None
            try:
                fresh = scan(attempt + 1, name)
                if record:
                    photo = record.photos[name]["path"]
                if attempt >= pick.CONFIG["decision"]["attempts_per_object"]:
                    if trace:
                        trace.reselected(fresh, chosen, photo=photo)
                    return body, ()
                same = plain.again(fresh, goal) if plain else chosen
                number, next_moves = plan(fresh, same, tower, area, room)
            except ValueError as exc:
                if trace:
                    trace.reselected(None, None, reason=str(exc), photo=photo)
                raise
            if trace:
                trace.reselected(fresh, number, photo=photo)
            if change_moves is not None:
                next_moves = change_moves(next_moves)
            return body, next_moves

        if change_moves is not None:
            moves = change_moves(moves)
        shove = None
        if push is not None:
            moves = list(moves)
            shove = push(moves)

        def observe(stage, model, data):
            if trace:
                trace.observe(stage, model, data)
            if shove:
                shove(model, data)

        try:
            result = trial(
                model,
                data,
                moves,
                ids,
                body,
                tower,
                observe=observe,
                replan=replan,
                steer=steer,
            )
        except MotionError as exc:
            if trace:
                decision = trace.finish(model, data, str(exc))
                if not decision or decision["outcome"] != "failure":
                    reason = decision["reason"] if decision else "judge_unavailable"
                    return model, data, {"unconfirmed": reason}
            raise
        if trace:
            decision = trace.finish(model, data)
            if decision and decision["outcome"] == "failure":
                raise JudgedError(decision["reason"])  # ends like any failed move
            if not decision or decision["outcome"] != "success":
                reason = decision["reason"] if decision else "judge_unavailable"
                return model, data, {"unconfirmed": reason}
        result["empty"] = observation.empty
        if plain:
            result["target"] = chosen
        if record:
            renderer.update_scene(data, camera="overview")
            record.capture("settled", renderer.render(), data.time)
    return model, data, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bins", type=int, choices=(2, 3), default=3)
    parser.add_argument(
        "--occupied",
        type=int,
        nargs="+",
        choices=BIN_IDS,
        default=(),
        help="Put an unmarked box in each of these bins before taking the photo",
    )
    parser.add_argument(
        "--target",
        type=int,
        choices=BIN_IDS,
        help="Require this bin instead of choosing the nearest reachable empty bin",
    )
    parser.add_argument("--tower", action="store_true", help="Pick only the upper box")
    parser.add_argument("--swap", action="store_true", help="Exchange bins 6 and 7")
    parser.add_argument("--tag", choices=pick.TAGS, default="apriltag")
    parser.add_argument(
        "--out", type=Path, help="Save episode photos, episode.json and latest.json"
    )
    parser.add_argument(
        "--sheet", type=Path, help="Write the markers as A4 SVG instead of running"
    )
    parser.add_argument(
        "--floor-sheet", type=Path, help="Write the floor patterns as A4 SVG"
    )
    args = parser.parse_args()
    if sheets := [path for path in (args.sheet, args.floor_sheet) if path]:
        own = []
        try:
            for path in sheets:
                if path.suffix.lower() != ".svg":
                    raise ValueError(f"{path} does not end in .svg")
                path.touch(exist_ok=False)  # so that no other run takes the same name
                own.append(path)
            if args.sheet:
                marker_sheet(args.sheet, args.tag)
            if args.floor_sheet:
                floor_sheet(args.floor_sheet)
        except (OSError, ValueError) as exc:
            for path in own:  # half a sheet is of no use, and its name is free again
                path.unlink()
            parser.error(str(exc))
        return
    try:
        _, _, r = run(
            args.tag,
            args.bins,
            args.tower,
            args.swap,
            args.occupied,
            args.target,
            args.out,
            log=True,
        )
    except (ValueError, RuntimeError) as exc:
        parser.exit(1, f"STOP: {exc}\n")
    except (OSError, cv2.error, mj.FatalError) as exc:
        parser.exit(2, f"ERROR: {exc}\n")
    if "unconfirmed" in r:
        parser.exit(2, f"ERROR: {r['unconfirmed']}\n")
    print(f"Visible empty bins: {r['empty']}")
    print(
        f"PASS bin {r['target']} in {r['time_s']:.2f}s, "
        f"center error {r['max_error_mm']:.2f} mm, clearance {r['min_gap_mm']:.2f} mm"
    )


if __name__ == "__main__":
    main()
