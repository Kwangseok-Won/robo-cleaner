"""Every package tells the licence of the repository. Its text is the official one.

This stays outside of tests/unit. The Docker image and mutmut run those tests in a copy
that has only a part of the files.
"""

import json
import tomllib
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).parents[1]
OURS = "AGPL-3.0-or-later"
# https://www.gnu.org/licenses/agpl-3.0.txt, as Ultralytics and others publish it too.
TEXT = "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0"


def test_the_text_is_the_official_one():
    text = (ROOT / "LICENSE").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(text).hexdigest() == TEXT


def test_the_python_package_carries_it():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    assert (project["license"], project["license-files"]) == (OURS, ["LICENSE"])


@pytest.mark.parametrize("folder", ["web/pages", "web/compare", "tools/changes"])
def test_the_pages_and_tools_carry_it(folder):
    for name in ("package.json", "package-lock.json"):
        package = json.loads((ROOT / folder / name).read_text("utf-8"))
        assert package.get("packages", {"": package})[""]["license"] == OURS


def test_the_ros_package_carries_it():
    file = ROOT / "ros2/robo_cleaner_interfaces/package.xml"
    assert ElementTree.parse(file).findtext("license") == OURS


def test_what_others_have_made_keeps_its_own():
    words = (ROOT / "docs/licenses.md").read_text("utf-8")
    for file in ("models/robotstudio_so101/LICENSE", "docker/LICENSE.python-book"):
        assert (ROOT / file).is_file()
        assert f"(../{file})" in words
