"""Success condition of one episode: R-01 to R-03 in docs/requirements.md.

A draft written for the learner on 2026-11-30. The day 3 deck asks the team to get
this file from a coding agent and to check it with tests/unit/test_judge.py. To
practise that, delete this file, send the request that docs/requirements.md shows, and
compare the result with this one.

What was run on 2026-11-30: uv run pytest -q tests, 9 passed (pytest 9.2.0,
Python 3.15.2, Windows 11).
"""

from collections.abc import Mapping

MIN_CORRECT = 3  # R-01: 3 or more of the 4 objects end in the bin of their kind
MAX_DROPPED = 0  # R-02: no object falls off the desk
TIME_LIMIT_S = 120.0  # R-03: one episode ends within 120 s


def judge_episode(
    targets: Mapping[str, str],
    placed: Mapping[str, str],
    dropped: int,
    elapsed_s: float,
) -> bool:
    """Return True when one episode meets R-01, R-02 and R-03.

    Args:
        targets: object name -> the bin the tidying rule assigns to it.
        placed: object name -> the bin the object ended in. An object that was
            left on the desk is not in it.
        dropped: how many objects fell off the desk.
        elapsed_s: simulated time from the start of the episode to its end (s).
    """
    correct = sum(1 for name, goal in targets.items() if placed.get(name) == goal)
    in_time = elapsed_s <= TIME_LIMIT_S
    return correct >= MIN_CORRECT and dropped <= MAX_DROPPED and in_time
