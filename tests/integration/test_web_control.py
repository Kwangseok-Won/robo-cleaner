"""The simulated robot obeys a person in a browser: scripts/web_control.py.

The conditions are those of docs/wbs.md for stage 2-2. Here the page is played, and the
robot is the real one. In web/pages/tests/control.spec.mjs it is the other way round.
"""

import gc
import http.client
import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import weakref
from contextlib import suppress

import mujoco as mj
import numpy as np
import pytest

from robo_cleaner import run as runner
from robo_cleaner.config import ROOT, load_config

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
CONFIG = load_config()
SETUP, DESK = CONFIG["web_control"], CONFIG["desk_top_m"]
PAGES = 8766
HOME = f"http://127.0.0.1:{PAGES}"
RUN = {"seed": 0, "condition": "fixed", "target": None}
ANOTHER = "Stopped in the meantime"
BUSY = "The robot is still busy"
ELSEWHERE = "Another page moves the robot"
OVER = "The button was let go"


@pytest.fixture
def control(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import web_control

    return web_control


# What the pages ask for, without a robot. The clock stands still.


@pytest.fixture
def desk(control):
    """The robot rests, and there are two pages."""
    now = [0.0]
    desk = control.Desk(lambda: now[0])
    desk.pages, desk.now = [desk.join(), desk.join()], now
    desk.tell(state="ready")
    return desk


def asks(desk, what, page=0, **more):
    """The words of the refusal, or an empty text."""
    own = {"do": what, "page": desk.pages[page], "stops": desk.stops} | more
    try:
        desk.ask(own)
    except type(desk).refused as why:
        return str(why)
    return ""


@pytest.fixture(autouse=True)
def _refused(control):
    control.Desk.refused = control.RefusedError
    yield
    del control.Desk.refused


BUTTON = {"press": 1, "joint": "shoulder_pan", "way": 1}


@pytest.mark.parametrize(
    ("what", "more"),
    [("start", RUN), ("press", BUTTON), ("pause", {}), ("go on", {})],
)
def test_what_was_sent_before_a_stop_moves_nothing_after_it(desk, what, more):
    state = {"pause": "moving", "go on": "paused"}.get(what, "ready")
    desk.tell(state=state)
    before = desk.stops
    assert asks(desk, "stop", page=1) == ""
    assert asks(desk, what, stops=before, **more) == ANOTHER
    assert desk.job is desk.press is desk.holder is None
    assert asks(desk, what, stops=None, **more) == ANOTHER
    assert asks(desk, what, **more) == ""  # it knows of the stop


def test_a_stop_takes_back_what_the_robot_has_not_begun(desk):
    assert asks(desk, "start", **RUN) == ""
    assert desk.job
    assert asks(desk, "stop") == ""
    assert desk.job is None and desk.holder is None
    assert desk.wish() == (None, None)  # it rests anyway


def test_a_stop_reaches_the_robot_that_has_only_just_begun(desk):
    """It has taken the job, but tells of nothing yet."""
    asks(desk, "start", **RUN)
    assert desk.next()
    assert desk.view["state"] == "ready"
    assert asks(desk, "start", page=0, **RUN) == BUSY
    desk.now[0] = 2.0
    asks(desk, "stop")
    assert desk.wish() == ("operator_stop", 2.0)
    desk.idle()
    assert desk.wish() == (None, None)
    assert asks(desk, "start", **RUN) == ""


def test_the_first_reason_to_stop_stays(desk):
    """And a stop comes before a pause, but not the other way round."""
    asks(desk, "start", **RUN)
    desk.next()
    desk.tell(state="moving")
    assert asks(desk, "pause") == ""
    assert desk.wish() == ("pause", 0.0)
    desk.now[0] = 1.0
    asks(desk, "stop", page=1)
    asks(desk, "pause")
    desk.now[0] = 2.0
    desk.leave(desk.pages[0])
    assert desk.wish() == ("operator_stop", 1.0)


def test_a_held_button_does_not_go_on_after_the_stop_of_another_page(desk):
    """Its page says again and again that it is held, and knows of the stop by then."""
    asks(desk, "press", **BUTTON)
    desk.next()
    assert desk.held()
    asks(desk, "stop", page=1)
    assert not desk.held()
    desk.idle()
    desk.tell(state="ready")
    assert asks(desk, "press", **BUTTON) == OVER
    assert desk.job is None
    assert asks(desk, "press", **BUTTON | {"press": 2}) == ""


def test_a_button_is_held_for_as_long_as_its_page_says_so(desk):
    asks(desk, "press", **BUTTON)
    desk.next()
    for _ in range(5):
        desk.now[0] += SETUP["press_s"] - 0.01
        assert desk.held()
        assert asks(desk, "press", **BUTTON) == ""
    another = BUTTON | {"press": 2, "joint": "gripper"}
    assert asks(desk, "press", **another) == BUSY  # and it renews nothing
    desk.now[0] += SETUP["press_s"]
    assert not desk.held()
    assert asks(desk, "press", **BUTTON) == OVER  # the page was silent for too long


def test_what_comes_late_from_a_button_turns_nothing(desk):
    """The browser may send the end of a press before the press itself."""
    assert asks(desk, "let go", press=7) == ""
    assert asks(desk, "press", **BUTTON | {"press": 7}) == OVER
    assert asks(desk, "press", **BUTTON | {"press": 6}) == OVER
    assert asks(desk, "press", page=1, **BUTTON) == ""  # it counts for itself
    assert asks(desk, "let go", press=1) == ""  # nor does it end that of another page
    assert asks(desk, "let go", page=1, press=2) == ""  # not this button
    assert desk.press


def test_a_button_that_was_let_go_beside_another_page_turns_nothing_later(desk):
    """Its page may not move the robot at that moment, but its number is over."""
    asks(desk, "press", **BUTTON)
    desk.next()
    assert asks(desk, "let go", page=1, press=1) == ""
    assert desk.held()  # that was not the button of this page
    asks(desk, "let go", press=1)
    desk.idle()
    desk.tell(state="ready")
    assert asks(desk, "press", page=1, **BUTTON) == OVER  # it was on its way for long
    assert desk.job is desk.press is None


def test_a_sign_of_life_that_comes_late_does_not_hide_the_silence(desk):
    """The robot has not looked at the time since then."""
    asks(desk, "start", **RUN)
    desk.next()
    desk.now[0] += SETUP["silent_s"] + 0.01
    assert asks(desk, "here") == ""
    assert desk.wish() == ("operator_lost", desk.now[0])
    assert desk.holder is None


def test_a_press_that_comes_late_does_not_go_on(desk):
    asks(desk, "press", **BUTTON)
    desk.next()
    desk.now[0] += SETUP["press_s"] + 0.01
    assert asks(desk, "press", **BUTTON) == OVER
    assert not desk.held()


def test_a_silent_page_is_noticed_and_a_page_that_leaves_at_once(desk):
    for way in ("silent", "leaves"):
        asks(desk, "start", **RUN)
        desk.next()
        desk.now[0] += SETUP["silent_s"]
        assert desk.wish() == (None, None)
        assert asks(desk, "here") == ""
        if way == "silent":
            desk.now[0] += SETUP["silent_s"]
            assert desk.wish() == (None, None)
            asks(desk, "here", page=1)  # another one does not count
            desk.now[0] += 0.01
        else:
            desk.leave(desk.pages[0])
        assert desk.wish() == ("operator_lost", desk.now[0])
        assert desk.holder is None
        desk.idle()
    assert asks(desk, "here") == "The page has lost its connection"
    assert asks(desk, "start", **RUN) == asks(desk, "here")
    before = desk.stops
    assert asks(desk, "stop") == ""  # but this one is always heard
    assert desk.stops == before + 1


def test_a_page_that_only_looks_may_leave(desk):
    asks(desk, "start", **RUN)
    desk.next()
    before = desk.stops
    desk.leave(desk.pages[1])
    assert desk.wish() == (None, None)
    assert desk.stops == before  # and what the other one says still counts


def test_one_page_moves_the_robot_and_every_page_stops_it(desk):
    asks(desk, "start", **RUN)
    desk.next()
    desk.tell(state="moving")
    for what, more in (("start", RUN), ("press", BUTTON), ("pause", {}), ("go on", {})):
        assert asks(desk, what, page=1, **more) == ELSEWHERE
    assert asks(desk, "stop", page=1) == ""
    assert desk.wish()[0] == "operator_stop"
    desk.idle()
    desk.tell(state="ready")
    assert asks(desk, "start", page=1, **RUN) == ""


@pytest.mark.parametrize(
    ("what", "more", "words"),
    [
        ("dance", {}, "Unknown command"),
        (None, {}, "Unknown command"),
        (["stop"], {}, "Unknown command"),
        ("start", {"seed": -1}, "The seed has to be from 0 to 999999"),
        ("start", {"seed": 1_000_000}, "The seed has to be from 0 to 999999"),
        ("start", {"seed": 1.0}, "The seed has to be from 0 to 999999"),
        ("start", {"seed": True}, "The seed has to be from 0 to 999999"),
        ("start", {"seed": None}, "The seed has to be from 0 to 999999"),
        ("start", {"condition": "dim"}, "Unknown layout"),
        ("start", {"condition": ["fixed"]}, "Unknown layout"),
        ("start", {"target": 5}, "Unknown bin"),
        ("start", {"target": "6"}, "Unknown bin"),
        ("start", {"target": [6]}, "Unknown bin"),
        ("start", {"target": 7.0}, "Unknown bin"),  # equal to 7, but no name of a bin
        ("start", {"target": True}, "Unknown bin"),
        ("press", {"joint": "elbow"}, "Unknown joint"),
        ("press", {"joint": 1}, "Unknown joint"),
        ("press", {"joint": ["shoulder_pan"]}, "Unknown joint"),
        ("press", {"way": 0}, "Unknown joint"),
        ("press", {"way": 2}, "Unknown joint"),
        ("press", {"way": True}, "Unknown joint"),
        ("press", {"way": 1.0}, "Unknown joint"),
        ("press", {"press": 0}, "Unknown button"),
        ("press", {"press": "1"}, "Unknown button"),
        ("press", {"press": True}, "Unknown button"),
        ("press", {"press": None}, "Unknown button"),
        ("let go", {"press": "1"}, "Unknown button"),
        ("let go", {"press": True}, "Unknown button"),
        ("pause", {}, "The robot does not move"),
        ("go on", {}, "Nothing is paused"),
    ],
)
def test_a_command_that_is_not_on_the_list_is_refused(desk, what, more, words):
    good = [own for name, own in (("start", RUN), ("press", BUTTON)) if name == what]
    assert asks(desk, what, **dict(*good) | more) == words
    assert desk.job is desk.press is desk.holder is desk.asked is None


def test_the_program_that_ends_moves_nothing_any_more(desk):
    asks(desk, "start", **RUN)
    desk.next()
    desk.close()
    assert desk.wish()[0] == "operator_stop"
    assert desk.next() is None
    assert asks(desk, "stop") == "The program is about to end"


# What the program does with it. These start it, and its robot moves.


class Page:
    """A page that is connected to the program. It says "here" only when told to."""

    def __init__(self, port):
        self.port, self.view = port, {}
        line = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        line.request("GET", "/state", headers={"Host": f"127.0.0.1:{PAGES}"})
        self.stream = line.getresponse()
        self.socket = line.sock or self.stream.fp.raw._sock
        threading.Thread(target=self._follow, daemon=True).start()
        self.until(lambda view: view)
        self.name = self.view["page"]

    def _follow(self):
        try:
            for line in self.stream:
                if line.startswith(b"data: "):
                    self.view = json.loads(line[6:])
        except OSError, ValueError, AttributeError:
            pass  # closed by leave(), or the program has ended

    def until(self, wanted, limit=60):
        end = time.monotonic() + limit
        while not wanted(self.view):
            assert time.monotonic() < end, self.view
            time.sleep(0.002)
        return self.view

    def begin(self, what, **more):
        assert self.ask(what, **more) == (200, "")
        self.until(lambda view: view["state"] != "ready")

    def done(self):
        """The robot rests again."""
        return self.until(lambda view: view["state"] == "ready")

    def ask(self, what, **more):
        """The answer: its status, and why the program refuses."""
        own = {"do": what, "page": self.name, "stops": self.view["stops"]} | more
        status, answer = send(self.port, json.dumps(own))
        return status, answer.get("words", "")

    def leave(self):
        self.socket.shutdown(2)


def send(port, text, path="/command", method="POST", **headers):
    """Any request, as from a page of this computer unless the headers say otherwise."""
    usual = {"Host": f"127.0.0.1:{PAGES}", "Origin": HOME}
    usual["Content-Type"] = "application/json"
    headers = {name.replace("_", "-"): value for name, value in headers.items()}
    line = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    line.request(method, path, text, {k: v for k, v in (usual | headers).items() if v})
    answer = line.getresponse()
    body = answer.read()
    line.close()
    if answer.headers["Content-Type"] == "application/json" and body:
        return answer.status, json.loads(body)
    return answer.status, body


@pytest.fixture
def start(control, tmp_path, monkeypatch):
    """Start the program in an empty folder. speed 0 is as fast as the computer can."""
    monkeypatch.chdir(tmp_path)
    running = []

    def begin(speed=0):
        server, desk, worker = control.serve(0, PAGES, speed)
        how = {"target": server.serve_forever, "kwargs": {"poll_interval": 0.05}}
        listener = threading.Thread(**how)
        listener.start()
        running.append((server, desk, worker, listener))
        assert server.server_address[0] == "127.0.0.1"  # for this computer alone
        page = Page(server.server_address[1])
        page.desk = desk
        page.robot = weakref.proxy(server.RequestHandlerClass.robot)
        page.done()
        return page

    yield begin
    for server, desk, worker, listener in running:
        desk.close()
        worker.join(30)
        server.shutdown()
        listener.join(30)
        server.server_close()
        assert not worker.is_alive() and not listener.is_alive()
    running.clear()
    gc.collect()  # Python does not see that every scene takes some 100 MB


@pytest.fixture
def alive():
    """Say "here" twice a second for a page, as an open one does, until the end."""
    over = threading.Event()

    def begin(page):
        def say():
            with suppress(OSError):  # the program has ended
                while not over.wait(0.5):
                    page.ask("here")

        threading.Thread(target=say, daemon=True).start()

    yield begin
    over.set()


def events(folder, episode=None):
    lines = (folder / "logs/events.jsonl").read_text("utf-8").splitlines()
    own = map(json.loads, lines)
    return [one for one in own if episode in (None, one["episode_id"])]


@needs_camera
def test_an_episode_of_the_page_is_that_of_the_command(start, alive, tmp_path):
    """The person only presses the button. What is stored tells of no difference."""
    page = start()
    alive(page)
    page.begin("start", seed=200, condition="layout", target=None)
    view = page.done()
    result = runner.main(200, condition="layout")
    assert view["outcome"] == result["outcome"] == "success"
    assert view["bin"] == result["bin_id"]
    ids = view["episode"], result["episode_id"]
    own = (
        "episode_id",
        "wall_time",
        "photo",
    )  # the photo is in the folder of its episode
    first, second = (
        [
            {k: v for k, v in one.items() if k not in own}
            for one in events(tmp_path, name)
        ]
        for name in ids
    )
    assert first == second and len(first) > 10
    first, second = (
        json.loads((tmp_path / runner.RUNS / name / "summary.json").read_text("utf-8"))
        for name in ids
    )
    assert first | {"episode_id": ""} == second | {"episode_id": ""}


@needs_camera
def test_a_stop_in_the_carry_ends_within_half_a_second(start, alive, tmp_path):
    """In real time, until every joint is at rest. The box stays in the jaws."""
    page = start(speed=1)
    other = Page(page.port)
    alive(page)
    page.begin("start", **RUN)
    page.until(lambda view: view["stage"] == "carry" and view["t"] > 5.5)
    pressed = time.monotonic()
    assert other.ask("stop") == (200, "")
    while events(tmp_path)[-1]["event"] == "started":  # told when every joint rests
        time.sleep(0.002)
    assert time.monotonic() - pressed < 0.5
    view = page.done()
    assert (view["outcome"], view["words"]) == ("failure", "operator_stop")
    *_, interrupted, stopped, judged = events(tmp_path)
    assert {one["reason"] for one in (interrupted, stopped, judged)} == {
        "operator_stop"
    }
    assert (interrupted["event"], interrupted["stage"]) == ("interrupted", "carry")
    assert 0 < interrupted["real_s"] <= 0.5
    assert (stopped["event"], judged["outcome"]) == ("stopped", "failure")
    assert judged["fallen"] == [] and judged["safety"] == "clear"
    assert view["qpos"][15] > DESK + 0.040  # twice as high as a box on the desk
    time.sleep(0.3)
    assert page.view["qpos"] == view["qpos"]  # and it goes on by itself no more
    assert page.ask("go on")[1] == "Nothing is paused"


@needs_camera
def test_a_pause_holds_the_box_and_the_episode_is_no_success(start, alive, tmp_path):
    """The guard of the motion misses its commands after 2 s. The pause is longer."""
    page = start(speed=2)
    alive(page)
    page.begin("start", **RUN)
    page.until(lambda view: view["stage"] == "carry" and view["t"] > 5.5)
    assert page.ask("pause") == (200, "")
    held = page.until(lambda view: view["state"] == "paused")
    time.sleep(CONFIG["safety"]["stop_after_s"] + 0.5)
    assert page.view == held
    assert page.ask("start", **RUN)[1] == BUSY
    assert page.ask("pause")[1] == "The robot does not move"
    assert page.ask("go on") == (200, "")
    view = page.done()
    assert (view["outcome"], view["words"]) == ("failure", "operator_pause")
    site = CONFIG["multi_bin"]["sites_m"][view["bin"] - 6]
    assert np.hypot(*np.subtract(view["qpos"][13:15], site)) < 0.005  # in its bin
    told = {one["event"]: one for one in events(tmp_path)}
    assert 0 < told["paused"]["real_s"] <= 0.5
    assert told["paused"]["reason"] == told["judged"]["reason"] == "operator_pause"
    assert told["resumed"]["sim_time_s"] == told["paused"]["sim_time_s"]
    assert (told["judged"]["outcome"], told["judged"]["fallen"]) == ("failure", [])
    assert not {"stopped", "interrupted"} & told.keys()
    row = (tmp_path / "logs/results.csv").read_text("utf-8").splitlines()[-1]
    assert row.startswith(f"{view['episode']},failure,") and "operator_pause" in row


@needs_camera
@pytest.mark.parametrize("what", ["stop", "pause"])
def test_an_arm_that_does_not_come_to_rest_has_failed(
    start, alive, tmp_path, control, monkeypatch, what
):
    """Whatever the person wanted. The page hears it, the log tells it, and nothing else
    begins before every joint rests."""
    monkeypatch.setitem(control.SETUP, "rest_max_s", 0.06)  # it never stops so soon
    page, told = start(speed=1), []
    tell = page.desk.tell

    def listen(**view):
        told.append((view.get("state"), page.robot.turns()))
        tell(**view)

    alive(page)
    page.begin("start", **RUN)
    page.until(lambda view: view["stage"] == "carry" and view["t"] > 5.5)
    monkeypatch.setattr(page.desk, "tell", listen)
    assert page.ask(what) == (200, "")
    view = page.done()
    assert (view["outcome"], view["words"]) == ("failure", "arm_not_at_rest")
    states = [state for state, _ in told]
    assert "restless" in states and "paused" not in states
    assert ("ready", False) in told and ("ready", True) not in told
    *_, interrupted, stopped, judged = events(tmp_path)
    assert interrupted["event"] == "interrupted" and "real_s" not in interrupted
    assert {one["reason"] for one in (interrupted, stopped, judged)} == {
        "arm_not_at_rest"
    }


@needs_camera
def test_a_full_bin_is_not_exchanged_for_another(start, alive, tmp_path):
    """The seed 0 fills bin 6. Without a target the robot takes 8, the nearest one."""
    page = start()
    alive(page)
    before = page.view
    page.begin("start", **RUN | {"target": 6})
    view = page.done()
    assert (view["outcome"], view["qpos"][:6]) == ("stop", before["qpos"][:6])
    assert view["words"] == "Selected bin is occupied or obscured"
    # The page shows the full bin, not the desk from before.
    assert view["model"] == before["model"] + 1
    assert len(view["qpos"]) == len(before["qpos"]) + 7
    (told,) = events(tmp_path)
    assert (told["event"], told["asked_bin"]) == ("stopped", 6)
    page.until(lambda _: page.robot.known.bins, 10)  # for the buttons of the joints
    for target, number in ((7, 7), (None, 8)):
        page.begin("start", **RUN | {"target": target})
        view = page.done()
        assert (view["outcome"], view["bin"]) == ("success", number)
        chosen, *others = events(tmp_path, view["episode"])
        assert (chosen["event"], chosen.get("asked_bin")) == ("selected", target)
        assert not any("asked_bin" in one for one in others)


@needs_camera
def test_a_stop_before_the_arm_moves_keeps_it_there(start, alive, tmp_path):
    """The robot still takes and reads its photograph, which needs a second."""
    page = start(speed=1)
    alive(page)
    page.begin("start", **RUN)
    first = page.until(lambda view: view["state"] == "looking" and view["model"] == 2)
    assert page.ask("stop") == (200, "")
    view = page.done()
    assert (view["outcome"], view["words"]) == ("stop", "operator_stop")
    assert view["qpos"] == first["qpos"]
    (told,) = events(tmp_path)
    assert (told["event"], told["stage"]) == ("stopped", "SELECT")
    assert told["reason"] == "operator_stop"
    assert not (tmp_path / "logs/results.csv").exists()  # nothing could be judged
    page.begin("start", **RUN)  # and the next one runs
    page.until(lambda view: view["state"] == "moving")


@needs_camera
def test_a_page_that_falls_silent_stops_the_robot_for_good(start):
    page = start(speed=1)
    page.begin("start", **RUN)
    said = time.monotonic()
    view = page.done()
    assert SETUP["silent_s"] - 0.1 < time.monotonic() - said < SETUP["silent_s"] + 1
    assert (view["outcome"], view["words"]) == ("failure", "operator_lost")
    assert page.ask("here") == (200, "")  # it is there again
    assert page.ask("go on")[0] == 409
    time.sleep(0.3)
    assert page.view["qpos"] == view["qpos"]
    page.begin("start", **RUN)


@needs_camera
def test_a_page_that_is_closed_stops_the_robot(start, alive, tmp_path):
    page = start(speed=1)
    other = Page(page.port)
    alive(page)
    page.begin("start", **RUN)
    other.until(lambda view: view["state"] == "moving" and view["t"] > 1)
    left = time.monotonic()
    page.leave()
    view = other.done()
    assert time.monotonic() - left < 1
    assert (view["outcome"], view["words"]) == ("failure", "operator_lost")
    assert page.ask("start", **RUN)[1] == "The page has lost its connection"
    assert events(tmp_path)[-3]["event"] == "interrupted"


def parts(control):
    """What the program exchanges in the runner for the time of an episode."""
    bins = control.bins
    return bins.start, bins.BinRecord, bins.run, control.bin_motion.MotionGuard


@needs_camera
def test_an_episode_that_breaks_is_told_and_the_next_one_runs(
    start, alive, tmp_path, control
):
    before = parts(control)
    page = start()
    alive(page)
    (tmp_path / "logs").write_text("in the way", encoding="utf-8")
    page.begin("start", **RUN)
    view = page.done()
    assert view["outcome"] == "error" and view["words"]
    assert (tmp_path / runner.RUNS / view["episode"]).is_dir()
    assert parts(control) == before
    (tmp_path / "logs").unlink()
    page.begin("start", **RUN)
    assert page.done()["outcome"] == "success"
    assert parts(control) == before


def test_only_a_page_of_this_computer_is_heard(start):
    """The browser tells in Host and Origin which page asks. A form of another site can
    send no JSON."""
    page, stop = start(), json.dumps({"do": "stop"})
    for headers in (
        {"Origin": "http://example.com"},
        {"Origin": "null"},
        {"Origin": f"https://127.0.0.1:{PAGES}"},
        {"Origin": "http://127.0.0.1:8767"},
        {"Origin": f"{HOME}.example.com"},
        {"Host": "example.com"},
        {"Host": f"robot.example.com:{PAGES}"},
    ):
        assert send(page.port, stop, **headers)[0] == 403, headers
        for path in ("/state", "/model/1.mjb"):
            assert send(page.port, None, path, "GET", **headers)[0] == 403, headers
    for site in ("cross-site", "same-site"):  # a picture or a frame tells no Origin
        for path in ("/state", "/model/1.mjb"):
            headers = {"Origin": None, "Sec_Fetch_Site": site}
            assert send(page.port, None, path, "GET", **headers)[0] == 403, site
    for kind in ("text/plain", "application/x-www-form-urlencoded", None):
        assert send(page.port, stop, Content_Type=kind)[0] == 403, kind
    assert send(page.port, stop, method="OPTIONS")[0] == 501  # so no other page may ask
    assert page.view["stops"] == 0
    here = {"Host": f"localhost:{PAGES}", "Origin": f"http://localhost:{PAGES}"}
    own = {"Host": f"127.0.0.1:{page.port}", "Origin": None}
    for headers in ({}, here, own, {"Content_Type": "application/json; charset=utf-8"}):
        assert send(page.port, stop, **headers)[0] == 200, headers
    page.until(lambda view: view["stops"] == 4)


def test_what_is_no_command_breaks_nothing(start):
    page = start()
    for text in ("", "{", "[]", "null", '"stop"', "1", "[" * 999, b"\xff"):
        assert send(page.port, text)[0] == 400, text
    assert send(page.port, '{"do": "stop"' + " " * 1000 + "}")[0] == 404
    assert send(page.port, "{}", "/state")[0] == 404
    assert send(page.port, "{}", Content_Length="-1")[0] == 404
    for path in ("/", "/model/", "/model/9.mjb", "/model/../1.mjb", "/model/1.mjb/"):
        assert send(page.port, None, path, "GET")[0] == 404, path
    assert page.ask("start", page=["one"])[1] == "The page has lost its connection"
    assert page.ask("start", **RUN | {"seed": [0]})[0] == 409
    assert page.view["stops"] == 0
    status, model = send(page.port, None, f"/model/{page.view['model']}.mjb", "GET")
    assert status == 200 and len(model) > 100_000
    assert page.ask("stop") == (200, "")


def test_a_page_that_breaks_off_leaves_nothing_behind(start, capfd):
    """A browser closes a connection whenever it likes, also in the middle of one."""
    page = start()
    at_once = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)
    for path in ("/state", f"/model/{page.view['model']}.mjb") * 15:
        line = socket.create_connection(("127.0.0.1", page.port))
        line.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{PAGES}\r\n\r\n".encode())
        line.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, at_once)
        line.close()
    end = time.monotonic() + 20
    while page.desk.heard.keys() != {page.name}:
        assert time.monotonic() < end, len(page.desk.heard)
        time.sleep(0.01)
    assert page.ask("here") == (200, "")
    assert page.desk.over.keys() == {page.name}
    assert "Traceback" not in capfd.readouterr().err


