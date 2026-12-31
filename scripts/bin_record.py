"""Connect one multi-bin trial to the common event and result logs."""

from dataclasses import dataclass
from math import isfinite
from uuid import uuid4

from bin_motion import MotionError, check_result
from pick_poc import TIP, Workspace
from stack_boxes import STACK

from robo_cleaner.config import load_config
from robo_cleaner.logging import logger

CONFIG = load_config()
LIMIT = CONFIG["episode_limit_s"]
DECISION = CONFIG["decision"]


@dataclass(frozen=True)
class Finish:
    episode_id: str
    bin_id: int
    end_step: int
    elapsed_s: float
    attempt: int
    failure: str


class BinRecord:
    """Track the judge's physics samples separately from the planned stages."""

    def __init__(self, photos=None, *, sample=None):
        self.episode_id = photos.directory.name if photos else str(uuid4())
        self.photos = photos
        self.sample = sample
        self.seq = self.attempt = 0
        self.capture_seq = 1
        self.transitions = []
        self.time = 0.0
        self.stage = None
        self.bin_id = None
        self.body = None  # number of the same bin in the scene. Only the judge has it
        self.steps = 0
        self.fallen = set()
        self.fault_stage = ""  # where the first fault was seen
        self.settle_steps = 0
        self.settle_error = ""
        self.missing = self.unsafe = False
        self.request = self.result = None
        self.stop = ""  # why nothing moved. There is no result then.

    def emit(self, stage, event, reason="", **details):
        self.seq += 1
        logger.write_event(
            dict(
                episode_id=self.episode_id,
                seq=self.seq,
                sim_time_s=self.time,
                capture_seq=self.capture_seq,
                stage=stage,
                event=event,
                bin_id=self.bin_id,
                target="box" if self.bin_id is not None else None,
                attempt=self.attempt,
                reason=reason,
                **details,
            )
        )
        if not self.transitions or self.transitions[-1][1] != stage:
            self.transitions.append((self.time, stage))

    def selected(self, observation, number, model, data, body=None):
        self.bin_id, self.body = number, number if body is None else body
        self.area = Workspace.from_model(model)
        self.step_s = model.opt.timestep
        names = (model.geom(i).name for i in range(model.ngeom))
        self.boxes = [
            name
            for name in names
            if name in ("box", "support") or name.startswith("stored_")
        ]
        photo = self.photos.photos["top"]["path"] if self.photos else None
        self._selection("SELECT", observation, photo)
        self.observe("standby", model, data)

    def _selection(self, stage, observation, photo):
        self.emit(
            stage,
            "selected" if stage == "SELECT" else "checked",
            empty=list(observation.empty),
            bins={str(k): v.tolist() for k, v in observation.bins.items()},
            photo=photo,
        )

    def reselected(self, observation, number, *, reason="", photo=None):
        """A retry needs a new photograph. A final check cannot change the goal."""
        self.capture_seq += 1
        self.stage = (
            "CHECK" if self.attempt >= DECISION["attempts_per_object"] else "SELECT"
        )
        if reason:
            self.emit(self.stage, "rejected", reason, empty=None, photo=photo)
            return
        if self.stage == "SELECT":
            self.bin_id = number
        self._selection(self.stage, observation, photo)

    def observe(self, stage, model, data):
        """A missing first, intermediate or last sample invalidates coverage."""
        self.time = round(data.time, 9)
        self.missing |= self.time != round(self.steps * self.step_s, 9)
        self.steps += 1
        self.unsafe |= not self.area.contains(data.site(TIP).xpos)
        for name in self.boxes:
            height = data.geom(name).xpos[2]
            if not isfinite(height):
                self.missing = True
            elif height < self.area.top:
                self.fallen.add(name)
        if not self.fault_stage and (self.unsafe or self.fallen or self.time > LIMIT):
            self.fault_stage = stage
        if stage in ("settle", "check"):
            try:
                check_result(model, data, self.body)
            except MotionError as exc:
                self.settle_error = str(exc)
                self.fault_stage = self.fault_stage or stage
            if stage == "settle":
                self.settle_steps += 1
        else:
            self.settle_steps = 0
        if self.stage != stage:
            self.stage = stage
            if stage == "close":
                self.attempt += 1
            self.emit(stage, "started", "empty_grasp" if stage == "retry" else "")
        if self.sample is not None:
            self.sample(stage, model, data)

    def _verdict(self, request):
        """Judge the full trace even when the motion finished without an error."""
        safety = "violation" if self.unsafe else "clear"
        if (
            self.missing
            or self.steps != request.end_step + 1
            or request.elapsed_s != round(request.end_step * self.step_s, 9)
        ):
            return (
                "indeterminate",
                "missing_samples",
                safety if self.unsafe else "unknown",
            )
        if self.unsafe:
            return "failure", "out_of_bounds", safety
        if self.fallen:
            return "failure", "Box fell off the desk", safety
        if request.elapsed_s > LIMIT:
            return "failure", "Episode timeout", safety
        if request.failure or self.settle_error:
            return "failure", request.failure or self.settle_error, safety
        if self.settle_steps * self.step_s < STACK["stable_s"]:
            return "indeterminate", "missing_settle", safety
        return "success", "", safety

    def deliver(self, request):
        """Process a finish request once and resend the saved decision on retry."""
        if self.request is None:
            outcome, reason, safety = self._verdict(request)
            self.request = request
            self.result = {
                "episode_id": request.episode_id,
                "outcome": outcome,
                "elapsed_s": request.elapsed_s,
                "reason": reason,
                "safety": safety,
                "environment": "core",
            }
        elif self.request != request:
            raise ValueError("Conflicting finish request")
        try:
            logger.write_result(self.result)
        except (ValueError, OSError) as exc:
            # A damaged CSV or storage timeout is not a refused motion or a lost reply.
            self.emit("FINISH", "error", "result_write_failed", r06="failure")
            raise OSError(f"Could not record result: {exc}") from exc
        return True

    def finish(self, model, data, failure=""):
        """Retry the original request exactly once without running any motion again."""
        self.time = round(data.time, 9)
        if failure:
            self.emit(self.stage, "stopped", failure)
            self.fault_stage = self.fault_stage or self.stage
        request = Finish(
            self.episode_id,
            self.bin_id,
            round(data.time / model.opt.timestep),
            self.time,
            self.attempt,
            failure,
        )
        for number in range(1, 2 + DECISION["finish_resends"]):
            try:
                accepted = self.deliver(request)
                reason = "request_refused"
            except TimeoutError:
                accepted = False
                reason = "response_timeout"
            if accepted:
                self.emit(
                    "FINISH",
                    "judged",
                    self.result["reason"],
                    outcome=self.result["outcome"],
                    safety=self.result["safety"],
                    fallen=sorted(self.fallen),
                    fault_stage=self.fault_stage,
                    within_limit=self.time <= LIMIT,
                    requests=number,
                )
                return self.result
            self.emit("FINISH", "unconfirmed", reason, requests=number)
        self.emit("FINISH", "error", "judge_unavailable", r06="failure")
        return None
