"""U-12: load_config reads config/robo_cleaner.toml (docs/tests.md).

Written before the code, but by the coding agent and not by QA. QA has to review this
file.
"""

import pytest

from robo_cleaner.config import load_config


def test_verdict_uses_the_numbers_of_the_requirements():
    # R-02: no drops. R-03: an episode ends within 120 s.
    config = load_config()
    assert "correct_min" not in config["logging"]
    assert "blue_shift_max_m" not in config["logging"]
    assert config["logging"]["dropped_max"] == 0
    assert config["episode_limit_s"] == 120.0


def test_missing_file_is_an_error(tmp_path):
    # No number may come from anywhere but the file.
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "missing.toml")
