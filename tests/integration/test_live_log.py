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

import pytest

from robo_cleaner.config import ROOT

playwright = pytest.importorskip("playwright.sync_api")
expect = playwright.expect
PAGES = ROOT / "web/pages"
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
    log = tmp_path / "logs/events.jsonl"
    log.parent.mkdir()
    command = [shutil.which("node"), "tests/live_server.mjs", log]
    with subprocess.Popen(
        command, cwd=PAGES, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as server:
        yield server.stdout.readline().strip()
        server.stdin.close()


def run(folder, seed):
    """One episode as a person starts it, and what it wrote."""
    done = subprocess.run(
        [sys.executable, ROOT / "src/run.py", "--seed", seed, "--condition", "layout"],
        cwd=folder,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode in (0, 1), done.stderr
    lines = (folder / "logs/events.jsonl").read_text(encoding="utf-8").splitlines()
    return json.loads(done.stdout), [json.loads(line) for line in lines]


def words(page):
    rows = page.locator(".xterm-rows > div").all_text_contents()
    return [" ".join(row.split()) for row in rows if row.strip()]


def test_the_page_shows_what_the_robot_did(page, address, tmp_path):
    page.set_viewport_size(
        {"width": 1280, "height": 1000}
    )  # all lines without scrolling
    page.goto(f"{address}log.html#now")
    expect(page.get_by_text("아직 기록이 없습니다.")).to_be_visible()

    result, events = run(tmp_path, "200")
    assert result["outcome"] == "success"
    told = page.get_by_text(re.compile(rf"에피소드 1개, 사건 {len(events)}건\. 성공 1"))
    expect(told).to_be_visible()
    title, *lines = words(page)
    assert title == f"에피소드 {events[0]['episode_id'][:8]}"
    times = [f"{event['sim_time_s']:.3f}초" for event in events]
    assert [line.split()[0] for line in lines] == times
    assert "판정 성공" in lines[-1]

    # The next one finds no empty bin. The page tells where the program decides that.
    result, _ = run(tmp_path, "212")
    assert result["outcome"] == "stop"
    page.goto(f"{address}log.html#now/{result['episode_id'][:8]}")
    place = page.get_by_role("region", name="멈춘 곳")
    expect(place).to_contain_text("No empty bin")
    line = place.get_by_role("link", name=re.compile(r"\.py:\d+$"))
    name, number = line.text_content().split(":")
    code = (ROOT / name).read_text(encoding="utf-8").splitlines()
    assert "No empty bin" in code[int(number) - 1]
