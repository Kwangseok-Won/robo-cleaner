"""Let a person start, pause and stop the simulated robot from a page in a browser.

    uv run --locked python scripts/web_control.py
    npm run dev --prefix web/pages   # in another terminal, then open control.html

The page only asks. This program decides, and only it moves the robot. An episode is the
one of `robo-cleaner`: the same photograph, plan, guard and judge, and the same logs, so
the log page shows it afterwards. It takes as long as the real arm would need, or nobody
could step in. docs/web_pages.md tells how to use the page.

The rules of docs/roadmap.md for stage 2-2:

- Everybody may stop the robot at any time. Every stop has a number. A command names the
  newest one that its page knows, so what was sent before a stop moves nothing after it.
- One page moves the robot at a time. When that page falls silent, the robot stops.
- A joint turns only while its button is held. The page says so again and again, and the
  arm waits for the next press when it does not hear that in time.
- Before a joint turns, this program looks where the arm would be: inside the workspace
  (R-05), within the joint limits and clear of all that the camera has shown. The rules
  for that are in known_desk.py. Only the judge of an episode knows where things are.
- Only pages of this computer may send commands.

To stop or to pause, the targets stay where they are. The servos hold them, and the box
stays in the jaws. Nothing else begins before every joint rests. This is no emergency
stop. That one has to cut the power, whatever the software does.
"""

import argparse
import json
import os
import secrets
import threading
import time
from contextlib import contextmanager, suppress
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import bin_motion
import cv2
import mujoco as mj
import multi_bin as bins
import numpy as np
from bin_guard import MotionError, MotionGuard, StartError
from bin_record import BinRecord
from known_desk import JOINTS, LOWER, SETUP, UPPER, KnownDesk
from pick_poc import PERIOD, Workspace

from robo_cleaner import run as runner

# Reasons in the log. Someone has stopped the robot, its page has fallen silent, or it
# went on after a pause.
STOPPED, LOST, PAUSED = "operator_stop", "operator_lost", "operator_pause"
UNREST = "arm_not_at_rest"  # a failure of the arm: it was stopped, but it still turns
IN_THE_BIN = ("release", "retreat", "settle")  # the stages after the box was put down


class RefusedError(Exception):
    """A command that moves nothing, and why. web/pages/src/control/words.js has the
    words for the person who gave it."""


