"""docs/release.md: the package, its lock file and the documents tell one version."""

import re
import tomllib
from datetime import date

import pytest

from robo_cleaner.config import ROOT

# Three numbers without a zero before them. No other word than rc is used behind them,
# and uv writes 1.1.0-rc.1 as 1.1.0rc1.
NUMBER = r"(?:0|[1-9][0-9]*)"
FORM = rf"({NUMBER}\.{NUMBER}\.{NUMBER})(?:(?:-rc\.|rc)({NUMBER}))?"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def version():
    return tomllib.loads(read("pyproject.toml"))["project"]["version"]


def tag_of(version):
    """The tag is always written as semantic versioning wants it."""
    found = re.fullmatch(FORM, version)
    if not found:
        raise ValueError(f"No tag for this version: {version}")
    number, trial = found.groups()
    return f"v{number}-rc.{trial}" if trial else f"v{number}"


def names(version):
    """What the documents may call it. v1.1 stands for v1.1.0, and for no other one."""
    tag = tag_of(version)
    whole = tag.endswith(".0") and "-" not in tag
    return {tag, tag.removesuffix(".0")} if whole else {tag}


def cell(text, name):
    """What stands beside this name in a table: one fact and nothing else."""
    (found,) = re.findall(rf"^\| {name} \| (.*) \|$", text, re.MULTILINE)
    return found


def in_time(tag, when):
    """A trial gets its tag at once, because it is there to be tried out. A release
    waits for an approval, or names the day of it."""
    if "-" in tag:
        return when == "바로"
    if when == "PM이 승인하면":
        return True
    try:
        return when == date.fromisoformat(when).isoformat()
    except ValueError:
        return False


def wrong(note, register, guide, version):
    """The places that do not fit this version."""
    tag, called = tag_of(version), names(version)
    (title,) = re.findall(r"\A# (.*) 릴리스 노트$", note, re.MULTILINE)
    (entry,) = re.findall(r"^\| \S+ \| (.*?) 릴리스 노트 \|", register, re.MULTILINE)
    (guided,) = re.findall(r"\A# robo-cleaner · .* (\S+)$", guide, re.MULTILINE)
    fits = {
        "title": title in called,
        "register": entry in called,
        "guide": guided in called,
        "version": cell(note, "버전") in called,
        "commit": re.fullmatch(r"`[0-9a-f]{7,40}`", cell(note, "평가한 커밋")),
        "tag": cell(note, "저장소 태그") == f"`{tag}`",
        "when": in_time(tag, cell(note, "태그를 붙일 때")),
    }
    return [place for place, good in fits.items() if not good]


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.0.0", {"v1.0.0", "v1.0"}),
        ("1.0.1", {"v1.0.1"}),
        ("1.0.10", {"v1.0.10"}),
        ("2.0.0", {"v2.0.0", "v2.0"}),
        ("1.1.0rc1", {"v1.1.0-rc.1"}),
        ("1.1.0-rc.1", {"v1.1.0-rc.1"}),
    ],
)
def test_what_the_documents_may_call_a_version(version, expected):
    assert names(version) == expected


@pytest.mark.parametrize(
    "version",
    [
        "1.0",
        "1.0.0.1",
        "01.0.0",
        "1.1.0a1",
        "1.1.0-preview.1",
        "1.1.0-rc1",
        "1.0.0.post1",
        "1.0.1\uff10",  # a digit, but not one of ASCII
    ],
)
def test_a_version_of_another_form_is_refused(version):
    with pytest.raises(ValueError, match="No tag for this version"):
        tag_of(version)


def pages(name, tag, when):
    """A release note, a list of the documents and a guide, as short as they can be."""
    note = f"""# {name} 릴리스 노트

| 버전 | {name} |
| 평가한 커밋 | `b600e58` |
| 저장소 태그 | `{tag}` |
| 태그를 붙일 때 | {when} |

시험판은 `v1.1.0-rc.1`처럼 씁니다.
"""
    entry = f"| 없음 | {name} 릴리스 노트 | Release Note |\n"
    return note, entry, f"# robo-cleaner · SO-101 {name}\n\nv9.9.9\n"


@pytest.mark.parametrize(
    ("version", "name", "tag", "when"),
    [
        ("1.0.0", "v1.0", "v1.0.0", "PM이 승인하면"),
        ("1.0.0", "v1.0.0", "v1.0.0", "2027-01-05"),
        ("1.0.1", "v1.0.1", "v1.0.1", "PM이 승인하면"),
        ("1.1.0rc2", "v1.1.0-rc.2", "v1.1.0-rc.2", "바로"),
    ],
)
def test_pages_that_belong_to_a_version(version, name, tag, when):
    assert wrong(*pages(name, tag, when), version) == []


@pytest.mark.parametrize(
    ("old", "new", "place"),
    [
        ("# v1.0 ", "# v1.1 ", "title"),
        ("| v1.0 릴리스", "| v1.1 릴리스", "register"),
        ("SO-101 v1.0", "SO-101 v1.1", "guide"),
        ("버전 | v1.0 ", "버전 | v1.1 ", "version"),
        ("버전 | v1.0 ", "버전 | v1.0 <!-- v1.1 --> ", "version"),
        ("버전 | v1.0 ", "버전 | v1.0 | v1.1 ", "version"),  # nobody sees a third cell
        ("`b600e58`", "`b600e5`", "commit"),
        ("`b600e58`", "", "commit"),
        ("`v1.0.0`", "`v1.0`", "tag"),
        ("`v1.0.0`", "`v1.0.1`", "tag"),
        ("PM이 승인하면", "바로", "when"),
        ("PM이 승인하면", "승인 완료", "when"),  # nobody can tell which day it was
        ("PM이 승인하면", "2027-02-30", "when"),
        ("PM이 승인하면", "2027-W01", "when"),  # Python takes it for its Monday
        ("PM이 승인하면", "", "when"),
    ],
)
def test_the_place_that_somebody_forgot_is_told(old, new, place):
    texts = pages("v1.0", "v1.0.0", "PM이 승인하면")
    assert sum(text.count(old) for text in texts) == 1
    assert wrong(*(text.replace(old, new) for text in texts), "1.0.0") == [place]


@pytest.mark.parametrize("when", ["PM이 승인하면", "승인받은 뒤에 바로", ""])
def test_a_trial_waits_for_nobody(when):
    texts = pages("v1.1.0-rc.1", "v1.1.0-rc.1", when)
    assert wrong(*texts, "1.1.0rc1") == ["when"]


def test_the_documents_tell_the_version_of_the_package():
    """Who raises one of them has to raise the others. The tag that they name is the one
    to set. Whether Git has that tag is not looked at."""
    pages = "docs/release.md", "docs/register.md", "README.md"
    assert wrong(*map(read, pages), version()) == []


def test_the_lock_file_has_the_same_version():
    """uv changes both. A person who edits one of them forgets the other."""
    packages = tomllib.loads(read("uv.lock"))["package"]
    (own,) = (one for one in packages if one["name"] == "robo-cleaner")
    assert tag_of(own["version"]) == tag_of(version())
