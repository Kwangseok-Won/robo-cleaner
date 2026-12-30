"""A recorded episode as one page: scripts/draw_episode.py, seen in a browser."""

import base64
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tomllib
from compression import zstd

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run
from robo_cleaner.config import ROOT

playwright = pytest.importorskip("playwright.sync_api")
SCRIPT = ROOT / "scripts/draw_episode.py"
CODE = SCRIPT.read_text(encoding="utf-8")
# The picture follows the time bar some frames later, however long each of them takes.
FRAMES = """count => new Promise(done => {
  const next = () => count-- ? requestAnimationFrame(next) : done();
  next();
})"""
needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


def test_nobody_else_can_open_the_page_while_it_is_made():
    """viser opens a server for that. Without a host, the whole network may come."""
    assert re.findall(r"ViserServer\((.*?)\)", CODE) == ['host="127.0.0.1", port=0']


def test_the_script_has_the_mujoco_that_records():
    """Another version may not read the model, and the two lists are apart."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    (wanted,) = re.findall(r"mujoco==[\d.]+", str(project["project"]["dependencies"]))
    assert f'"{wanted}"' in CODE


@pytest.fixture
def draw(tmp_path, needs):
    """Run the script in tmp_path. It loads nothing from the internet here."""
    uv = shutil.which("uv")

    def start(*options):
        return subprocess.run(
            [uv, "run", "--offline", "--quiet", SCRIPT, *options],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )

    if not uv or start("--help").returncode:
        needs("uv run scripts/draw_episode.py --help, once with the internet")
    return start


def test_an_episode_without_poses_is_told(draw, tmp_path):
    """A robot that finds every bin full does not move, so it leaves no poses."""
    done = draw()
    assert (done.returncode, done.stdout) == (2, "")
    assert "no poses in results" in done.stderr and "--record" in done.stderr
    stopped = tmp_path / "results/runs/stopped"
    stopped.mkdir(parents=True)
    done = draw(stopped)
    assert (done.returncode, done.stdout) == (2, "")
    assert "stopped. Record a run with --record" in done.stderr


def save_model(folder, start=0):
    """A ball that can move freely, with another one in it that can only turn."""
    model = mj.MjModel.from_xml_string(
        f"""<mujoco><option timestep="0.005"/><worldbody>
              <body><freejoint/><geom size=".02"/>
                <body><joint type="ball"/><geom size=".01"/></body>
              </body>
            </worldbody><keyframe>
              <key name="standby" qpos="{start} 0 0 1 0 0 0 1 0 0 0"/>
            </keyframe></mujoco>"""
    )
    mj.mj_saveModel(model, str(folder / "model.mjb"))


@pytest.fixture
def small(tmp_path):
    """An episode without a robot, so it is drawn quickly: a ball rises for 40 ms."""
    folder = tmp_path / "results/runs/small"
    folder.mkdir(parents=True)
    save_model(folder)
    turned = [1, 0, 0, 0] * 2
    poses = [
        {"t": i / 200, "stage": "lift", "qpos": [0, 0, i / 1000, *turned]}
        for i in range(9)
    ]
    write_poses(folder, map(json.dumps, poses))
    result = {"episode_id": "a", "seed": 1, "elapsed_s": 0.04}
    result |= {"outcome": "failure", "reason": "Lost grip"}
    write_result(folder, result)
    (folder / "episode.json").write_text('{"episode_id": "a"}', encoding="utf-8")
    (folder / "top.png").write_bytes(b"a photograph")
    return folder


def write_result(folder, result):
    (folder / "summary.json").write_text(json.dumps(result), encoding="utf-8")


def read_result(folder):
    return json.loads((folder / "summary.json").read_text(encoding="utf-8"))


def write_poses(folder, lines):
    text = "".join(f"{line}\n" for line in lines)
    (folder / "frames.jsonl").write_text(text, encoding="utf-8")


def test_the_page_never_takes_the_place_of_the_episode(draw, small, tmp_path):
    """Nobody can make the poses again. A link to them is just as dangerous."""
    before = {path: path.read_bytes() for path in small.iterdir()}
    (tmp_path / "link.html").symlink_to(small / "frames.jsonl")
    os.link(small / "model.mjb", tmp_path / "other.html")
    for out in (*before, "link.html", "other.html"):
        done = draw(small, "--out", out)
        assert (done.returncode, done.stdout) == (2, ""), out
        assert "would take the place of a part of the episode" in done.stderr
    assert {path: path.read_bytes() for path in small.iterdir()} == before
    (small / "old.png").symlink_to(tmp_path / "gone.png")  # that is no part of it
    for _ in range(2):  # a page may take the place of an older one
        assert draw(small).returncode == 0
    page = (small / "episode.html").read_text(encoding="utf-8")
    assert "<title>1 failure: Lost grip</title>" in page


THIRD = "[0, 0, 0.002, 1, 0, 0, 0, 1, 0, 0, 0]"  # the pose at 0.01 s
DAMAGE = {  # what happened to the poses, and what the script says
    "the last one is lost": (
        lambda lines: lines[:-1],
        "the poses end at 0.035 s, and not at 0.04 s",
    ),
    "one in the middle is lost": (
        lambda lines: lines[:3] + lines[4:],
        "the pose at 0.015 s is missing",
    ),
    "one has too few numbers": (  # NumPy would give them to every joint
        lambda lines: [line.replace(THIRD, "[0]") for line in lines],
        "the pose at 0.01 s does not fit the model",
    ),
    "one has too many": (
        lambda lines: [line.replace(THIRD, f"{THIRD[:-1]}, 0]") for line in lines],
        "the pose at 0.01 s does not fit the model",
    ),
    "one is no number": (
        lambda lines: [line.replace("0.002", "NaN") for line in lines],
        "the pose at 0.01 s does not fit the model",
    ),
    "a time is no number": (  # every comparison with it is false
        lambda lines: [line.replace('"t": 0.01,', '"t": NaN,') for line in lines],
        "the pose at 0.010 s is missing",
    ),
    "a free body has no direction": (
        lambda lines: [
            line.replace(THIRD, "[0, 0, 0.002, 0, 0, 0, 0, 1, 0, 0, 0]")
            for line in lines
        ],
        "the pose at 0.01 s does not fit the model",
    ),
    "a ball joint has no direction": (
        lambda lines: [
            line.replace(THIRD, "[0, 0, 0.002, 1, 0, 0, 0, 0, 0, 0, 0]")
            for line in lines
        ],
        "the pose at 0.01 s does not fit the model",
    ),
    "a line broke off": (
        lambda lines: [*lines[:-1], lines[-1][:20]],
        "cannot be drawn",
    ),
}


@pytest.mark.parametrize("name", DAMAGE)
def test_a_damaged_episode_is_not_drawn(draw, small, name):
    """It would show the reason of the failure beside a pose of another moment."""
    damage, why = DAMAGE[name]
    lines = (small / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    damaged = damage(list(lines))
    assert damaged != lines
    write_poses(small, damaged)
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert "small cannot be drawn: " in done.stderr and why in done.stderr
    assert "Traceback" not in done.stderr and not (small / "episode.html").exists()


def of_another_result(folder):
    write_result(folder, read_result(folder) | {"episode_id": "b", "seed": 2})


def of_another_model(folder):
    save_model(folder, start=0.001)


def of_no_end(folder):
    write_result(folder, read_result(folder) | {"elapsed_s": float("nan")})


@pytest.mark.parametrize(
    ("mix_up", "why"),
    [
        (of_another_result, "summary.json belongs to b"),
        (of_another_model, "the poses do not begin where the model does"),
        (of_no_end, "the poses end at 0.04 s, and not at nan s"),
    ],
)
def test_files_of_two_episodes_are_not_drawn_together(draw, small, mix_up, why):
    """Many episodes take equally long, so the number of poses does not tell it."""
    mix_up(small)
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert why in done.stderr and "Traceback" not in done.stderr


def test_a_model_that_broke_off_is_told(draw, small):
    whole = (small / "model.mjb").read_bytes()
    (small / "model.mjb").write_bytes(whole[: len(whole) // 2])
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert "small cannot be drawn: " in done.stderr and "Traceback" not in done.stderr


def test_the_newest_whole_episode_is_drawn(draw, small):
    """One that still runs has not left everything yet. Who asks for it is told so."""
    names = ("older", "empty", "unfinished")
    older, empty, unfinished = folders = [small.with_name(name) for name in names]
    for folder in folders:
        shutil.copytree(small, folder)
    write_poses(empty, [])
    (unfinished / "summary.json").unlink()
    for age, folder in enumerate((unfinished, empty, small, older)):
        os.utime(folder / "frames.jsonl", (1000 - age, 1000 - age))
    done = draw()
    assert done.stdout.startswith("results/runs/small/episode.html ("), done.stderr
    done = draw(empty)
    assert done.returncode == 2 and "no poses in" in done.stderr
    done = draw(unfinished)
    assert done.returncode == 2 and "has no summary.json" in done.stderr


def places(name):
    """Numbers that the script keeps under this name, without the unit behind them."""
    (values,) = re.findall(rf"^{name} = (.*?)  #", CODE, re.MULTILINE)
    return [float(value) for value in re.findall(r"[\d.]+", values)]


def project(points, width, height):
    """Pixels of points in metres, by the camera that the script asks for.

    Whole numbers are the centres of the pixels, as in find_markers().
    """
    *camera, angle = places("LOOK_AT, EYE, FOV")
    look_at, eye = np.reshape(camera, (2, 3))
    ahead = (look_at - eye) / np.linalg.norm(look_at - eye)
    right = np.cross(ahead, [0, 0, 1])
    right /= np.linalg.norm(right)
    x, y, z = np.array([right, np.cross(ahead, right), ahead]) @ (points - eye).T
    focal = height / 2 / np.tan(np.deg2rad(angle) / 2)
    pixels = [width / 2 + focal * x / z, height / 2 + focal * y / z]
    return np.column_stack(pixels) - 0.5


def film(path):
    """When the page has a pose, and what stands above the arm from when on.

    viser keeps all messages with their times in the page, as MessagePack.
    """
    page = path.read_text(encoding="utf-8")
    (packed,) = re.findall(r'__VISER_EMBED_DATA__="([^"]+)"', page)
    messages = zstd.decompress(base64.b64decode(packed)[8:])  # behind their length
    at = rb"\x92\xcb(.{8})[\x80-\x8f]\xa4name"
    words = rb"\xa6/stage\xa7updates\x81\xa4text[\xa0-\xbf](.*?)\xa5owner"

    def seconds(number):
        return round(struct.unpack(">d", number)[0], 6)

    times = {seconds(number) for number in re.findall(at, messages, re.DOTALL)}
    told = re.findall(at + words, messages, re.DOTALL)
    return sorted(times), [(seconds(number), text.decode()) for number, text in told]


class Shown:
    """A page of the script in the browser."""

    def __init__(self, page, path):
        self.page, self.asked = page, []
        page.on("request", lambda request: self.asked.append(request.url))
        page.set_viewport_size({"width": 1280, "height": 840})
        # viser draws a coarser picture on a slow computer, except with this setting.
        page.goto(f"{path.as_uri()}?fixedDpr=1")
        self.canvas = page.locator("canvas[data-engine]")
        expect = playwright.expect(self.canvas)
        expect.to_have_css("opacity", "1", timeout=60_000)  # it fades in
        page.keyboard.press("Space")
        self.size = [self.canvas.bounding_box()[side] for side in ("width", "height")]

    def end(self):
        """How many seconds the time bar has."""
        bar = self.page.locator("[role=slider]")
        return float(bar.get_attribute("aria-valuemax"))

    def at(self, seconds):
        """The picture at this time."""
        clock = self.page.get_by_role("textbox").first
        clock.fill(f"{seconds:g}")
        clock.press("Enter")
        self.page.evaluate(FRAMES, 10)
        shot = np.frombuffer(self.canvas.screenshot(), np.uint8)
        return cv2.cvtColor(cv2.imdecode(shot, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)

    def label(self, picture):
        """How wide the words above the arm are, in pixels."""
        ((x, y),) = project(np.array([places("LABEL")]), *self.size)
        x, y = round(x), round(y)
        dark = picture[y - 24 : y, x - 200 : x + 200].max(axis=2) < 90
        return np.ptp(np.flatnonzero(dark.any(axis=0)))


@needs_camera
def test_the_page_shows_the_episode_as_it_was(draw, tmp_path, monkeypatch, page):
    """An episode that failed, because every joint of the arm has a wrong zero."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import find_blocks as blocks
    import pick_place as pick
    from pick_poc import JAWS

    monkeypatch.chdir(tmp_path)
    result = run.main(201, record=True, condition="layout", error=("zero", 1.5))
    assert result["outcome"] == "failure"
    folder = tmp_path / run.RUNS / result["episode_id"]
    poses = (folder / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    done = draw()
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(f"results/runs/{folder.name}/episode.html (")

    # One pose for every 20 ms and the last one. Each has the name of its stage.
    frames = list(map(json.loads, poses))
    kept, begun = [*frames[:-1:4], frames[-1]], {}
    for frame in kept:
        begun.setdefault(frame["stage"], frame["t"])
    *before, (stage, at) = begun.items()
    times, told = film(folder / "episode.html")
    assert times == [frame["t"] for frame in kept]
    assert told == [
        *((start, name) for name, start in before),
        (at, f"{stage}: {result['reason']}"),
    ]

    shown = Shown(page, folder / "episode.html")
    assert page.title() == f"201 failure: {result['reason']}"
    # The last pose stays for two seconds, or nobody would see it.
    assert shown.end() == pytest.approx(result["elapsed_s"] + 2)
    model = mj.MjModel.from_binary_path(str(folder / "model.mjb"))
    data, box, wide = mj.MjData(model), [], []

    def pose(line):
        data.qpos[:] = json.loads(line)["qpos"]
        mj.mj_forward(model, data)
        # The arm is yellow. This is a point in one of its jaws.
        first = model.body("moving_jaw_so101_v1").geomadr[0]
        return project(data.geom(first).xpos[None], *shown.size).round().astype(int)[0]

    def is_yellow(picture, x, y):
        near = picture[y - 2 : y + 3, x - 2 : x + 3].astype(int)
        return np.median(near[..., 0] - near[..., 2]) > 60

    jaw = pose(poses[-1])
    for seconds, line in ((0, poses[0]), (result["elapsed_s"], poses[-1])):
        now, picture = pose(line), shown.at(seconds)
        assert is_yellow(picture, *now)
        assert is_yellow(picture, *jaw) == (seconds > 0)
        found = blocks.find_small_markers(picture, pick.TAGS["apriltag"], range(1, 9))
        assert found.keys() >= {1, 2, 3, 5, 7, 8}
        for number, corners in found.items():
            paper = data.geom(f"marker_{number}")
            small = number not in pick.DESK_TAGS  # on the box and beside the bins
            half = pick.sizes(pick.BOX if small else number)[0] / 2
            square = half * np.array([[-1, 1, 0], [1, 1, 0], [1, -1, 0], [-1, -1, 0]])
            square = paper.xpos + square @ paper.xmat.reshape(3, 3).T
            wanted = project(square, *shown.size)
            np.testing.assert_allclose(corners, wanted, atol=2, err_msg=str(number))
        box.append(found[5])
        wide.append(shown.label(picture))
    assert np.abs(box[1] - box[0]).max() > 5  # the jaw has pushed it
    assert wide[1] > 2 * wide[0] > 0  # "standby", and at the end the reason as well

    # The points where the jaws touch the box, on request. And a reason is no HTML.
    # A thick marker would hide its picture if that were as high as its middle.
    write_result(folder, read_result(folder) | {"reason": "a</title>&amp;"})
    model.geom("marker_1").size[2] = 0.001
    mj.mj_saveModel(model, str(folder / "model.mjb"))
    done = draw(folder, "--contacts", "--out", "contacts.html")
    assert done.stdout.startswith("contacts.html ("), done.stderr
    dotted = Shown(page, tmp_path / "contacts.html")
    assert page.title() == "201 failure: a</title>&amp;"
    now = dotted.at(seconds)
    assert 1 in blocks.find_small_markers(now, pick.TAGS["apriltag"], range(1, 9))
    changed = np.abs(now - picture.astype(int))
    touched = [
        contact.pos.copy()
        for contact in data.contact
        if {model.body(model.geom_bodyid[geom]).name for geom in contact.geom} & JAWS
    ]
    assert touched
    for x, y in project(np.array(touched), *shown.size).round().astype(int):
        assert changed[y - 3 : y + 4, x - 3 : x + 4].max() > 40
    asked = shown.asked + dotted.asked
    assert all(re.match(r"(file|data|blob):", address) for address in asked)
