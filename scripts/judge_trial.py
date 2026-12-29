"""Run MuJoCo on Python 3.15. Pause at FINISH while ROS 2 handles each request."""

import argparse
import json
import sys
from functools import partial

import multi_bin as bins
from bin_guard import JudgedError
from bin_motion import MotionError
from bin_record import BinRecord
from compare_episodes import early_release
from pick_poc import JAWS, touching


class ServiceRecord(BinRecord):
    """Only the parent ROS process publishes results or writes the CSV."""

    def __init__(self, *args, gap, **kwargs):
        super().__init__(*args, **kwargs)
        self.gap = gap
        self.samples = []
        self.calls = 0

    def selected(self, observation, number, model, data):
        self.center = observation.spot.tolist()
        self.captured = round(data.time * 1e9)
        super().selected(observation, number, model, data)

    def observe(self, stage, model, data):
        super().observe(stage, model, data)
        step = round(data.time / model.opt.timestep)
        if self.gap and stage == "carry":
            self.gap = False
            return
        self.samples.append(step)
        self.jaws = len(touching(model, data, "box")[0] & JAWS)
        self.dt = model.opt.timestep

    def finish(self, model, data, failure=""):
        self.motion_error = failure
        return super().finish(model, data, failure)

    def deliver(self, request):
        # The task supplies selection and stop information, never an outcome.
        self.calls += 1
        self.emit("FINISH", "requested", requests=self.calls)
        packet = {
            "episode_id": request.episode_id,
            "bin_id": request.bin_id,
            "target_id": bins.pick.BOX,
            "center": self.center,
            "capture_ns": self.captured,
            "end_ns": round(request.elapsed_s * 1e9),
            "end_step": request.end_step,
            "attempts": request.attempt,
            "stop_reason": request.failure,
            "holding_known": self.jaws in (0, len(JAWS)),
            "holding": self.jaws == len(JAWS),
        }
        if self.calls == 1:
            # Independent of the service request, the checker receives evidence
            # from trial() and its per-step observer exactly once, before dispatch.
            packet["physics"] = {
                "episode_id": self.episode_id,
                "bin_id": self.bin_id,
                "samples": self.samples,
                "step_ns": round(self.dt * 1e9),
                "stage": self.stage,
                "unsafe": bool(self.unsafe),
                "jaws": self.jaws,
                "failure": self.motion_error,
            }
        print(json.dumps(packet, allow_nan=False), flush=True)
        response = sys.stdin.readline()
        if not response:
            raise ConnectionError("ROS task closed before acknowledging FINISH")
        reply = json.loads(response)
        if reply["response"] == "timeout":
            raise TimeoutError
        if not reply["accepted"]:
            return False
        # The ROS subscriber supplies the result, not the service acknowledgement.
        self.result = reply["result"]
        if self.result["episode_id"] != self.episode_id:
            raise RuntimeError("Received a result for another episode")
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--early-release", action="store_true")
    parser.add_argument("--gap", action="store_true")
    args = parser.parse_args()
    try:
        bins.run(
            tower=True,
            occupied=(6,),
            log=True,
            record_factory=partial(ServiceRecord, gap=args.gap),
            change_moves=early_release if args.early_release else None,
        )
    except JudgedError:
        pass  # the ROS task has this result already
    except MotionError as exc:
        if not args.early_release or str(exc) != "Lost grip at carry":
            raise


if __name__ == "__main__":
    main()
