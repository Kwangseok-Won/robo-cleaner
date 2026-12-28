"""Connect one multi-bin trial to the common event and result logs."""

from dataclasses import dataclass
from uuid import uuid4

from pick_poc import TIP, Workspace

from robo_cleaner.config import load_config
from robo_cleaner.logging import logger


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
        self.time = 0.0
        self.stage = None
        self.bin_id = None
        self.steps = 0
        self.missing = self.unsafe = False
        self.request = self.result = None

    def emit(self, stage, event, reason="", **details):
        self.seq += 1
        logger.write_event(
            dict(
                episode_id=self.episode_id,
                seq=self.seq,
                sim_time_s=self.time,
                capture_seq=1,
                stage=stage,
                event=event,
                bin_id=self.bin_id,
                target="box" if self.bin_id is not None else None,
                attempt=self.attempt,
                reason=reason,
                **details,
            )
        )

    def selected(self, observation, number, model, data):
        self.bin_id = number
        self.area = Workspace.from_model(model)
        self.emit(
            "SELECT",
            "selected",
            empty=list(observation.empty),
            bins={str(k): v.tolist() for k, v in observation.bins.items()},
            photo=self.photos.photos["top"]["path"] if self.photos else None,
        )
        self.observe("standby", model, data)

    def observe(self, stage, model, data):
        """A missing first, intermediate or last sample invalidates coverage."""
        self.time = round(data.time, 9)
        step = round(data.time / model.opt.timestep)
        self.missing |= step != self.steps
        self.steps += 1
        self.unsafe |= not self.area.contains(data.site(TIP).xpos)
        if self.stage != stage:
            self.stage = stage
            if stage == "close":
                self.attempt += 1
            self.emit(stage, "started")
        if self.sample is not None:
            self.sample(stage, model, data)

    def deliver(self, request):
        """Process a finish request once and resend the saved decision on retry."""
        if self.request is None:
            outcome = "failure" if request.failure else "success"
            reason = request.failure
            safety = "violation" if self.unsafe else "clear"
            if self.missing or self.steps != request.end_step + 1:
                outcome, reason = "indeterminate", "missing_samples"
                if not self.unsafe:
                    safety = "unknown"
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
        request = Finish(
            self.episode_id,
            self.bin_id,
            round(data.time / model.opt.timestep),
            self.time,
            self.attempt,
            failure,
        )
        for number in range(1, 2 + load_config()["decision"]["finish_resends"]):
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
                    requests=number,
                )
                return self.result
            self.emit("FINISH", "unconfirmed", reason, requests=number)
        self.emit("FINISH", "error", "judge_unavailable", r06="failure")
        return None
