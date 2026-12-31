"""docs/release.md: the package, the release note and the tag have one version."""

import re
import tomllib

import pytest
from packaging.version import Version

from robo_cleaner.config import ROOT

# Three numbers without a zero before them. No other word than rc is used behind them.
TAG = r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-rc\.[1-9]\d*)?"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def version():
    return tomllib.loads(read("pyproject.toml"))["project"]["version"]


def belongs(tag, version):
    """uv writes 1.1.0-rc.1 as 1.1.0rc1. For Python that is the same version."""
    return bool(re.fullmatch(TAG, tag)) and Version(tag) == Version(version)


@pytest.mark.parametrize(
    ("tag", "version", "right"),
    [
        ("v1.0.0", "1.0.0", True),
        ("v1.1.0-rc.1", "1.1.0rc1", True),
        ("v1.0", "1.0.0", False),
        ("1.0.0", "1.0.0", False),
        ("v1.01.0", "1.1.0", False),
        ("v1.1.0rc1", "1.1.0rc1", False),
        ("v1.1.0", "1.1.0rc1", False),
        ("v1.0.1", "1.0.0", False),
    ],
)
def test_a_tag_is_written_as_semantic_versioning_wants_it(tag, version, right):
    assert belongs(tag, version) == right


def test_the_note_and_the_tag_belong_to_the_version_of_the_package():
    """Who raises one of them has to raise the others."""
    number = Version(version())
    assert len(number.release) == 3
    note = f"# v{number.major}.{number.minor} 릴리스 노트\n"
    assert read("docs/release.md").startswith(note)
    for name in ("docs/release.md", "docs/register.md"):
        (tag,) = set(re.findall(r"태그 `(v[^`]*)`", read(name)))
        assert belongs(tag, version()), name


def test_the_lock_file_has_the_same_version():
    """uv changes both. A person who edits one of them forgets the other."""
    packages = tomllib.loads(read("uv.lock"))["package"]
    (own,) = (one for one in packages if one["name"] == "robo-cleaner")
    assert Version(own["version"]) == Version(version())