@pytest.mark.skipif(sys.platform != "linux", reason="There is always a display")
def test_a_computer_without_graphics_tells_it(tmp_path):
    """MuJoCo ends the whole program when somebody asks it twice for a drawing."""
    script = str(ROOT / "scripts/web_control.py")
    own = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "MUJOCO_GL")}
    how = {"cwd": tmp_path, "env": own, "stdout": subprocess.PIPE}
    with subprocess.Popen(
        [sys.executable, script, "--port", "0"], stderr=subprocess.DEVNULL, **how
    ) as program:
        try:
            port = int(re.search(rb"127.0.0.1:(\d+)", program.stdout.readline())[1])
            page = Page(port)
            page.done()
            for episode in range(3):
                before = page.view["model"]
                assert page.ask("start", **RUN | {"seed": episode}) == (200, "")
                page.until(lambda view: view.get("outcome") == "error")
                assert "OpenGL" in page.done()["words"]
                assert page.view["model"] == before  # it did not even begin
                page.ask("press", press=2 * episode + 1, joint="gripper", way=1)
                page.until(lambda view: view.get("outcome") == "")
                page.done()
            low = {"joint": "shoulder_lift", "way": 1, "press": 9}
            while page.view["words"] != UNSEEN:  # it comes down as far as it may
                page.ask("press", **low)
                time.sleep(0.05)
        finally:
            program.kill()


