"""A real run in the log page: the robot writes its events, and the page shows them.

The logger and the page have tests of their own. Only here do both sides meet, so a
field that changes its name on one side fails here. The browser is opened from Python
with pytest-playwright. Before the first run:
    npm ci --prefix web/pages --ignore-scripts
    uv run --locked playwright install chromium
"""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from itertools import pairwise
from urllib.parse import quote

import pytest

from robo_cleaner.config import ROOT

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PAGES = ROOT / "web/pages"
NODE = shutil.which("node")
# GitHub Actions sets this. Nobody would see there that nothing was tested, so what is
# missing makes the test fail. In the Docker check, which has no Node.js, it is not set.
CI = os.getenv("CI")
pytestmark = [
    pytest.mark.skipif(
        not CI
        and sys.platform == "linux"
        and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
        reason="Requires a MuJoCo rendering backend",
    ),
    pytest.mark.skipif(
        not CI and not (PAGES / "node_modules/vite").exists(),
        reason="Requires npm ci --prefix web/pages --ignore-scripts",
    ),
]
# The words of the page for the stages of an episode that goes well, in their order.
STAGES = {
    "SELECT": "수납장 선택",
    "standby": "대기",
    "unfold": "팔 펴기",
    "prepare": "준비",
    "approach": "접근",
    "descend": "하강",
    "close": "집기",
    "hold": "유지",
    "lift": "들기",
    "carry": "운반",
    "lower": "내리기",
    "release": "놓기",
    "retreat": "후퇴",
    "settle": "안착 확인",
    "FINISH": "종료",
}
EVENTS = {"selected": "고름", "started": "시작", "judged": "판정"}
# Runs the given program, but its robot waits for the test after the first physics step
# in which it carries the box, whatever is written by then, and prints the time of that
# step in the simulation. Its guard stops a motion that hangs for some seconds. It must
# not count the waiting, so it gets another clock, and that before it is imported.
WAITING = """
import runpy, sys, time

sys.path.insert(0, sys.argv.pop(1))
now, waited = time.monotonic, 0
time.monotonic = lambda: now() - waited
from bin_record import BinRecord

step = BinRecord.observe


def step_and_wait(self, stage, model, data):
    global waited
    step(self, stage, model, data)
    if stage == "carry" and not waited:
        begun = now()
        print(round(data.time, 9), flush=True)
        input()
        waited = now() - begun


BinRecord.observe = step_and_wait
runpy.run_path(sys.argv.pop(1), run_name="__main__")
"""


