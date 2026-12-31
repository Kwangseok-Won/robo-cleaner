"""docs/release.md: the package, the release note and the tag have one version."""

import re
import tomllib

from robo_cleaner.config import ROOT

PACKAGE = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
VERSION = PACKAGE["project"]["version"]


def text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_the_version_has_the_form_of_semantic_versioning():
    """Three numbers without a zero before them. One to try may have a word behind."""
    number = r"(?:0|[1-9]\d*)"
    word = r"(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
    form = rf"{number}\.{number}\.{number}(?:-{word}(?:\.{word})*)?"
    assert re.fullmatch(form, VERSION)
    for wrong in ("1.0", "v1.0.0", "1.01.0", "1.1.0rc1", "1.1.0-rc.01"):
        assert not re.fullmatch(form, wrong), wrong


def test_the_note_and_the_tag_belong_to_the_version_of_the_package():
    """Who raises one of them has to raise the others."""
    major, minor, _ = VERSION.split(".", 2)
    assert text("docs/release.md").startswith(f"# v{major}.{minor} 릴리스 노트\n")
    for name in ("docs/release.md", "docs/register.md"):
        assert set(re.findall(r"태그 `(v[^`]*)`", text(name))) == {f"v{VERSION}"}, name


def test_the_lock_file_has_the_same_version():
    """uv changes both. A person who edits one of them forgets the other."""
    packages = tomllib.loads(text("uv.lock"))["package"]
    (own,) = (one for one in packages if one["name"] == PACKAGE["project"]["name"])
    assert own["version"] == VERSION