@needs_camera
def test_a_button_turns_its_joint_while_it_is_held(start):
    page = start(speed=1)
    before = page.view["qpos"]
    button = {"press": 1, "joint": "shoulder_pan", "way": -1}
    page.begin("press", **button)
    begun = time.monotonic()
    while time.monotonic() - begun < 1:
        time.sleep(0.05)
        assert page.ask("press", **button) == (200, "")
    assert page.ask("let go", press=1) == (200, "")
    let_go = time.monotonic()
    view = page.done()
    assert time.monotonic() - let_go < 0.5
    turned = np.subtract(view["qpos"], before)[:6]
    assert turned[0] == pytest.approx(-SETUP["turn_rad_s"], abs=0.1)
    assert abs(turned[1:]).max() < 0.02
    time.sleep(0.3)
    assert page.view["qpos"] == view["qpos"]
    # The page says nothing more. So the arm turns for the shortest time that there is.
    while page.view["state"] != "turning":  # the robot looks at the desk before it
        assert page.ask("press", **button | {"press": 2}) == (200, "")
        time.sleep(0.02)
    more = view["qpos"][0] - page.done()["qpos"][0]
    assert 0 < more < SETUP["turn_rad_s"] * (SETUP["press_s"] + 0.2)
    assert page.ask("press", **button | {"press": 2})[1] == OVER


