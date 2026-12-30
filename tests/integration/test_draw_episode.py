"""A recorded episode as one page: scripts/draw_episode.py, seen in a browser."""

import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tomllib
from compression import zstd
from functools import partial
from pathlib import Path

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
# Python starts with this when it is called sitecustomize.py. It takes every part of an
# episode away as soon as all of them were opened and the script itself goes on.
GONE = """import os
import sys
from pathlib import Path

NAMES = {"frames.jsonl", "model.mjb", "summary.json", "recording.json"}
opened = {}


def watch(event, details):
    if event == "open" and isinstance(details[0], (str, os.PathLike)):
        path = Path(details[0])
        if path.name in NAMES:
            opened[path.name] = path
            if NAMES == opened.keys():
                NAMES.clear()
                sys.setprofile(remove)


def remove(frame, event, detail):
    if frame.f_code.co_filename.endswith("draw_episode.py"):
        sys.setprofile(None)
        for path in opened.values():
            path.unlink()


sys.addaudithook(watch)
"""
# The same, for what another program does just before the script opens a file or gives
# the page its name.
MEANWHILE = """import os
import sys
from pathlib import Path


def watch(event, details):
    if event in {when} and str(details[0]).endswith("{name}"):
        if place := os.environ.pop("PLACE", ""):
            {what}


sys.addaudithook(watch)
"""
# Somebody tidies up while the script looks for the newest episode.
TIDY = """from pathlib import Path

look = Path.stat


def stat(path, **options):
    found = look(path, **options)
    if path.parent.name == "older" and path.name == "frames.jsonl":
        path.unlink()
    return found


Path.stat = stat
"""
# And for a disk that is nearly full.
FULL = """import resource

resource.setrlimit(resource.RLIMIT_FSIZE, (100_000, resource.RLIM_INFINITY))
"""
# In GitHub Actions, CI is set. There a missing backend makes the test fail.
needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not any(map(os.getenv, ("MUJOCO_GL", "DISPLAY", "CI"))),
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
    if not (uv := shutil.which("uv")):
        needs("uv")

    def start(*command):
        return subprocess.run(
            [uv, *command],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )

    # This reads only the versions at the top of the script. What is wrong below them
    # must make a test fail, and must not look like a package that is not there.
    ready = start("sync", "--offline", "--quiet", "--script", SCRIPT)
    if re.search(r"(?i)offline mode|network (was|\S+ is) disabled", ready.stderr):
        needs("uv sync --script scripts/draw_episode.py, once with the internet")
    assert ready.returncode == 0, ready.stderr
    return partial(start, "run", "--offline", "--quiet", SCRIPT)


@needs_camera
def test_an_episode_without_poses_is_told(draw, tmp_path, monkeypatch):
    """A robot that finds every bin full does not move, so it leaves no poses. That is
    no error of the runner."""
    monkeypatch.chdir(tmp_path)
    told = [draw()]
    result = run.main(212, record=True, condition="layout")
    assert (result["outcome"], result["reason"]) == ("stop", "No empty bin")
    folder = tmp_path / run.RUNS / result["episode_id"]
    left = {path.name for path in folder.iterdir()}
    assert "summary.json" in left and not {"frames.jsonl", "recording.json"} & left
    told += [draw(), draw(folder)]
    for done in told:
        assert (done.returncode, done.stdout) == (2, "")
        assert "no poses in " in done.stderr
        assert "Record a run with --record\n" in done.stderr
    done = draw(folder.with_name(folder.name[:8]))  # as the log page calls it
    assert (done.returncode, done.stdout) == (2, "")
    assert f"there is no folder {folder}"[:-28] in done.stderr


