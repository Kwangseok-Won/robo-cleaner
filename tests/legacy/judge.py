"""Retired day 3 rule, preserved only for tests/unit/test_judge.py.

The historical test used three correct placements, zero drops and a 120 s limit.
These values are independent of the active task. See docs/spec/judge.md.
"""

from collections.abc import Mapping


def judge_episode(
    targets: Mapping[str, str],
    placed: Mapping[str, str],
    dropped: int,
    elapsed_s: float,
) -> bool:
    """Evaluate the original four-object exercise for the archived tests.

    Args:
        targets: object name -> the bin the tidying rule assigns to it.
        placed: object name -> the bin the object ended in. An object that was
            left on the desk is not in it.
        dropped: how many objects fell off the desk.
        elapsed_s: simulated time from the start of the episode to its end (s).
    """
    correct = sum(1 for name, goal in targets.items() if placed.get(name) == goal)
    return correct >= 3 and dropped <= 0 and elapsed_s <= 120.0