# The arm by hand, without a page. Only these tests ask where everything really is.


class Holding:
    """A person who holds a button until the arm stops by itself, or for a while."""

    clock, closed = staticmethod(time.monotonic), False

    def __init__(self, view):
        self.view, self.left = view, None

    def tell(self, **view):
        self.view |= view

    def wish(self):
        return None, None

    def held(self):
        if self.left is None:
            return True
        self.left -= 1
        return self.left >= 0

    def release(self):
        pass


@pytest.fixture(scope="module")
def ready():
    """The robot as the program shows it first, and what its camera sees then."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import web_control

        robot = web_control.Robot(Holding({}), 0)
        robot.prepare()
    yield robot, robot.known
    robot.close()
    gc.collect()


@pytest.fixture
def arm(ready, control):
    """The robot before anybody has touched a button."""
    robot, first = ready
    robot.data, robot.desk = control.bins.start(robot.model), Holding({})
    robot.known, robot.restless = control.KnownDesk(first.area), False
    vars(robot.known).update(vars(first) | {"arm": None})
    return robot


@pytest.fixture
def robot(control, tmp_path, monkeypatch):
    """Another one, for episodes without a page. They are stored in an empty folder."""
    monkeypatch.chdir(tmp_path)
    robot = control.Robot(Holding({"state": "ready"}), 0)
    yield robot
    robot.close()
    del robot
    gc.collect()


def tip(robot):
    return robot.data.site("gripperframe").xpos.copy()


def touches(robot):
    """What the arm really touches: pairs of a part of it and of something else."""
    model, pairs = robot.model, set()
    arm = {model.body("arm_mount").id}
    for body in range(model.nbody):  # what it carries comes behind it
        if model.body_parentid[body] in arm:
            arm.add(body)
    for contact in robot.data.contact:
        bodies = (model.geom_bodyid[geom] for geom in contact.geom)
        one, other = sorted(bodies, key=lambda body: body not in arm)
        if one in arm:
            pairs.add((model.body(one).name, model.body(other).name))
    return pairs


def is_box(name):
    return name in ("box", "support") or name.startswith("stored_")


def boxes(robot):
    """Where the boxes really are."""
    names = (robot.model.geom(i).name for i in range(robot.model.ngeom))
    return {name: robot.data.geom(name).xpos.copy() for name in names if is_box(name)}


def shift(robot, before):
    """How far the box that has moved most is from there."""
    now = boxes(robot)
    return max(np.linalg.norm(now[name] - place) for name, place in before.items())


def put(robot, xy, height, gap, heading=0.0):
    """The hand looks down there, as if somebody had turned the arm that way."""
    from pick_poc import waypoint

    pick = sys.modules["multi_bin"].pick
    there, area = [*xy, DESK + height], robot.known.area
    angles = waypoint(pick.arm_model(pick.READY), there, heading, gap, workspace=area)
    robot.data.qpos[:6] = robot.data.ctrl[:] = angles
    mj.mj_forward(robot.model, robot.data)


def turn(robot, joint, way, periods=None):
    """The words of the program at the end."""
    robot.desk.left = periods
    robot.turn(joint, way)
    return robot.desk.view["words"]


def test_only_the_newest_two_scenes_stay(arm):
    """A page may still load the last one. Each takes the memory of a whole model."""
    for _ in range(3):
        arm.take(arm.model, arm.data)
        assert list(arm.scenes) == [arm.scene - 1, arm.scene]


ENDS = ("End of the joint", "End of the workspace")
WAYS = [(joint, way) for joint in range(6) for way in (-1, 1)]
UNSEEN = "The camera has not shown what stands there"


@needs_camera
@pytest.mark.parametrize(("joint", "way"), WAYS)
def test_a_button_that_is_held_too_long_stops_before_the_arm_is_wrong(arm, joint, way):
    words = turn(arm, joint, way)
    assert words in ENDS or words.startswith("Touches the ")
    assert arm.known.area.contains(tip(arm))
    assert not touches(arm)
    low, high = arm.model.actuator_ctrlrange[joint]
    assert low <= arm.data.ctrl[joint] <= high
    # It is not caught there. The other button takes it back.
    before = arm.data.qpos[joint]
    assert turn(arm, joint, -way, 5) == ""
    assert (arm.data.qpos[joint] - before) * -way > 0.02


def presses(robot, chance, count, monkeypatch):
    """Many buttons one after another, as a person would try to reach something. What
    the program says, and what the arm has touched meanwhile."""
    said, wrong, inside = set(), [], []
    for _ in range(count):
        joint, way = WAYS[chance.integers(len(WAYS))]
        before, holds = touches(robot), robot.known.held is not None
        may = {"gripper", "moving_jaw_so101_v1"} if holds or joint == 5 else ()

        def look(before=before, may=may, press=(joint, way)):
            inside.append(robot.known.area.contains(tip(robot)))
            for part, thing in touches(robot) - before:
                if not (part in may and is_box(thing)):
                    wrong.append((press, part, thing))

        monkeypatch.setattr(robot, "pace", look)
        said.add(turn(robot, joint, way, int(chance.integers(1, 60))))
    assert all(inside) and len(inside) > 100
    return said, wrong


@needs_camera
@pytest.mark.parametrize("seed", range(12))
def test_no_row_of_buttons_brings_the_arm_out_of_its_place(arm, seed, monkeypatch):
    before = boxes(arm)
    said, wrong = presses(arm, np.random.default_rng(seed), 40, monkeypatch)
    assert not wrong
    assert len(said) > 1, "it has met nothing"
    assert shift(arm, before) < 0.001


@needs_camera
@pytest.mark.parametrize("seed", range(1010, 1016))
def test_nor_does_it_after_an_episode(robot, monkeypatch, seed):
    """Everything stands elsewhere, and somebody stops the robot at any moment."""
    chance = np.random.default_rng(seed)
    stop_at(robot, chance.uniform(1.5, 8.2), monkeypatch)
    robot.episode(seed, "layout", None)
    robot.look()
    robot.desk.wish = lambda: (None, None)
    _, wrong = presses(robot, chance, 40, monkeypatch)
    assert not wrong


def stop_at(robot, seconds, monkeypatch):
    """Somebody stops the next episode at this moment."""

    def wish():
        late = robot.data and robot.data.time >= seconds
        return ("operator_stop", 0.0) if late else (None, None)

    monkeypatch.setattr(robot.desk, "wish", wish)


# The hand comes down behind the tower and turns towards it.
BEHIND_THE_TOWER = ((1, 1, 4), (2, -1, 2), (3, 1, 9), (0, 1, 2))


@needs_camera
def test_the_hand_pushes_no_box_away(arm):
    before = boxes(arm)
    for joint, way, seconds in BEHIND_THE_TOWER:
        words = turn(arm, joint, way, round(seconds / 0.02))
    assert words == "Touches the box"
    assert not touches(arm) and shift(arm, before) < 0.0005  # they settle


@needs_camera
def test_the_arm_knows_what_the_camera_has_shown_and_not_the_truth(arm):
    """Somebody clears the desk behind its back. A real robot would not know it either,
    and stops where the tower was."""
    for name in ("box", "support"):
        arm.data.joint(name + "_free").qpos[:3] = 5, 5, 1
    mj.mj_forward(arm.model, arm.data)
    for joint, way, seconds in BEHIND_THE_TOWER:
        words = turn(arm, joint, way, round(seconds / 0.02))
    assert words == "Touches the box"
    # The other way round: it does not know of a box that has come since then.
    arm.known.boxes, arm.known.arm = {}, None
    assert turn(arm, 0, 1, 40) == ""


def lowest(robot):
    """How far the lowest part of the arm is above the desk, without its foot."""
    model, data, low = robot.model, robot.data, []
    for geom in range(model.ngeom):
        body = model.geom_bodyid[geom]
        if not model.geom_contype[geom] or body <= model.body("shoulder").id:
            continue
        if model.body_rootid[body] == model.body("arm_mount").id:
            turned = data.geom_xmat[geom].reshape(3, 3)[2]
            middle, half = model.geom_aabb[geom].reshape(2, 3)
            low.append(data.geom_xpos[geom, 2] + turned @ middle - abs(turned) @ half)
    return min(low) - DESK


def test_without_a_photograph_the_arm_stays_above_everything(arm, control):
    """Two boxes stand on each other, and nothing is higher."""
    arm.known = control.KnownDesk(arm.known.area)
    said = [turn(arm, joint, way, 400) for joint, way, _ in BEHIND_THE_TOWER]
    assert UNSEEN in said
    assert lowest(arm) > 2 * CONFIG["pick_place"]["box_size_m"][2]
    assert turn(arm, 1, -1, 10) == ""  # it may always rise


@needs_camera
def test_a_bin_that_was_not_seen_as_empty_is_full(arm):
    """The open hand comes down over bin 8, with another place for each of the two."""
    deep = {}
    for empty in (True, False):
        arm.known.empty, arm.known.arm = (6, 7, 8) if empty else (6, 7), None
        put(arm, arm.known.bins[8], 0.085, 0.5)
        assert turn(arm, 1, 1) == "Touches the bin 8"
        assert not touches(arm)
        deep[empty] = tip(arm)[2] - DESK
    assert deep[True] < deep[False] - 0.01
    # The tip lies in the jaws. They end some millimetres below it.
    assert deep[False] > CONFIG["bin_floor_height_m"] + 0.040


@needs_camera
def test_opening_jaws_push_no_box_away_and_closing_ones_may_touch_it(arm):
    """The moving jaw stands beside the tower, and opens towards it."""
    before, (x, y, _) = boxes(arm), boxes(arm)["box"]
    put(arm, (x, y + 0.075), 0.060, 0.2, -np.pi / 2)
    assert turn(arm, 5, 1) == "Touches the box"
    assert not touches(arm) and shift(arm, before) < 0.0005
    put(arm, (x - 0.007, y), 0.062, 0.9)  # both jaws around the box
    assert turn(arm, 4, 1) == "Touches the box"
    assert not touches(arm) and shift(arm, before) < 0.0005
    assert turn(arm, 5, -1) == "Something is in the way"
    assert arm.known.held and len(arm.known.boxes) == 1
    assert turn(arm, 5, 1, 20) == ""
    assert not arm.known.held and len(arm.known.boxes) == 2
    assert believed(arm) < 0.004


@needs_camera
def test_a_box_that_a_jaw_has_pushed_stands_elsewhere(arm):
    """Nobody takes it. The open jaws stand around it, and one of them closes a bit."""
    before, (x, y, _) = boxes(arm), boxes(arm)["box"]
    put(arm, (x - 0.012, y), 0.062, 0.9)
    while shift(arm, before) < 0.006:
        assert turn(arm, 5, -1, 1) == ""
    assert not arm.known.held
    assert believed(arm) < 0.0025
    assert turn(arm, 5, 1, 20) == ""
    pushed = boxes(arm)
    for joint, way in WAYS[:10]:  # and no other joint may push it any farther
        put(arm, (x - 0.012, y), 0.062, 0.9)
        turn(arm, joint, way, 20)
        assert shift(arm, pushed) < 0.0005, (joint, way)


def believed(robot):
    """How far the robot is wrong about the place of a box that it thinks it knows."""
    truth, known = boxes(robot), robot.known
    places = {name: box.middle for name, box in known.boxes.items()}
    if known.held:
        hand, (name, middle, _) = robot.data.body("gripper"), known.held
        places[name] = hand.xpos + hand.xmat.reshape(3, 3) @ middle
    names = {"box": "box", "lower box": "support"}
    return max(np.linalg.norm(at - truth[names[n]]) for n, at in places.items())


@needs_camera
@pytest.mark.parametrize(
    ("seconds", "stage", "held", "standing"),
    [
        (3.9, "descend", False, 2),
        (4.55, "hold", True, 1),
        (5.0, "lift", True, 1),
        (6.0, "carry", True, 1),
        (6.9, "lower", True, 1),
        (7.2, "release", False, 2),
        (7.6, "retreat", False, 2),
        (99, "settle", False, 2),
    ],
)
def test_after_an_episode_the_robot_knows_what_it_has_done(
    robot, monkeypatch, seconds, stage, held, standing
):
    """The box is on the tower, in its jaws or in the bin that it has chosen. In the
    jaws it hangs some millimetres lower than they took it."""
    stop_at(robot, seconds, monkeypatch)
    robot.episode(1003, "layout", None)
    known = robot.known
    assert robot.record.stage == stage
    assert (known.held is not None, len(known.boxes)) == (held, standing)
    assert not known.lost and believed(robot) < SETUP["slip_m"]
    if stage in ("release", "retreat", "settle"):
        spot = known.boxes["box"].place
        assert np.linalg.norm(spot - known.bins[robot.record.bin_id]) < 0.001


@needs_camera
def test_after_an_episode_that_went_wrong_nobody_knows_where_the_boxes_are(
    robot, control, monkeypatch
):
    """It ends in the middle of a movement. The arm still comes to rest before anything
    else begins."""
    begun, really = [], control.MotionGuard.check

    def check(guard, *more):
        if robot.data.time > 5.8:
            begun.append(robot.turns())
            raise control.MotionError("command_timeout")
        really(guard, *more)

    monkeypatch.setattr(control.MotionGuard, "check", check)
    robot.episode(0, "fixed", None)
    assert robot.desk.view["words"] == "command_timeout"
    assert begun == [True] and not robot.turns()
    assert robot.known.lost and robot.known.held
    assert turn(robot, 0, 1, 10) == UNSEEN
    before = tip(robot)[2]
    assert turn(robot, 1, -1, 10) == "" and tip(robot)[2] > before + 0.01


@pytest.fixture(scope="module")
def stopped(tmp_path_factory):
    """The robot after a stop in the carry, with the box in its jaws, and its state."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        patch.chdir(tmp_path_factory.mktemp("stopped"))
        import web_control

        robot = web_control.Robot(Holding({"state": "ready"}), 0)
        stop_at(robot, 5.35, patch)
        robot.episode(0, "fixed", None)
        assert robot.desk.view["words"] == "operator_stop"
    kind = mj.mjtState.mjSTATE_INTEGRATION
    state = np.empty(mj.mj_stateSize(robot.model, kind))
    mj.mj_getState(robot.model, robot.data, state, kind)
    yield robot, state, dict(vars(robot.known))
    robot.close()