class Desk:
    """What pages have asked for, and what they are told. All threads share it."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.news = threading.Condition()
        self.heard = {}  # for every page that is there, when it was last heard
        self.over = {}  # and the number of its last button that is not held any more
        self.holder = None  # the page that moves the robot
        self.stops = 0
        self.asked = None  # a stop or a pause that waits: reason and time
        self.job = None  # what the robot shall do next
        self.busy = False  # whether the robot does something
        self.press = None  # the button that is held: its page, number and end
        self.closed = False
        self.version = 0
        self.view = {"state": "starting", "stage": "", "t": 0.0, "words": ""}

    def tell(self, **view):
        """Every page gets the newest view, and not every one before it."""
        with self.news:
            self.view |= view
            self.version += 1
            self.news.notify_all()

    # For the pages

    def join(self):
        with self.news:
            page = secrets.token_hex(8)
            self.heard[page], self.over[page] = self.clock(), 0
            return page

    def leave(self, page):
        """Its connection is gone. The robot does not wait until it is missed."""
        with self.news:
            del self.heard[page]
            if page == self.holder:
                self._stop(LOST)
            del self.over[page]

    def _stop(self, reason):
        """The first reason counts, but every stop makes older commands worthless."""
        self.stops += 1
        self.job = None
        self.release()
        if self.busy and (not self.asked or self.asked[0] == "pause"):
            self.asked = reason, self.clock()
        self.holder = None
        self.version += 1
        self.news.notify_all()

    def ask(self, command):
        """Do what a page wants, or refuse it. The value goes back to the page."""
        what, page = command.get("do"), command.get("page")
        with self.news:
            if self.closed:
                raise RefusedError("The program is about to end")
            self._notice()
            if what == "stop":  # from everybody, whatever else the command says
                self._stop(STOPPED)
                return {"stops": self.stops}
            if not isinstance(page, str) or page not in self.heard:
                raise RefusedError("The page has lost its connection")
            self.heard[page] = self.clock()
            if what == "here":
                return {}
            act = isinstance(what, str) and {
                "start": self._start,
                "pause": self._pause,
                "go on": self._go_on,
                "press": self._press,
                "let go": self._let_go,
            }.get(what)
            if not act:
                raise RefusedError("Unknown command")
            if what != "let go":  # this one moves nothing, so its number always counts
                if command.get("stops") != self.stops:
                    raise RefusedError("Stopped in the meantime")
                if self.holder not in (None, page):
                    raise RefusedError("Another page moves the robot")
            act(command)
            self.news.notify_all()
            return {"stops": self.stops}

    def _notice(self):
        """What is over by now stays over. A page that was silent for too long may be
        heard again before the robot has looked at the time, and so may a button."""
        now = self.clock()
        if self.holder and now - self.heard[self.holder] > SETUP["silent_s"]:
            self._stop(LOST)
        if self.press and now >= self.press[2]:
            self.release()

    def _ready(self):
        if self.view["state"] != "ready" or self.busy or self.job:
            raise RefusedError("The robot is still busy")

    def _start(self, command):
        self._ready()
        seed, target = command.get("seed"), command.get("target")
        if type(seed) is not int or not 0 <= seed <= 999_999:
            raise RefusedError("The seed has to be from 0 to 999999")
        if command.get("condition") not in ("fixed", "layout"):
            raise RefusedError("Unknown layout")
        if target is not None and (
            type(target) is not int or target not in bins.BIN_IDS
        ):
            raise RefusedError("Unknown bin")
        self.holder = command["page"]
        self.job = partial(
            Robot.episode, seed=seed, condition=command["condition"], target=target
        )

    def _pause(self, command):
        if self.view["state"] != "moving":
            raise RefusedError("The robot does not move")
        if not self.asked:
            self.asked = "pause", self.clock()

    def _go_on(self, command):
        if self.view["state"] != "paused":
            raise RefusedError("Nothing is paused")
        if self.asked and self.asked[0] == "pause":
            self.asked = None

    def _press(self, command):
        page, number = command["page"], command.get("press")
        joint, way = command.get("joint"), command.get("way")
        if type(number) is not int or number < 1:
            raise RefusedError("Unknown button")
        if number <= self.over[page]:
            raise RefusedError("The button was let go")
        until = self.clock() + SETUP["press_s"]
        if self.press and self.press[:2] == (page, number):
            self.press = page, number, until
            return
        self._ready()
        if joint not in JOINTS or type(way) is not int or way not in (-1, 1):
            raise RefusedError("Unknown joint")
        self.holder = page
        self.press = page, number, until
        self.job = partial(Robot.turn, joint=JOINTS.index(joint), way=way)

    def _let_go(self, command):
        """It may come before the press itself, which moves nothing any more then."""
        page, number = command["page"], command.get("press")
        if type(number) is not int or number < 1:
            raise RefusedError("Unknown button")
        if self.press and self.press[:2] == (page, number):
            self.release()
        self.over[page] = max(self.over[page], number)

    def release(self):
        """The robot does not turn any more for this button, whatever its page says."""
        with self.news:
            if self.press:
                page, number, _ = self.press
                self.over[page] = max(self.over[page], number)
            self.press = None
            self.news.notify_all()

    # For the robot

    def next(self):
        """Wait for the next job. None when the program ends."""
        with self.news:
            while not self.job and not self.closed:
                self.news.wait()
            job, self.job = self.job, None
            self.busy = True  # from now on a stop is for this job
            return None if self.closed else job

    def held(self):
        """Whether the button is still held, by what the page has said."""
        with self.news:
            self._notice()
            return self.press is not None

    def wish(self):
        """What the robot shall do at once: a reason to stop, "pause" or nothing."""
        with self.news:
            self._notice()
            return self.asked or (None, None)

    def idle(self):
        """The robot rests. The next page may take it."""
        with self.news:
            self.busy, self.holder, self.asked = False, None, None

    def close(self):
        with self.news:
            self._stop(STOPPED)
            self.closed = True
            self.news.notify_all()


class Watched(BinRecord):
    """The record of an episode. After every step the robot listens to the person.

    target: the bin that the person has asked for. Without one the robot chooses.
    """

    def __init__(self, robot, target, photos=None, **options):
        super().__init__(photos, **options)
        self.robot, self.target, self.moves, self.paused = robot, target, False, False
        self.lifted = None  # the angles of the joints before the arm lifted the box
        robot.record = self

    def emit(self, stage, event, reason="", **details):
        """Nobody could tell later why the robot did not take the nearest bin."""
        if self.target and stage == "SELECT":
            details["asked_bin"] = self.target
        super().emit(stage, event, reason, **details)

    def _stopped(self):
        """Why the arm shall not begin to move, when somebody has stopped it while it
        stood still for a photograph."""
        reason, _ = self.robot.desk.wish()
        return "" if reason == "pause" else reason

    def selected(self, observation, number, model, data):
        if reason := self._stopped():
            self.stop = reason
            self.emit("SELECT", "stopped", reason)
            raise StartError(reason, self.episode_id)
        self.robot.known.see(observation)
        super().selected(observation, number, model, data)
        self.moves = True  # before that nothing could be judged

    def reselected(self, observation, *number, **options):
        if observation:
            self.robot.known.see(observation)
        super().reselected(observation, *number, **options)
        if reason := self._stopped():
            raise MotionError(reason)

    def observe(self, stage, model, data):
        if stage == "lift" and self.lifted is None:
            self.lifted = self.robot.joints()
        super().observe(stage, model, data)
        self.robot.stepped(self, stage)

    def held(self, stage, model, data):
        """One more step while the arm comes to rest."""
        super().observe(stage, model, data)

    def _verdict(self, request):
        """After a pause it is no success of the robot alone, and the reason says so."""
        outcome, reason, safety = super()._verdict(request)
        if outcome == "success" and self.paused:
            return "failure", PAUSED, safety
        return outcome, reason, safety


class Robot:
    """The only one that moves the simulated arm. It runs in a thread of its own."""

    # Why this program has no camera. When MuJoCo fails to draw a second time, it ends
    # the whole program, so nobody asks for that again.
    blind = ""

    def __init__(self, desk, speed=1.0):
        self.desk, self.speed = desk, speed
        self.model = self.data = None
        self.known = None  # what the robot knows of its desk, see known_desk.py
        self.eye = None  # the camera above it
        self.record = None  # of the newest episode
        self.restless = False  # whether a joint may still turn
        self.waited = 0.0  # seconds in which the simulation stood still
        self.begun = 0.0  # when its time was zero
        self.shown = -np.inf
        self.scenes, self.scene = {}, 0  # the newest two by their numbers, as bytes

    def work(self):
        """Do one thing after another until the program ends."""
        try:
            self.prepare()
            while job := self.desk.next():
                job(self)
                self.desk.idle()
                self.desk.tell(state="ready")
                self.look()  # a button that somebody presses meanwhile waits for it
        except Exception as error:
            words = f"{type(error).__name__}: {error}"
            self.desk.tell(state="broken", words=words)
            raise
        finally:
            self.close()

    def prepare(self):
        """A desk to look at before the first episode. The arm waits over its base."""
        model = bins.build("apriltag", bins.BIN_IDS, True, False)
        self.take(model, bins.start(model))
        self.look()
        self.desk.tell(state="ready", words="")

    def take(self, model, data):
        """Show this scene from now on. Pages load the model once."""
        self.close()  # the camera of the last one
        self.model, self.data = model, data
        self.known = KnownDesk(Workspace.from_model(model))
        scene = np.empty(mj.mj_sizeModel(model), np.uint8)
        mj.mj_saveModel(model, None, scene)
        last = {n: old for n, old in self.scenes.items() if n == self.scene}
        self.scene += 1  # a page may still load the last one
        self.scenes = last | {self.scene: scene}
        self.show("", force=True, model=self.scene)

    def close(self):
        if self.eye:
            self.eye.close()
            self.eye = None

    def look(self):
        """Photograph the desk, so that the next movement by hand knows what stands
        there. Only the robot moves anything in this simulation, so it does that as soon
        as it rests. When the arm hides a mark, what it knows by then still counts. When
        the jaws hold a box, nobody could tell how high its mark is."""
        if self.blind or self.known.held:
            return
        try:
            if not self.eye:
                self.eye = mj.Renderer(self.model, bins.pick.HEIGHT, bins.pick.WIDTH)
            image = bins.bin_capture.read(self.eye, self.data, str(uuid4()), 1)
        except Exception as error:  # noqa: BLE001 - no graphics. An episode tells it
            type(self).blind = f"{type(error).__name__}: {error}"
            return
        for tower in (True, False):  # by hand the upper box may have come down
            with suppress(ValueError, cv2.error):
                seen = bins.sense(image, "apriltag", bins.BIN_IDS, tower)
                self.known.see(seen, tower)

    def joints(self):
        """What the encoders of the arm read."""
        return self.data.qpos[: len(JOINTS)].copy()

    def holds(self):
        """Whether the jaws hold a box, by their angle and their load. None: that is not
        clear. A box that they only push does not load them as much as one that leans on
        the other jaw. When they open a little, one that they hold loads them less, too.
        """
        try:
            empty = bin_motion._empty_hand(self.data)
        except MotionError:
            return None
        load = -self.data.actuator_force[-1]
        return not empty and (self.known.held is not None or load > SETUP["grip_nm"])

    def clock(self):
        """For the guard of the motion. It does not count the time of a pause."""
        return time.monotonic() - self.waited

    def pace(self):
        """Wait until the real time has come to that of the simulation. When something
        has held the robot up, it does not hurry later, or nobody could step in."""
        if self.speed:
            ahead = self.begun + self.data.time / self.speed - self.clock()
            if ahead > 0:
                time.sleep(ahead)
            else:
                self.begun += max(0.0, -ahead - SETUP["late_max_s"])

    def show(self, stage, *, force=False, **more):
        now = time.monotonic()
        if force or now - self.shown >= 1 / SETUP["views_per_s"]:
            self.shown = now
            pose = [round(float(value), 5) for value in self.data.qpos]
            t = round(float(self.data.time), 3)
            self.desk.tell(stage=stage, t=t, qpos=pose, **more)

    # An episode

    def episode(self, seed, condition, target):
        """The one of robo-cleaner. Everything it stores is the same."""
        self.desk.tell(
            state="looking",
            stage="SELECT",
            words="",
            episode="",
            outcome="",
            bin=target,
        )
        if self.blind:
            self.desk.tell(outcome="error", words=self.blind)
            return
        self.record = None
        try:
            with self.listening(target):
                result = runner.main(seed, condition=condition)
        except Exception as error:  # noqa: BLE001 - told on the page
            words = str(error) or type(error).__name__
            name = getattr(error, "episode_id", "")
            self.desk.tell(episode=name, outcome="error", words=words)
            failed = True
        else:
            self.desk.tell(
                episode=result["episode_id"],
                outcome=result["outcome"],
                bin=result["bin_id"],
                words=result["reason"],
            )
            by_hand = result["reason"] in (STOPPED, LOST, PAUSED)
            failed = result["outcome"] == "failure" and not by_hand
        self.calm()
        self.learn(failed)

    @contextmanager
    def listening(self, target):
        """The runner of v1.0 stays as it is. Four of its parts are others meanwhile:
        the pages see the scene as soon as it is there, the record listens, the person
        may have chosen the bin, and the guard does not count a pause."""
        kept = bins.start, bins.BinRecord, bins.run, bin_motion.MotionGuard

        def start(model, start=bins.start):
            data = start(model)
            self.take(model, data)
            return data

        bins.start = start
        bins.BinRecord = partial(Watched, self, target)
        bins.run = partial(bins.run, target=target)
        bin_motion.MotionGuard = partial(MotionGuard, clock=self.clock)
        try:
            yield
        finally:
            bins.start, bins.BinRecord, bins.run, bin_motion.MotionGuard = kept

    def stepped(self, record, stage):
        """The physics has made one step of an episode."""
        if not record.moves:  # the photograph is taken, and the time begins
            self.waited = 0.0
            self.begun = time.monotonic() - self.data.time / (self.speed or 1)
            self.desk.tell(episode=record.episode_id, bin=record.bin_id)
            self.show(stage)
            return
        self.pace()
        self.show(stage)
        if self.desk.view["state"] != "moving":
            self.desk.tell(state="moving")
        reason, asked = self.desk.wish()
        if not reason:
            return
        still = self.rest(partial(record.held, stage), stage)
        if still is None:  # that counts, whatever the person has wanted
            record.emit(stage, "interrupted", UNREST)
            raise MotionError(UNREST)
        took = {"real_s": round(still - asked, 3)}
        if reason == "pause":
            record.paused = True
            record.emit(stage, "paused", PAUSED, **took)
            reason = self.wait(stage)
            if not reason:
                record.emit(stage, "resumed")
                return
            took = {}
        record.emit(stage, "interrupted", reason, **took)
        raise MotionError(reason)

    def learn(self, failed):
        """What the episode has changed on the desk, by what the robot has done and by
        what its jaws tell. When something went wrong, nobody knows."""
        record, known = self.record, self.known
        if record and record.lifted is not None:
            known.grip(record.lifted)
        if known.held and record.stage in IN_THE_BIN and self.holds() is False:
            known.let_go(self.joints(), record.bin_id)
        else:
            known.feel(self.holds(), self.joints())
        if failed:
            known.lose(UPPER, LOWER)

    def rest(self, watch=lambda *_: None, stage=""):
        """Keep the targets until every joint has come to rest for good, and tell when
        that was. That is 0.2 s later at most. None: one still turns after rest_max_s,
        and nobody knows for how long."""
        self.desk.tell(state="restless" if self.restless else "stopping")
        self.restless = True
        end, since = self.data.time + SETUP["rest_max_s"], None
        while self.data.time < end:
            if self.turns():
                since = None  # a joint that only turns round is slow for a moment
            elif since is None:
                since = self.data.time, self.desk.clock()
            elif self.data.time - since[0] >= SETUP["rest_s"]:
                self.restless = False
                break
            mj.mj_step(self.model, self.data)
            mj.mj_forward(self.model, self.data)
            watch(self.model, self.data)
            self.pace()
            self.show(stage)
        self.show(stage, force=True)
        return None if self.restless else since[1]

    def turns(self):
        """Whether a joint is faster than one at rest."""
        return abs(self.data.qvel[: len(JOINTS)]).max() > SETUP["rest_rad_s"]

    def calm(self):
        """Nothing else begins before every joint has come to rest, however long that
        takes. An episode that fails by itself ends in the middle of a movement."""
        while (self.restless or self.turns()) and not self.desk.closed:
            self.rest()

    def wait(self, stage):
        """The simulation stands still until the person goes on or stops."""
        begun = time.monotonic()
        self.desk.tell(state="paused")
        while (reason := self.desk.wish()[0]) == "pause":
            with self.desk.news:
                self.desk.news.wait(0.1)
        self.waited += time.monotonic() - begun
        self.desk.tell(state="stopping" if reason else "moving")
        return reason

    # By hand

    def turn(self, joint, way):
        """Turn one joint for as long as its button is held."""
        self.desk.tell(state="turning", stage="", words="", episode="", outcome="")
        self.waited = 0.0
        self.begun = time.monotonic() - self.data.time / (self.speed or 1)
        self.blocked()  # by the box that the jaws have held since the last episode
        now, words = self.joints(), ""
        speed = SETUP["gripper_rad_s" if joint == len(JOINTS) - 1 else "turn_rad_s"]
        step = np.zeros(len(JOINTS))
        step[joint] = way * speed * PERIOD
        while not self.desk.wish()[0] and self.desk.held():
            goal = now.copy()  # the joint lags behind its target, and stops there
            goal[joint] = self.data.ctrl[joint] + SETUP["ahead_periods"] * step[joint]
            if words := self.known.objection(joint, now, goal):
                break
            self.move(step)
            if self.blocked():
                words = "Something is in the way"
                break
        self.desk.release()
        if self.rest() is None:
            words = "The arm does not come to rest"
            self.calm()
        self.known.feel(self.holds(), self.joints())
        self.desk.tell(words=words)

    def blocked(self):
        """Whether a joint does not follow its target. Then its servo turns with all its
        force already. A target farther away would only store a jump for later, when
        nobody holds the button any more, so it comes back."""
        joints, force = self.joints(), SETUP["full_force_rad"]
        if abs(self.data.ctrl - joints).max() <= SETUP["lag_max_rad"]:
            return False
        self.data.ctrl[:] = np.clip(self.data.ctrl, joints - force, joints + force)
        return True

    def move(self, step):
        """Give the servos new targets and let them turn for one period. Jaws that hold
        a box keep pressing it, or it would slip out little by little."""
        self.data.ctrl[:] += step
        if self.known.held and not step[-1]:
            self.data.ctrl[-1] = self.joints()[-1] - SETUP["full_force_rad"]
        for _ in range(round(PERIOD / self.model.opt.timestep)):
            mj.mj_step(self.model, self.data)
        mj.mj_forward(self.model, self.data)
        self.pace()
        self.show("")


class Handler(BaseHTTPRequestHandler):
    """GET /state, GET /model/<number>.mjb and POST /command. Nothing else."""

    desk = robot = pages = None

    def log_message(self, *_):
        """No line on the terminal for everything that a page asks."""

    def handle(self):
        """A page may go away at any moment. That is no error of this program."""
        with suppress(ConnectionError):
            super().handle()

    def ours(self):
        """Whether a page of this computer asks. The browser writes these lines, and a
        page of another site cannot change them. It leaves out Origin for a picture or a
        frame of another site, but not Sec-Fetch-Site."""
        ports = self.pages, self.server.server_address[1]
        known = {f"{name}:{n}" for name in ("127.0.0.1", "localhost") for n in ports}
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        site = self.headers.get("Sec-Fetch-Site", "none")
        return (
            host in known
            and site in ("same-origin", "none")
            and (origin is None or origin.removeprefix("http://") in known)
        )

    def answer(self, status, body=b"", kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def say(self, status, **what):
        self.answer(status, json.dumps(what, ensure_ascii=False).encode())

    def do_GET(self):
        if not self.ours():
            self.say(403, words="Only for pages of this computer")
        elif self.path == "/state":
            self.follow()
        else:
            scenes = {f"/model/{n}.mjb": one for n, one in self.robot.scenes.items()}
            if self.path in scenes:
                self.answer(200, scenes[self.path], "application/octet-stream")
            else:
                self.say(404)

    def follow(self):
        """Tell the page everything that changes, for as long as it is there."""
        page, known = self.desk.join(), None
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while not self.desk.closed:
                with self.desk.news:
                    self.desk.news.wait_for(
                        lambda old=known: self.desk.version != old or self.desk.closed,
                        1,
                    )
                    known = self.desk.version
                    view = self.desk.view | {
                        "stops": self.desk.stops,
                        "page": page,
                        "mine": self.desk.holder in (None, page),
                    }
                text = json.dumps(view, ensure_ascii=False, allow_nan=False)
                self.wfile.write(f"data: {text}\n\n".encode())
        finally:
            self.desk.leave(page)

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        # A form of another site cannot send this kind of text without asking first.
        kind = self.headers.get("Content-Type", "").split(";")[0].strip()
        if not self.ours() or kind != "application/json":
            self.say(403, words="Only for pages of this computer")
        elif self.path != "/command" or not length.isdecimal() or int(length) > 1000:
            self.say(404)
        else:
            text = self.rfile.read(int(length))
            try:
                command = json.loads(text)
                if not isinstance(command, dict):
                    raise TypeError("no command")
            except TypeError, ValueError:
                self.say(400, words="Unreadable command")
                return
            try:
                self.say(200, **self.desk.ask(command))
            except RefusedError as why:
                self.say(409, words=str(why))


class Server(ThreadingHTTPServer):
    # On Windows a second program could listen to the same port, and nobody knows which
    # of the two robots a stop would reach.
    allow_reuse_address = os.name != "nt"


def serve(port, pages, speed=1.0):
    """The robot in one thread and the pages in others.

    pages: the port of web/pages. Its server hands on what a page asks.
    """
    desk = Desk()
    robot = Robot(desk, speed)
    own = {"desk": desk, "robot": robot, "pages": pages}
    server = Server(("127.0.0.1", port), type("Handler", (Handler,), own))
    worker = threading.Thread(target=robot.work)
    worker.start()
    return server, desk, worker


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--port",
        type=int,
        default=SETUP["port"],
        help="for tests. web/pages asks the one of the settings",
    )
    args = parser.parse_args()
    server, desk, worker = serve(args.port, SETUP["pages_port"])
    print(
        f"http://127.0.0.1:{server.server_address[1]} waits for web/pages", flush=True
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        desk.close()
        worker.join()
        server.server_close()


if __name__ == "__main__":
    main()
