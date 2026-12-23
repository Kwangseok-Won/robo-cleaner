"""Read the numbers of config/robo_cleaner.toml. Spec: docs/spec/config.md."""

import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "robo_cleaner.toml"


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    """Return the settings as nested dicts. The end of a key names its unit.

    There are no default values: a missing file or key stops the program.
    """
    with path.open("rb") as file:
        return tomllib.load(file)