@pytest.fixture
def carrying(stopped):
    robot, state, known = stopped
    mj.mj_setState(robot.model, robot.data, state, mj.mjtState.mjSTATE_INTEGRATION)
    mj.mj_forward(robot.model, robot.data)
    robot.desk, robot.restless = Holding({}), False
    vars(robot.known).update(known | {"arm": None})
    return robot


@needs_camera
def test_a_stop_while_the_robot_looks_again_moves_nothing(robot, control, monkeypatch):
    """The first grasp counts as empty and has pushed the box. Somebody stops the robot
    at the second photograph, which shows where the box is now."""
    first, at = [True], []
    really, read = control.bin_motion._empty_hand, control.bins.bin_capture.read

    def looks(renderer, data, key, number):
        if number == 2:
            robot.desk.wish = lambda: ("operator_stop", 0.0)
            data.joint("box_free").qpos[0] += 0.010
            mj.mj_forward(robot.model, data)
            at.append(data.time)
        return read(renderer, data, key, number)

    def empty(data):
        return first.pop() if first else really(data)

    monkeypatch.setattr(control.bin_motion, "_empty_hand", empty)
    monkeypatch.setattr(control.bins.bin_capture, "read", looks)
    robot.episode(0, "fixed", None)
    assert robot.desk.view["words"] == "operator_stop"
    assert at == [robot.data.time]
    assert believed(robot) < 0.002


