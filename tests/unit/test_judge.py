"""Tests for the success condition of one episode: R-01 to R-03 in docs/requirements.md.

A draft written for the learner on 2026-11-30. Edit it when the requirements change.

The day 3 deck says that a person writes this file and an agent writes src/judge.py.
So change the numbers here first, then ask the agent to make the tests pass, and
never let the agent edit this file.

Run from the repository root:
    uv run pytest -q tests

What was run on 2026-11-30: pytest 9.2.0 with Python 3.15.2 on Windows 11, 9 passed.
"""

from judge import judge_episode

# The bin the tidying rule assigns to each object.
# The blue block is not in the rule, so it is not here.
TARGETS = {
    "block_red_0": "bin_red",
    "block_red_1": "bin_red",
    "block_green_0": "bin_green",
    "block_green_1": "bin_green",
}


def placed_without(*missing: str) -> dict[str, str]:
    """Where the objects ended: each in its own bin, except the named ones."""
    return {name: bin_name for name, bin_name in TARGETS.items() if name not in missing}


def test_all_four_in_their_bins_is_success():
    assert judge_episode(TARGETS, placed_without(), dropped=0, elapsed_s=80.0)


def test_exactly_three_correct_is_success():
    # R-01 says "3 or more of 4", so exactly 3 passes.
    placed = placed_without("block_green_1")
    assert judge_episode(TARGETS, placed, dropped=0, elapsed_s=80.0)


def test_two_correct_is_fail():
    placed = placed_without("block_green_0", "block_green_1")
    assert not judge_episode(TARGETS, placed, dropped=0, elapsed_s=80.0)


def test_wrong_bin_counts_as_wrong():
    placed = placed_without()
    placed["block_red_0"] = "bin_green"
    placed["block_red_1"] = "bin_green"
    assert not judge_episode(TARGETS, placed, dropped=0, elapsed_s=80.0)


def test_nothing_placed_is_fail_without_error():
    # An object that was never placed is simply wrong.
    # The function must not stop with a KeyError.
    assert not judge_episode(TARGETS, {}, dropped=0, elapsed_s=80.0)


def test_one_drop_is_fail():
    # R-02: no object may fall off the desk, even when the others are in their bins.
    assert not judge_episode(TARGETS, placed_without(), dropped=1, elapsed_s=80.0)


def test_exactly_120_s_is_success():
    # R-03 says "within 120 s", so exactly 120 s passes.
    assert judge_episode(TARGETS, placed_without(), dropped=0, elapsed_s=120.0)


def test_over_120_s_is_fail():
    assert not judge_episode(TARGETS, placed_without(), dropped=0, elapsed_s=120.1)


def test_object_outside_the_rule_is_ignored():
    # The blue block is not a target. Where it ended does not change the count of R-01.
    placed = placed_without("block_green_1")
    placed["block_blue_0"] = "bin_red"
    assert judge_episode(TARGETS, placed, dropped=0, elapsed_s=80.0)
