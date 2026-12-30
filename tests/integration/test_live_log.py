"""A real run in the log page: the robot writes its events, and the page shows them.

The logger and the page have tests of their own. Only here do both sides meet, so a
field that changes its name on one side fails here. The browser is opened from Python
with pytest-playwright. Before the first run:
    npm ci --prefix web/pages --ignore-scripts
    uv run --locked playwright install chromium
"""

import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from urllib.parse import quote

import pytest

from robo_cleaner.config import ROOT

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PAGES = ROOT / "web/pages"
NODE = shutil.which("node")
pytestmark = [
    pytest.mark.skipif(
        sys.platform == "linux"
        and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
        reason="Requires a MuJoCo rendering backend",
    ),
    pytest.mark.skipif(
        not (PAGES / "node_modules/vite").exists(),
        reason="Requires npm ci --prefix web/pages --ignore-scripts",
    ),
]
# The words of the page for the stages and events of an episode that goes well.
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
# Runs the given program, but its robot waits for the test when it begins to carry.
# Its guard stops a motion that hangs for some seconds. It must not count the waiting.
WAITING = """
import runpy, sys, time
from robo_cleaner.logging import logger

write, now, waited = logger.write_event, time.monotonic, 0


def write_and_wait(event):
    global waited
    write(event)
    if event["stage"] == "carry":
        waited = now()
        input()
        waited = now() - waited


logger.write_event = write_and_wait
time.monotonic = lambda: now() - waited
runpy.run_path(sys.argv.pop(1), run_name="__main__")
"""


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """The same browser as in the tests of web/pages, when one is named."""
    named = os.getenv("PLAYWRIGHT_MCP_EXECUTABLE_PATH")
    return browser_type_launch_args | ({"executable_path": named} if named else {})


@pytest.fixture(scope="session")
def browser(launch_browser):
    try:
        browser = launch_browser()
    except playwright.Error as error:
        # GitHub Actions sets CI. Nobody would see there that nothing was tested.
        if os.getenv("CI") or "playwright install" not in str(error):
            raise
        pytest.skip("Requires uv run --locked playwright install chromium")
    yield browser
    browser.close()


@pytest.fixture
def address(tmp_path):
    """The server for development, which follows the log of a robot in tmp_path."""
    if not NODE:
        # GitHub Actions sets CI. Nobody would see there that nothing was tested.
        (pytest.fail if os.getenv("CI") else pytest.skip)("Requires Node.js in PATH")
    log = tmp_path / "logs/events.jsonl"
    log.parent.mkdir()
    command = [NODE, "tests/live_server.mjs", log]
    with subprocess.Popen(
        command, cwd=PAGES, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as server:
        yield server.stdout.readline().strip()
        server.stdin.close()


@contextmanager
def run(folder, seed, *through):
    """One episode as a person starts it. It gives a function that waits for its end."""
    command = [sys.executable, *through, ROOT / "src/run.py", "--seed", seed]
    with subprocess.Popen(
        [*command, "--condition", "layout"],
        cwd=folder,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as robot:

        def finish():
            """Let the robot go on. The value is its exit code and its last line."""
            printed, errors = robot.communicate("\n", timeout=120)
            assert printed, (robot.returncode, errors)
            return robot.returncode, json.loads(printed)

        yield finish


def read(folder):
    """All events so far."""
    lines = (folder / "logs/events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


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


def test_the_page_shows_what_the_robot_did(page, address, tmp_path):
    page.set_viewport_size({"width": 1280, "height": 1000})  # room for all lines
    page.goto(f"{address}log.html#now")
    expect(page.get_by_text("아직 기록이 없습니다.")).to_be_visible()
    # The terminal draws later than the rest of the page, so this waits for its rows.
    rows = page.locator(".xterm-rows > div").filter(has_text=re.compile(r"\S"))

    with run(tmp_path, "200", "-c", WAITING) as finish:
        # The robot has written its events up to here, and the page has them already.
        expect(rows.last).to_contain_text("운반 시작", timeout=60_000)
        begun = read(tmp_path)
        episode = begun[0]["episode_id"]
        told = f"에피소드 1개, 사건 {len(begun)}건. 진행 중 1."
        expect(page.get_by_text(told, exact=True)).to_be_visible()
        title = f"에피소드 {episode[:8]}"
        expect(rows).to_have_text([title, *map(sentence, begun)])
        code, result = finish()
    first = read(tmp_path)
    assert (code, result["outcome"], result["episode_id"]) == (0, "success", episode)
    assert first[: len(begun)] == begun and len(first) > len(begun)
    assert {event["episode_id"] for event in first} == {episode}
    assert {event["stage"] for event in first} == set(STAGES)
    assert (first[-1]["outcome"], first[-1]["safety"]) == ("success", "clear")
    told = f"에피소드 1개, 사건 {len(first)}건. 성공 1."
    expect(page.get_by_text(told, exact=True)).to_be_visible()
    expect(rows).to_have_text([title, *map(sentence, first)])

    # The next one finds no empty bin, and is added to the same log.
    with run(tmp_path, "212") as finish:
        code, result = finish()
    assert (code, result["outcome"]) == (1, "stop")
    events = read(tmp_path)
    assert events[: len(first)] == first
    (stop,) = events[len(first) :]
    assert (stop["episode_id"], stop["event"], stop["reason"]) == (
        result["episode_id"],
        "stopped",
        "No empty bin",
    )
    told = f"에피소드 2개, 사건 {len(events)}건. 성공 1, 집기 전에 멈춤 1."
    expect(page.get_by_text(told, exact=True)).to_be_visible()
    # The page tells where the program decides that. Without a push it is no link.
    page.goto(f"{address}log.html#now/{quote(result['episode_id'], safe='')}")
    place = page.get_by_role("region", name="멈춘 곳")
    expect(place).to_contain_text("No empty bin")
    lines = (ROOT / "scripts/bin_motion.py").read_text(encoding="utf-8").splitlines()
    decided = lines.index('            raise ValueError("No empty bin")') + 1
    expect(place.locator("span code")).to_have_text(f"scripts/bin_motion.py:{decided}")