def drift(robot, seconds=0.3):
    """How far the arm still turns when nobody touches a button, in radians."""
    before = robot.data.qpos[:6].copy()
    for _ in range(round(seconds / robot.model.opt.timestep)):
        mj.mj_step(robot.model, robot.data)
    return abs(robot.data.qpos[:6] - before).max()


@needs_camera
def test_an_arm_that_was_stopped_stays_where_it_is(carrying):
    assert drift(carrying) < 0.002


@needs_camera
@pytest.mark.parametrize(("joint", "way"), [(2, 1), (5, -1)])
def test_an_arm_that_something_blocks_stores_no_jump(carrying, joint, way, monkeypatch):
    """The box in the jaws meets the bin, which nobody has foreseen here, and the jaws
    meet the box. A target that ran on would move the arm later, when nobody holds the
    button."""
    monkeypatch.setattr(carrying.known, "objection", lambda *_: "")
    assert turn(carrying, joint, way) == "Something is in the way"
    assert drift(carrying) < 0.005
    assert turn(carrying, 0, -1, 10) == ""  # the other joints still turn
    before = carrying.data.qpos[:5].copy()
    turn(carrying, 5, 1, 15)  # the box comes free
    assert carrying.data.qpos[5] > 0.1 and drift(carrying) < 0.02
    assert abs(carrying.data.qpos[:5] - before).max() < 0.02