@pytest.fixture
def address(tmp_path, needs):
    """The server for development, which follows the log of a robot in tmp_path."""
    if not NODE:
        needs("Node.js in PATH")
    log = tmp_path / "logs/events.jsonl"
    log.parent.mkdir()
    command = [NODE, "tests/live_server.mjs", log]
    with subprocess.Popen(
        command, cwd=PAGES, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as server:
        try:
            late = threading.Timer(60, server.kill)  # then the line below ends
            late.start()
            address = server.stdout.readline().strip()
            late.cancel()
            assert address, "The server for development did not start"
            yield address
        finally:
            server.kill()


class Robot:
    """A program that runs, and the file with all that it complains about."""

    def __init__(self, program, errors):
        self.program, self.errors = program, errors
        self.late = threading.Event()

    @contextmanager
    def minute(self, seconds=60):
        """It has no more time than that, also when it has closed its output before."""

        def stop():
            self.late.set()
            self.program.kill()

        timer = threading.Timer(seconds, stop)
        timer.start()
        try:
            yield
        finally:
            timer.cancel()

    def carries(self):
        """When it begins to carry the box, in seconds of the simulation."""
        with self.minute():
            line = self.program.stdout.readline()
            if not re.fullmatch(r"[\d.]+\n", line):
                # It has ended before that. Or it says something else, and would wait
                # for an answer as soon as it carries the box.
                self.program.kill()
                self.fails(line + self.program.stdout.read())
        return float(line)

    def goes_on(self):
        self.program.stdin.write("\n")
        self.program.stdin.flush()

    def ends(self):
        """Its exit code and its result, the only line that it still prints."""
        with self.minute():
            printed = self.program.stdout.read()
            code = self.program.wait()
        # The robot ends with 1 when it stops. So does Python after an error, and on
        # Windows a program that was killed because it took too long.
        broken = code < 0 or self.late.is_set() or "Traceback" in self.complaints()
        if broken or printed.count("\n") != 1:
            self.fails(printed)
        return code, json.loads(printed)

    def complaints(self):
        self.errors.seek(0)
        return self.errors.read()

    def fails(self, printed):
        code = self.program.wait()
        why = f"The robot ended with {code} and printed {printed!r}."
        why += " It had taken too long." * self.late.is_set()
        pytest.fail(f"{why}\n{self.complaints()}")


@contextmanager
def run(folder, seed, *through, more=()):
    """One episode as a person starts it. more: options of the robot."""
    command = [sys.executable, *through, ROOT / "src/run.py", "--seed", seed, *more]
    # What the robot complains about goes to a file. A pipe that is full would stop it.
    with (
        tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as errors,
        subprocess.Popen(
            [*command, "--condition", "layout"],
            cwd=folder,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            text=True,
        ) as program,
    ):
        try:
            yield Robot(program, errors)
        finally:
            program.kill()  # one that hangs would keep this test forever


def read(folder):
    """All events so far. The next one would stand in the last line if it had no end."""
    *lines, rest = (folder / "logs/events.jsonl").read_bytes().split(b"\n")
    assert not rest, "The last line of the log has no end"
    return [json.loads(line) for line in lines]


def titles(*episodes):
    """What the page calls these episodes. Eight signs are enough, unless two of them
    begin alike."""
    short = [episode[:8] for episode in episodes]
    return [
        f"에피소드 {episode if short.count(name) > 1 else name}"
        for episode, name in zip(episodes, short, strict=True)
    ]


def sentence(event):
    """What the page says about an event of an episode that goes well."""
    words = [
        f"{event['sim_time_s']:.3f}초",
        STAGES[event["stage"]],
        EVENTS[event["event"]],
    ]
    if event["event"] == "selected":
        empty = ", ".join(map(str, event["empty"]))
        words.append(f"{event['bin_id']}번 · 빈 곳 {empty}번")
    if event["event"] == "judged":
        words.append("성공 · 안전 위반 없음")
    return " ".join(words)


def raised(program, reason):
    """The lines in which it raises an error for this reason."""
    tree = ast.parse(program.read_text(encoding="utf-8"))
    return [
        words.lineno
        for error in ast.walk(tree)
        if isinstance(error, ast.Raise)
        for words in ast.walk(error)
        if isinstance(words, ast.Constant) and words.value == reason
    ]


def as_shared(route):
    """The answer of the server, as if the commit were on GitHub."""
    answer = route.fetch()
    body = answer.text().replace('"shared":false', '"shared":true')
    route.fulfill(response=answer, body=body)


def test_the_page_shows_what_the_robot_did(page, address, tmp_path):
    page.set_viewport_size({"width": 1280, "height": 1000})  # room for all lines
    page.goto(f"{address}log.html#now")
    expect(page.get_by_text("아직 기록이 없습니다.")).to_be_visible()
    # The terminal draws later than the rest of the page, so this waits for its rows.
    rows = page.locator(".xterm-rows > div")
    rows = rows.filter(has_text=re.compile(r"\S"), visible=True)

    with run(tmp_path, "200", "-c", WAITING, ROOT / "scripts") as robot:
        # The robot carries the box, and the page has every event up to here already.
        carried = robot.carries()
        expect(rows.last).to_contain_text("운반 시작", timeout=30_000)
        begun = read(tmp_path)
        episode = begun[0]["episode_id"]
        told = f"에피소드 1개, 사건 {len(begun)}건. 진행 중 1."
        expect(page.get_by_text(told, exact=True)).to_be_visible()
        expect(rows).to_have_text([*titles(episode), *map(sentence, begun)])
        robot.goes_on()
        code, result = robot.ends()
    first = read(tmp_path)
    assert (code, result["outcome"], result["episode_id"]) == (0, "success", episode)
    assert first[: len(begun)] == begun and len(first) > len(begun)
    assert {event["episode_id"] for event in first} == {episode}
    assert {event["bin_id"] for event in first} == {result["bin_id"]}
    # What the page says comes from the same log, so the log has to be right as well.
    assert [event["stage"] for event in first] == list(STAGES)
    kinds = ["selected", *["started"] * (len(STAGES) - 2), "judged"]
    assert [event["event"] for event in first] == kinds
    assert [event["seq"] for event in first] == list(range(1, len(first) + 1))
    record = tmp_path / "results/runs" / episode / "episode.json"
    empty = json.loads(record.read_text(encoding="utf-8"))["result"]["empty"]
    assert result["bin_id"] in first[0]["empty"] == empty
    # It chooses the bin at rest. Every stage after that takes some time.
    times = [event["sim_time_s"] for event in first]
    assert times[:2] == [0, 0] and all(a < b for a, b in pairwise(times[1:]))
    assert begun[-1]["sim_time_s"] == carried and times[-1] == result["elapsed_s"]
    assert (first[-1]["outcome"], first[-1]["safety"]) == ("success", "clear")
    told = f"에피소드 1개, 사건 {len(first)}건. 성공 1."
    expect(page.get_by_text(told, exact=True)).to_be_visible()
    expect(rows).to_have_text([*titles(episode), *map(sentence, first)])

    # The next one finds no empty bin, and is added to the same log.
    with run(tmp_path, "212") as robot:
        code, result = robot.ends()
    assert (code, result["outcome"]) == (1, "stop")
    events = read(tmp_path)
    assert events[: len(first)] == first
    (stop,) = events[len(first) :]
    assert (stop["episode_id"], stop["seq"], stop["event"], stop["reason"]) == (
        result["episode_id"],
        1,
        "stopped",
        "No empty bin",
    )
    assert stop["bin_id"] is None and result["bin_id"] is None
    told = f"에피소드 2개, 사건 {len(events)}건. 성공 1, 집기 전에 멈춤 1."
    expect(page.get_by_text(told, exact=True)).to_be_visible()
    # Below everything that was there before.
    title, last = titles(episode, stop["episode_id"])
    said = "0.000초 수납장 선택 멈춤 No empty bin"
    expect(rows).to_have_text([title, *map(sentence, first), last, said])
    # The page tells where the program decides that. Only code that others have gets a
    # link. This computer may not have shared its commit, so the page hears that it has.
    page.route("**/*virtual:reasons*", as_shared)
    page.goto("about:blank")
    page.goto(f"{address}log.html#now/{quote(result['episode_id'], safe='')}")
    place = page.get_by_role("region", name="멈춘 곳")
    expect(place).to_contain_text("No empty bin")
    (decided,) = raised(ROOT / "scripts/bin_motion.py", "No empty bin")
    code = place.locator("a:has(code)")
    expect(code).to_have_text(f"scripts/bin_motion.py:{decided}")
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    ours = f"https://github.com/Kwangseok-Won/robo-cleaner/blob/{commit}"
    link = f"{ours}/scripts/bin_motion.py#L{decided}"
    expect(code).to_have_attribute("href", link)


def test_the_page_shows_what_a_run_left_behind(page, address, tmp_path):
    """The photographs and the poses of one that goes well, one that loses the box while
    it carries it, and one that stops before it moves. The page draws the poses with the
    model of that very run."""
    left = page.get_by_role("region", name="사진과 자세")
    figures, told = left.get_by_role("figure"), left.locator(".poses > p")
    runs = {
        "success": ("200", ("--record",)),
        "failure": ("204", ("--record", "--error", "height", "0.004")),
        "stop": ("212", ("--record",)),
    }
    for outcome, (seed, more) in runs.items():
        with run(tmp_path, seed, more=more) as robot:
            _, result = robot.ends()
        assert result["outcome"] == outcome
        episode = result["episode_id"]
        folder = tmp_path / "results/runs" / episode
        photos = json.loads((folder / "episode.json").read_text())["photos"]
        taken = [photo for photo in photos.values() if photo]
        page.goto("about:blank")
        page.goto(f"{address}log.html#now/{episode}")
        expect(figures).to_have_count(len(taken))
        for number, photo in enumerate(sorted(taken, key=lambda p: p["sim_time_s"])):
            image = figures.nth(number).get_by_role("img")
            time = f"시뮬레이션 {photo['sim_time_s']:.3f}초"
            expect(figures.nth(number)).to_contain_text(time)
            assert image.evaluate("i => i.decode().then(() => i.naturalWidth)") == 640
        expect(left.get_by_role("alert")).to_have_count(0)
        if outcome == "stop":
            assert not (folder / "frames.jsonl").exists() and len(taken) == 1
            expect(left).to_contain_text("팔이 움직이기 전에 멈춰서 자세가 없습니다.")
            continue
        assert len(taken) == 2 if outcome == "success" else len(taken) >= 1
        frames = (folder / "frames.jsonl").read_text().splitlines()
        first, *_, last = map(json.loads, frames)
        time = left.get_by_role("slider", name="시각")
        # It begins at the beginning, or with the last pose before something went wrong.
        begins = first["t"]
        if outcome == "failure":
            (stop,) = [e for e in read(tmp_path) if e["episode_id"] == episode][-1:]
            assert (stop["reason"], stop["event"]) == ("Lost grip at carry", "judged")
            poses = map(json.loads, frames)
            begins = max(p["t"] for p in poses if p["t"] <= stop["sim_time_s"] + 1e-9)
            assert stop["sim_time_s"] - begins < 0.005
        expect(time).to_be_enabled(timeout=30_000)
        expect(told).to_have_text(re.compile(rf"^{begins:.3f}초, "))
        if outcome == "failure":
            expect(told).to_contain_text(" 운반 단계")
        for index in (0, len(frames) // 2, len(frames) - 1):
            time.fill(str(index))
            expect(told).to_contain_text(f"{json.loads(frames[index])['t']:.3f}초")
        # The page compares the places of the box and of the fingertip with the record.
        expect(told).to_contain_text(f"상자에 닿은 턱 {last['jaws']}개")
        expect(left.get_by_role("alert")).to_have_count(0)