@pytest.fixture
def record(tmp_path, monkeypatch):
    """Record an episode without a robot, so it is drawn quickly: a ball rises."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from compare_episodes import save_frames

    def save(name, seed=1):
        folder = tmp_path / "results/runs" / name
        folder.mkdir(parents=True)
        model = mj.MjModel.from_xml_string(
            f"<mujoco><worldbody><body><freejoint/><geom size='.0{seed}'/></body>"
            "</worldbody></mujoco>"
        )
        heights = [i / 1000 for i in range(9)]
        poses = [
            {"t": i / 200, "stage": "lift", "qpos": [0, seed, z, 1, 0, 0, 0]}
            for i, z in enumerate(heights)
        ]
        result = {"episode_id": name, "seed": seed, "elapsed_s": poses[-1]["t"]}
        result |= {"outcome": "failure", "reason": "Lost grip"}
        save_frames(folder, model, poses, write_result(folder, result))
        (folder / "top.png").write_bytes(b"a photograph")
        return folder

    return save


@pytest.fixture
def small(record):
    return record("small")


def write_result(folder, result):
    text = json.dumps(result)
    (folder / "summary.json").write_text(text, encoding="utf-8")
    return text


def read_result(folder):
    return json.loads((folder / "summary.json").read_text(encoding="utf-8"))


def test_the_page_takes_the_place_of_no_other_file(draw, small, record, tmp_path):
    """Nobody can make the poses and photographs again, neither those of this episode
    nor those of another one. Another name for them is just as dangerous. An older page
    stays as well, because somebody may have changed it."""
    assert draw(small, "--out", "new/a.html").returncode == 0
    page = (tmp_path / "new/a.html").read_text(encoding="utf-8")
    assert "<title>1 failure: Lost grip</title>" in page
    os.link(small / "model.mjb", tmp_path / "other.html")
    names = [*small.iterdir(), *record("another").iterdir()]
    names += [tmp_path / "other.html", tmp_path / "new/a.html"]
    before = {path: path.read_bytes() for path in names}
    for out in (*names, tmp_path):
        done = draw(small, "--out", out)
        assert (done.returncode, done.stdout) == (2, ""), out
        assert f"{out} is there, and it stays. Give a new name" in done.stderr
    assert {path: path.read_bytes() for path in names} == before
    assert sorted(tmp_path.glob("new/*")) == [tmp_path / "new/a.html"]


def meanwhile(tmp_path, monkeypatch, place, name, what, when=("open",)):
    """Let another program do this at that moment, or see above."""
    hook = MEANWHILE.format(when=when, name=name, what=what)
    (tmp_path / "sitecustomize.py").write_text(hook, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("PLACE", str(place))


@pytest.mark.parametrize(
    "moment", [("model.mjb",), ("page.html", ("os.link", "os.rename"))]
)
def test_a_file_that_comes_while_the_page_is_drawn_stays(
    draw, small, tmp_path, monkeypatch, moment
):
    """Also in the last moment. Drawing takes seconds."""
    place = tmp_path / "new/page.html"
    place.parent.mkdir()
    name, *when = moment
    what = 'Path(place).write_text("notes of the user")'
    meanwhile(tmp_path, monkeypatch, place, name, what, *when)
    done = draw(small, "--out", place)
    assert (done.returncode, done.stdout) == (1, "")
    assert "page.html cannot be written: " in done.stderr
    assert "Traceback" not in done.stderr
    assert place.read_text(encoding="utf-8") == "notes of the user"
    assert list(place.parent.iterdir()) == [place]


def test_a_page_that_cannot_be_written_is_told(draw, small, tmp_path, monkeypatch):
    """Nothing is left of it, or it would look like a page."""
    (tmp_path / "plain").write_text("a file", encoding="utf-8")
    done = draw(small, "--out", "plain/page.html")
    assert (done.returncode, done.stdout) == (1, "")
    assert "page.html cannot be written: " in done.stderr
    assert "Traceback" not in done.stderr
    if sys.platform == "win32":
        return  # nothing limits the size of a file there
    (tmp_path / "sitecustomize.py").write_text(FULL, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    before = set(tmp_path.iterdir())
    done = draw(small, "--out", "page.html")
    assert (done.returncode, done.stdout) == (1, "")
    assert "page.html cannot be written: " in done.stderr
    assert "Traceback" not in done.stderr
    assert set(tmp_path.iterdir()) - {tmp_path / "__pycache__"} == before


def test_a_memory_stick_gets_a_page_as_well(draw, small, tmp_path, monkeypatch):
    """On some of them a file cannot have a second name."""
    place = tmp_path / "stick/page.html"
    what = 'raise PermissionError("Operation not permitted")'
    meanwhile(tmp_path, monkeypatch, place, "page.html", what, ("os.link", "os.rename"))
    done = draw(small, "--out", place)
    assert done.stdout.startswith(f"{place.as_posix()} ("), done.stderr
    assert "<title>1 failure: Lost grip</title>" in place.read_text(encoding="utf-8")
    assert list(place.parent.iterdir()) == [place]


@pytest.fixture
def link(tmp_path):
    """Make a symbolic link in tmp_path."""

    def make(name, target):
        try:
            (tmp_path / name).symlink_to(target, target_is_directory=target.is_dir())
        except OSError as refused:  # Windows allows it only to a developer
            if getattr(refused, "winerror", None) != 1314:
                raise
            pytest.skip("Requires the right to make symbolic links")
        return tmp_path / name

    return make


def test_a_link_stays_as_well(draw, small, link, tmp_path):
    """To the poses, or to a page that is not there any more."""
    poses = (small / "frames.jsonl").read_bytes()
    for target in (small / "frames.jsonl", tmp_path / "gone.html"):
        out = link(f"{target.stem}.link", target)
        done = draw(small, "--out", out)
        assert (done.returncode, done.stdout) == (2, "")
        assert f"{out} is there, and it stays. Give a new name" in done.stderr
        assert out.is_symlink() and out.readlink() == target
    assert (small / "frames.jsonl").read_bytes() == poses
    assert not (tmp_path / "gone.html").exists()


def test_another_name_for_the_folder_may_change(
    draw, small, link, record, tmp_path, monkeypatch
):
    """The page goes to the episode that it shows, not to the one that came after it."""
    other, last = record("other", seed=2), link("last", small)
    what = f"Path(place).unlink(); Path(place).symlink_to({str(other)!r}, True)"
    meanwhile(tmp_path, monkeypatch, last, "frames.jsonl", what)
    done = draw("last")
    assert done.stdout.startswith(f"{(small / 'episode.html').as_posix()} ("), done
    assert last.resolve() == other and not (other / "episode.html").exists()
    page = (small / "episode.html").read_text(encoding="utf-8")
    assert "<title>1 failure: Lost grip</title>" in page


@pytest.mark.parametrize(
    ("names", "wrong"),
    [
        (["summary.json"], "summary.json"),
        (["model.mjb"], "model.mjb"),
        (["frames.jsonl"], "frames.jsonl"),
        (["frames.jsonl", "model.mjb"], "frames.jsonl"),
        # Nothing of the page is left of the first one, only its photograph is. Its
        # record may even tell that the files belong to it.
        (["frames.jsonl", "model.mjb", "summary.json", "recording.json"], None),
        (["frames.jsonl", "model.mjb", "summary.json", "recording.json"], "small"),
    ],
)
def test_files_of_two_episodes_are_not_drawn_together(
    draw, small, record, names, wrong
):
    """The other one takes equally long, and its model has as many joints."""
    other = record("other", seed=2)
    for name in names:
        shutil.copy(other / name, small / name)
    why = f"{wrong} is not what was recorded"
    if len(names) == 4:
        path = small / "recording.json"
        told = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(told | {"episode_id": wrong or "other"}))
        why = f"{'summary' if wrong else 'recording'}.json is of episode other"
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert f"small cannot be drawn: {why}\n" in done.stderr
    assert "Traceback" not in done.stderr and not (small / "episode.html").exists()


@pytest.mark.parametrize(
    ("name", "damage"),
    [
        # The last pose is lost, one would count as 1 m, or the last line broke off.
        ("frames.jsonl", lambda text: text[: text[:-1].rindex("\n") + 1]),
        ("frames.jsonl", lambda text: text.replace("0.002", "true")),
        ("frames.jsonl", lambda text: text[:-20]),
        # A failure would look like a success.
        ("summary.json", lambda text: text.replace("failure", "success")),
    ],
)
def test_a_damaged_episode_is_not_drawn(draw, small, name, damage):
    """It would show the reason of the failure beside a pose of another moment."""
    path = small / name
    whole = path.read_text(encoding="utf-8")
    path.write_text(damage(whole), encoding="utf-8", newline="\n")
    assert path.read_text(encoding="utf-8") != whole
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert f"{name} is not what was recorded" in done.stderr
    assert "Traceback" not in done.stderr and not (small / "episode.html").exists()


@pytest.mark.parametrize("name", ["model.mjb", "frames.jsonl", "recording.json"])
def test_what_is_recorded_writes_over_nothing(record, tmp_path, monkeypatch, name):
    """Not even by another name of a photograph of another episode."""
    photo, make = record("first") / "top.png", Path.mkdir

    def busy(path, *rest, **more):
        make(path, *rest, **more)
        if path.name == "again":
            os.link(photo, path / name)

    monkeypatch.setattr(Path, "mkdir", busy)
    with pytest.raises(FileExistsError):
        record("again")
    assert photo.read_bytes() == b"a photograph"
    with pytest.raises(FileExistsError):
        run._summarize(photo.parent, {"outcome": "success"})
    assert read_result(photo.parent)["outcome"] == "failure"


def test_the_record_is_of_what_was_written(record, monkeypatch):
    """Another program may change a file as soon as it is there. Then it is no part of
    the episode any more, and the page must not be made of it."""
    first = record("first")
    names = "model.mjb", "frames.jsonl", "summary.json"
    whole = {name: (first / name).read_bytes() for name in names}
    whole["summary.json"] = whole["summary.json"].replace(b"first", b"again")
    look = Path.open

    def changed(path, mode="r", *rest, **more):
        if "r" in mode and path.name in names:
            path.write_bytes(b"changed")
        return look(path, mode, *rest, **more)

    monkeypatch.setattr(Path, "open", changed)
    told = json.loads((record("again") / "recording.json").read_text())
    assert told["sha256"] == {
        name: hashlib.sha256(part).hexdigest() for name, part in whole.items()
    }


def test_a_recording_that_broke_off_is_told(draw, small):
    path = small / "recording.json"
    path.write_text(path.read_text(encoding="utf-8")[:-9], encoding="utf-8")
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert "small cannot be drawn: " in done.stderr and "Traceback" not in done.stderr


def test_a_part_that_goes_away_is_told(draw, small, tmp_path, monkeypatch):
    """Somebody tidies up while the script begins to read."""
    hook = GONE.replace("if NAMES == opened.keys():", "if len(opened) == 1:")
    part = 'opened["frames.jsonl"].with_name("recording.json")'
    hook = hook.replace("opened.values()", f"[{part}]")
    (tmp_path / "sitecustomize.py").write_text(hook, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    done = draw(small)
    assert (done.returncode, done.stdout) == (1, "")
    assert "small cannot be drawn: " in done.stderr and "Traceback" not in done.stderr
    assert (small / "frames.jsonl").exists() and not (small / "episode.html").exists()


def test_a_part_is_read_once(draw, small, tmp_path, monkeypatch):
    """What was checked is drawn, even when another program takes it away just then."""
    (tmp_path / "sitecustomize.py").write_text(GONE, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    parts = [path for path in small.iterdir() if path.suffix != ".png"]
    done = draw(small)
    assert done.returncode == 0, done.stderr
    assert len(parts) == 4 and not any(path.exists() for path in parts)


def test_the_newest_whole_episode_is_drawn(draw, small, record, tmp_path, monkeypatch):
    """One that still runs has not left everything yet. Who asks for it is told so, and
    nobody takes an older episode for the newest run."""

    def came(folder, seconds):
        for path in folder.iterdir():
            os.utime(path, (seconds, seconds))

    lost = {"older": None, "small": None, "empty": "frames.jsonl"}
    lost |= {"unfinished": "summary.json", "from before": "recording.json"}
    for age, (name, part) in enumerate(lost.items()):
        folder = small if name == "small" else record(name)
        if part == "frames.jsonl":
            os.truncate(folder / part, 0)
        elif part:
            (folder / part).unlink()
        came(folder, 1000 + age)
    # Somebody laid an old picture there. A page is younger than every run, but its
    # episode is not. And an old episode goes away just now.
    (folder / "before.png").write_bytes(b"a photograph")
    os.utime(folder / "before.png", (500, 500))
    (tmp_path / "sitecustomize.py").write_text(TIDY, encoding="utf-8")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    place = f"{(small / 'episode.html').as_posix()} ("
    for more in ([], ["--out", "again.html"]):
        done = draw(*more)
        assert done.stdout.startswith(more[-1] if more else place), done.stderr
        assert done.stderr.endswith(" is newer, but it has no recording.json\n")
        assert "from before" in done.stderr
    assert not (small.with_name("older") / "frames.jsonl").exists()
    page = (tmp_path / "again.html").read_text(encoding="utf-8")
    assert page == (small / "episode.html").read_text(encoding="utf-8")
    for name, part in list(lost.items())[2:]:
        done = draw(small.with_name(name))
        why = "no poses in" if part == "frames.jsonl" else f"has no {part}"
        assert (done.returncode, why in done.stderr) == (2, True), done.stderr
    came(small, 2000)
    assert draw("--out", "third.html").stderr == ""  # now it is the newest run
    begins = small.with_name("begins")  # and now another one is
    begins.mkdir()
    words = "begins is newer, but it has no frames.jsonl\n"
    assert draw("--out", "fourth.html").stderr.endswith(words)
    # Its first photograph tells the time as well. The folder may be touched later.
    (begins / "top.png").write_bytes(b"a photograph")
    came(begins, 1500)
    assert draw("--out", "fifth.html").stderr == ""
    for name in ("older", "small"):
        shutil.rmtree(small.with_name(name))
    done = draw()
    assert (done.returncode, done.stdout) == (2, "")
    assert "from before has no recording.json, so it cannot be drawn" in done.stderr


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
        # A connection to a server of viser would be no request.
        for kind in ("request", "websocket"):
            page.on(kind, lambda what: self.asked.append(what.url))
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
    from compare_episodes import save_frames
    from pick_poc import JAWS

    monkeypatch.chdir(tmp_path)
    result = run.main(201, record=True, condition="layout", error=("zero", 1.5))
    assert result["outcome"] == "failure"
    folder = tmp_path / run.RUNS / result["episode_id"]
    recorded = json.loads((folder / "recording.json").read_text(encoding="utf-8"))
    assert recorded["episode_id"] == result["episode_id"]
    poses = (folder / "frames.jsonl").read_text(encoding="utf-8").splitlines()
    done = draw()
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(f"{(folder / 'episode.html').as_posix()} (")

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
    line = write_result(folder, read_result(folder) | {"reason": "a</title>&amp;"})
    model.geom("marker_1").size[2] = 0.001
    for name in ("recording.json", "model.mjb", "frames.jsonl"):
        (folder / name).unlink()
    save_frames(folder, model, frames, line)
    done = draw(folder, "--contacts", "--out", "contacts.html")
    assert done.stdout.startswith("contacts.html ("), done.stderr
    dotted = Shown(page, tmp_path / "contacts.html")
    assert page.title() == "201 failure: a</title>&amp;"
    touched = [
        contact.pos.copy()
        for contact in data.contact
        if {model.body(model.geom_bodyid[geom]).name for geom in contact.geom} & JAWS
    ]
    assert touched
    dots = project(np.array(touched), *shown.size).round().astype(int)
    for _ in range(30):  # a slow computer draws them some pictures later
        now = dotted.at(seconds)
        changed = np.abs(now - picture.astype(int))
        seen = [changed[y - 3 : y + 4, x - 3 : x + 4].max() > 40 for x, y in dots]
        if all(seen):
            break
    assert all(seen)
    assert 1 in blocks.find_small_markers(now, pick.TAGS["apriltag"], range(1, 9))
    asked = shown.asked + dotted.asked
    assert all(re.match(r"(file|data|blob):", address) for address in asked)