@needs_camera
def test_a_box_in_the_jaws_can_be_carried_by_hand(carrying, control, monkeypatch):
    before = carrying.data.geom("box").xpos.copy()
    assert turn(carrying, 0, -1, 25) == ""
    assert 0.02 < np.linalg.norm(carrying.data.geom("box").xpos - before) < 0.05
    assert carrying.data.geom("box").xpos[2] == pytest.approx(before[2], abs=0.005)
    assert carrying.known.held and believed(carrying) < SETUP["slip_m"]
    # Nobody could tell how high its mark is, so no photograph is read.
    monkeypatch.setattr(control.bins, "sense", lambda *_: pytest.fail("It was read"))
    carrying.look()


@needs_camera
def test_the_jaws_keep_the_box_while_other_joints_turn(carrying):
    """They press it all the time, as they do in an episode. Otherwise it slips out
    little by little."""
    for way in (-1, 1) * 5:
        assert turn(carrying, 1, way, 30) == ""
    assert carrying.known.held
    assert believed(carrying) < SETUP["slip_m"] + SETUP["clear_m"]
    assert drift(carrying) < 0.005  # and they store no jump


def farther(robot):
    """From above the lower box to the free desk behind it."""
    assert turn(robot, 2, -1, 80) == ""


@needs_camera
def test_the_box_in_the_jaws_meets_nothing_either(carrying):
    """It hangs lower than the hand. The arm comes down with it, first over the lower
    box and then behind it."""
    for go, thing, low in ((None, "lower box", 0.040), (farther, "desk", 0.0)):
        if go:
            go(carrying)
        others = {name: at for name, at in boxes(carrying).items() if name != "box"}
        assert turn(carrying, 1, 1) == f"Touches the {thing}"
        assert shift(carrying, others) < 0.0001
        gap = carrying.data.geom("box").xpos[2] - DESK - 0.020 - low
        assert SETUP["clear_m"] < gap < SETUP["clear_m"] + SETUP["slip_m"] + 0.005
        turn(carrying, 1, -1, 25)


@needs_camera
def test_a_box_that_falls_from_the_hand_may_lie_anywhere(carrying):
    """From there on the arm may only rise, until it is above everything."""
    farther(carrying)
    turn(carrying, 1, 1)
    turn(carrying, 1, -1, 8)
    turn(carrying, 5, 1, 15)
    assert carrying.known.lost and not carrying.known.held
    for joint, way in ((0, 1), (0, -1), (1, 1), (2, 1), (4, 1), (5, 1)):
        before = tip(carrying)
        assert turn(carrying, joint, way, 5) == UNSEEN, (joint, way)
        assert np.linalg.norm(tip(carrying) - before) < 0.0005
    assert turn(carrying, 1, -1, 40) == ""
    assert lowest(carrying) > 2 * CONFIG["pick_place"]["box_size_m"][2]
    assert turn(carrying, 0, -1, 60) == ""
    carrying.look()  # now the camera sees the box, which stands on the desk
    assert not carrying.known.lost and believed(carrying) < 0.002
    assert turn(carrying, 1, 1, 20) == ""


@needs_camera
def test_the_camera_finds_a_box_that_was_put_down(carrying):
    """The arm comes down as far as it may, and then the robot knows where the box is.
    Somebody pushes it later. The next photograph shows that, too."""
    farther(carrying)
    assert turn(carrying, 1, 1) == "Touches the desk"
    turn(carrying, 5, 1, 15)
    assert not carrying.known.held and not carrying.known.lost
    assert believed(carrying) < 0.010
    for joint in (1, 0):
        assert turn(carrying, joint, -1, 60) == ""
    carrying.data.joint("box_free").qpos[0] += 0.010
    mj.mj_forward(carrying.model, carrying.data)
    carrying.look()
    assert believed(carrying) < 0.002


@needs_camera
def test_a_photograph_of_the_tower_finds_both_boxes(arm):
    """Only the upper one has a mark, but something has to carry it. Once both have
    moved, and once the robot knows nothing of them."""
    for lost in ((), ("box", "lower box")):
        for name in ("box", "support"):
            arm.data.joint(name + "_free").qpos[1] += 0.025
        mj.mj_forward(arm.model, arm.data)
        arm.known.lose(*lost)
        arm.look()
        assert len(arm.known.boxes) == 2 and not arm.known.lost
        assert believed(arm) < 0.002


@needs_camera
def test_who_takes_both_boxes_at_once_can_still_leave(arm):
    """The wide open hand comes down so far that the jaws meet the lower box as well.
    Nobody knows then whether it comes along."""
    x, y, _ = boxes(arm)["box"]
    put(arm, (x - 0.007, y), 0.085, 1.2)
    assert turn(arm, 1, 1) == "Touches the box"
    assert turn(arm, 5, -1) == "Something is in the way"
    assert arm.known.held and arm.known.lost == {"lower box"}
    before = tip(arm)[2]
    assert turn(arm, 1, -1, 40) == "" and tip(arm)[2] > before + 0.020


@needs_camera
@pytest.mark.parametrize("ends", ["held", "wish"])
def test_nothing_turns_any_more_when_the_button_is_let_go(arm, monkeypatch, ends):
    """Nor after a stop. At that moment the arm meets something that nobody foresaw."""
    at, over = [], {"held": lambda: False, "wish": lambda: ("operator_stop", 0.0)}

    def pace():
        if touches(arm) and not at:
            setattr(arm.desk, ends, over[ends])
            at.append(arm.data.ctrl.copy())

    monkeypatch.setattr(arm.known, "objection", lambda *_: "")
    monkeypatch.setattr(arm, "pace", pace)
    turn(arm, 1, 1)
    assert (arm.data.ctrl == at[0]).all()


@needs_camera
def test_an_arm_that_meets_something_unforeseen_stops_there(arm, monkeypatch):
    """Its joints tell it: one of them does not follow. It does not turn back by itself,
    because nobody has asked for that."""
    angles = []
    monkeypatch.setattr(arm.known, "objection", lambda *_: "")
    monkeypatch.setattr(arm, "pace", lambda: angles.append(arm.data.qpos[1]))
    assert turn(arm, 1, 1) == "Something is in the way"
    assert max(angles) - arm.data.qpos[1] < 0.01
    assert abs(arm.data.ctrl - arm.data.qpos[:6]).max() < 2 * SETUP["full_force_rad"]
    assert drift(arm) < 0.005


