"""Success condition of one episode: R-01 to R-03. Spec: docs/spec/judge.md."""

from collections.abc import Mapping

from robo_cleaner.config import load_config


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
    config = load_config()
    correct = sum(1 for name, goal in targets.items() if placed.get(name) == goal)
    return (
        correct >= config["logging"]["correct_min"]
        and dropped <= config["logging"]["dropped_max"]
        and elapsed_s <= config["episode_limit_s"]
    )
