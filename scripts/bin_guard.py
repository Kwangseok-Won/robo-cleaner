"""Guard one motion goal across controller callbacks using a wall clock."""

import math
from time import monotonic
from uuid import uuid4


class MotionError(RuntimeError):
    """A physical criterion failed or an active goal stopped."""


class JudgedError(MotionError):
    """The arm finished its moves, but the judge saw a failure."""


class StartError(ValueError):
    """No usable photograph, or it does not show a safe job. The arm has not moved."""

    def __init__(self, reason, episode_id):
        super().__init__(reason)
        self.episode_id = episode_id


class MotionGuard:
    """Latch a stop for this goal. State resends never count as progress."""

    def __init__(self, stop_after_s, *, goal_id=None, clock=monotonic):
        if not math.isfinite(stop_after_s) or stop_after_s <= 0:
            raise ValueError("Invalid watchdog interval")
        self.goal_id = uuid4() if goal_id is None else goal_id
        self.stop_after_s = stop_after_s
        self.clock = clock
        self.last_progress = clock()
        self.reason = ""

    def cancel(self, goal_id):
        if self.reason or goal_id != self.goal_id:
            return False
        self.reason = "canceled"
        return True

    def check(self, in_bounds=True):
        if not self.reason:
            if not in_bounds:
                self.reason = "out_of_bounds"
            elif self.clock() - self.last_progress >= self.stop_after_s:
                self.reason = "command_timeout"
        if self.reason:
            raise MotionError(self.reason)

    def progress(self, in_bounds=True):
        """Only a valid command that advanced physics may refresh the deadline."""
        self.check(in_bounds)
        self.last_progress = self.clock()