def test_a_joint_that_turns_round_is_not_at_rest(arm, control, monkeypatch):
    """It is slow for a moment and then fast again. The time that is told ends when it
    has come to rest for good, and not when the robot is sure of that."""
    dt, tail = arm.model.opt.timestep, SETUP["rest_s"]
    fast, slow = [1.0] * round(0.6 * tail / dt), [0.0] * 2
    speeds = [*fast, *slow, *fast, *slow, *fast]
    end = arm.data.time + len(speeds) * dt

    def step(model, data):
        data.time += dt
        data.qvel[0] = speeds.pop(0) if speeds else 0.0

    monkeypatch.setattr(control.mj, "mj_step", step)
    arm.desk.clock = lambda: arm.data.time
    assert arm.rest(lambda *_: None, "") == pytest.approx(end + dt, abs=dt / 2)
    assert arm.data.time == pytest.approx(end + dt + tail, abs=1.5 * dt)


def test_an_arm_that_still_turns_is_not_at_rest(arm, control, monkeypatch):
    """However long somebody waits for it."""

    def step(model, data):
        data.time += model.opt.timestep
        data.qvel[3] = 1.5 * SETUP["rest_rad_s"]

    monkeypatch.setattr(control.mj, "mj_step", step)
    begun = arm.data.time
    assert arm.rest(lambda *_: None, "") is None
    waited = pytest.approx(SETUP["rest_max_s"], abs=2 * arm.model.opt.timestep)
    assert arm.data.time - begun == waited


def test_a_joint_that_goes_on_after_its_button_is_told(arm, control, monkeypatch):
    """And the robot waits until it rests."""
    monkeypatch.setitem(control.SETUP, "rest_max_s", 0.06)
    states, tell = [], arm.desk.tell

    def listen(**view):
        states.append(view.get("state"))
        tell(**view)

    monkeypatch.setattr(arm.desk, "tell", listen)
    assert turn(arm, 0, 1, 20) == "The arm does not come to rest"
    assert "restless" in states and not arm.turns() and not arm.restless


def test_a_robot_that_breaks_says_so(control, monkeypatch):
    robot = control.Robot(Holding({}))
    monkeypatch.setattr(robot, "prepare", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        robot.work()
    words = "ZeroDivisionError: division by zero"
    assert robot.desk.view == {"state": "broken", "words": words}


def test_the_robot_does_not_hurry_after_something_has_held_it_up(arm, monkeypatch):
    """A second photograph takes a second, and so may a busy computer."""
    monkeypatch.setattr(arm, "speed", 1)
    arm.waited, arm.begun = 0.0, time.monotonic() - arm.data.time - 1.5
    arm.pace()
    begun = time.monotonic()
    for _ in range(20):
        arm.data.time += arm.model.opt.timestep
        arm.pace()
    assert time.monotonic() - begun > 0.07  # of 0.1 s


def test_the_buttons_turn_as_their_words_say(arm, control):
    """Left and right are those of a person behind the robot, which looks along x."""
    page = (ROOT / "web/pages/src/control/words.js").read_text(encoding="utf-8")
    line = r'\["(\w+)", "[^"]+", \["([^"]+)", (-?1)\], \["([^"]+)", (-?1)\]\]'
    found = re.findall(line, page)
    assert [name for name, *_ in found] == list(control.JOINTS)
    ways = {(name, a): int(b) for name, *both in found for a, b in (both[:2], both[2:])}

    def far(data, one, other):
        return np.linalg.norm(
            data.site("gripperframe").xpos - data.body(one).xpos[other]
        )

    def hand(data):
        return data.site("gripperframe").xmat.reshape(3, 3)

    up, every = np.array([0, 0, 1]), slice(None)
    measures = {  # what a button makes larger, and its opposite smaller
        ("shoulder_pan", "왼쪽", "오른쪽"): lambda a, b: tip_of(b)[1] - tip_of(a)[1],
        ("shoulder_lift", "세우기", "숙이기"): lambda a, b: (
            (tip_of(b) - tip_of(a)) @ up
        ),
        ("elbow_flex", "펴기", "접기"): lambda a, b: (
            far(b, "upper_arm", every) - far(a, "upper_arm", every)
        ),
        ("wrist_flex", "들기", "숙이기"): lambda a, b: (tip_of(b) - tip_of(a)) @ up,
        # Seen from above, the hand turns to the left.
        ("wrist_roll", "왼쪽", "오른쪽"): lambda a, b: (hand(b) @ hand(a).T)[1, 0],
        ("gripper", "벌리기", "오므리기"): lambda a, b: jaw(b) - jaw(a),
    }

    away = np.full(2, 9.0)

    def tip_of(data):
        return data.site("gripperframe").xpos

    def jaw(data):
        middle = data.body("moving_jaw_so101_v1").xipos
        return np.linalg.norm(tip_of(data) - middle)

    for (name, more, less), measure in measures.items():
        for words, sign in ((more, 1), (less, -1)):
            # The hand looks down in front of the robot, as before a grasp. Nothing else
            # is there.
            arm.data = control.bins.start(arm.model)
            arm.known.see(control.bins.Observation(away, 0.0, {6: away}, ()))
            for joint, angle in enumerate((0, -0.4, 0.6, 1.2, 1.57, 0.4)):
                arm.data.qpos[joint] = arm.data.ctrl[joint] = angle
            mj.mj_forward(arm.model, arm.data)
            before = mj.MjData(arm.model)
            before.qpos[:] = arm.data.qpos
            mj.mj_forward(arm.model, before)
            turn(arm, control.JOINTS.index(name), ways.pop((name, words)), 10)
            assert sign * measure(before, arm.data) > 0.001, (name, words)
    assert not ways


def test_the_pages_ask_where_the_program_listens():
    """And one page says often enough that it is there and that a button is held."""
    pages = ROOT / "web/pages"
    plugin, setup, robot = (
        (pages / name).read_text(encoding="utf-8")
        for name in ("plugins.js", "vite.config.js", "src/control/robot.js")
    )
    assert f"robot = (port = {SETUP['port']})" in plugin
    assert f"port: {SETUP['pages_port']}" in setup and SETUP["pages_port"] == PAGES
    (here,), (again,) = (
        re.findall(rf"const {name} = (\d+);", robot) for name in ("HERE", "PRESS")
    )
    assert 2 * int(here) < 1000 * SETUP["silent_s"]
    assert 2 * int(again) < 1000 * SETUP["press_s"]


@pytest.mark.skipif(sys.platform == "win32", reason="No Ctrl+C for one program alone")
@needs_camera
def test_ctrl_c_stops_the_robot_and_keeps_the_record(alive, tmp_path):
    """Somebody ends the program while the arm carries the box."""
    script = str(ROOT / "scripts/web_control.py")
    how = {"cwd": tmp_path, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    with subprocess.Popen([sys.executable, script, "--port", "0"], **how) as program:
        try:
            port = int(re.search(rb"127.0.0.1:(\d+)", program.stdout.readline())[1])
            page = Page(port)
            alive(page)
            page.done()
            page.begin("start", **RUN)
            page.until(lambda view: view["state"] == "moving" and view["t"] > 1)
            program.send_signal(signal.SIGINT)
            _, errors = program.communicate(timeout=30)
        finally:
            program.kill()
    assert program.returncode == 0 and b"Traceback" not in errors
    assert events(tmp_path)[-1]["reason"] == "operator_stop"
    assert list((tmp_path / runner.RUNS).glob("*/summary.json"))
