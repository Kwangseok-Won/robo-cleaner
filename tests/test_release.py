"""docs/release.md: the package, its lock file and the documents tell one version."""

import re
import tomllib
from typing import NamedTuple

import pytest

from robo_cleaner.config import ROOT

# Three numbers without a zero before them. No other word than rc is used behind them,
# and uv writes 1.1.0-rc.1 as 1.1.0rc1.
NUMBER = r"(?:0|[1-9][0-9]*)"
FORM = rf"({NUMBER}\.{NUMBER}\.{NUMBER})(?:(?:-rc\.|rc)({NUMBER}))?"


# How a row says that a trial gets its tag without waiting for anybody. The sentence is
# fixed, because there are too many ways to say that something waits. Only the particle
# follows the number: 은 behind rc.1, 는 behind rc.2.
AT_ONCE = "태그 `{}`{} 바로 붙입니다"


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


class Told(NamedTuple):
    """What a row about the version says."""

    name: str
    commit: str  # the one that was evaluated
    tag: str  # the one to set
    at_once: bool  # whether it says so in the words of AT_ONCE


def told(text, row):
    """Read this row of a table. Other places may tell of other versions."""
    (line,) = re.findall(rf"^\| {row} \|.*$", text, re.MULTILINE)
    # Two cells. The line behind the second one may be left out. Nobody would see a
    # third cell, because the heading has none for it.
    cells = line.strip().removeprefix("|").removesuffix("|")
    _, words = re.split(r"(?<!\\)\|", cells)
    # As a reader sees them: without the marks of a new line, a link and bold text.
    words = re.sub(r"\*\*|\[|\]\([^)]*\)", "", re.sub(r"<br ?/?>", " ", words))
    if re.search(r"<|~~", words):  # a comment, for example
        raise ValueError("A reader may not see all of this row")
    (name,) = re.findall(r"^ (\S+)\. ", words)
    (commit,) = re.findall(r"평가한 커밋\S* `([0-9a-f]{7,40})`", words)
    (tag,) = re.findall(r"태그\S* `(v[^`]*)`", words)
    # The whole sentence, so that nothing in it can take the promise back.
    sentences = re.split(r"\.(?:\s+|$)", words.strip())
    at_once = any(AT_ONCE.format(tag, particle) in sentences for particle in "은는")
    return Told(name, commit, tag, at_once)


def fits(row, version):
    """Whether this row belongs to the version. A trial gets its tag to be tried out, so
    the row has to say that nobody waits for an approval. A release must not say so."""
    ready = row.at_once == ("-" in row.tag)
    return row.name in names(version) and row.tag == tag_of(version) and ready


def same_commit(one, other):
    """A name may be cut short, so the shorter one has to begin the longer one."""
    return one.startswith(other) or other.startswith(one)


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


def test_only_one_row_tells_what_is_handed_over():
    row = "| 버전 | v1.0. 평가한 커밋은 `b600e58`이고, 태그 `v1.0.0`은 승인하면 |"
    text = f"{row}\n\n시험판은 태그 `v1.1.0-rc.1`입니다.\n"
    assert told(text, "버전") == ("v1.0", "b600e58", "v1.0.0", False)
    for lost in ("v1.0. ", "평가한 커밋은 ", "태그 `v1.0.0`은 ", "| 버전 "):
        with pytest.raises(ValueError, match="to unpack"):
            told(text.replace(lost, ""), "버전")
    with pytest.raises(ValueError, match="to unpack"):  # a third cell is not shown
        told(text.replace("v1.0. ", "v1.0. | "), "버전")
    open_end = text.replace("승인하면 |", "승인하면")
    assert open_end != text and told(open_end, "버전") == told(text, "버전")
    trial = "| 버전 | v1.1.0-rc.1. 평가한 커밋은 `b600e58`입니다."
    trial += " 태그 `v1.1.0-rc.1`은 바로 붙입니다. PM이 승인하면 정식판을 냅니다 |"
    assert told(trial, "버전") == ("v1.1.0-rc.1", "b600e58", "v1.1.0-rc.1", True)
    for hidden in ("<!-- 태그 `v1.0.0`은 -->", "~~태그 `v1.0.0`은~~"):
        with pytest.raises(ValueError, match="may not see"):
            told(text.replace("태그 `v1.0.0`은", hidden), "버전")
    marked = "| 버전 | **v1.0**.<br />평가한 커밋은 [`b600e58`](x), 태그 **`v1.0.0`** |"
    assert told(marked, "버전") == told(text, "버전")
    # Any particle, and a longer name of the commit.
    whole = "| 코드 | v1.1.0. 평가한 커밋이 `0123456789`이고 태그는 `v1.1.0`이다 |"
    assert told(whole, "코드") == ("v1.1.0", "0123456789", "v1.1.0", False)


@pytest.mark.parametrize(
    ("version", "name", "tag", "at_once", "fit"),
    [
        ("1.0.0", "v1.0", "v1.0.0", False, True),  # it waits, or it was approved
        ("1.0.0", "v1.1", "v1.0.0", False, False),
        ("1.0.0", "v1.0", "v1.0", False, False),
        ("1.0.0", "v1.0", "v1.0.0", True, False),  # only a trial may say this
        ("1.1.0rc1", "v1.1.0-rc.1", "v1.1.0-rc.1", True, True),
        ("1.1.0rc1", "v1.1.0-rc.1", "v1.1.0-rc.1", False, False),
    ],
)
def test_which_row_belongs_to_a_version(version, name, tag, at_once, fit):
    assert fits(Told(name, "b600e58", tag, at_once), version) is fit


@pytest.mark.parametrize(
    ("sentence", "at_once"),
    [
        ("태그 `v1.1.0-rc.1`은 바로 붙입니다", True),
        ("태그 `v1.1.0-rc.1`은 바로 붙입니다.", True),
        ("태그 `v1.1.0-rc.2`는 바로 붙입니다", True),
        ("<br />태그 `v1.1.0-rc.1`은 바로 붙입니다.<br />정식판은 뒤에 냅니다", True),
        ("태그 `v1.1.0-rc.1`은 PM이 승인하면 붙입니다", False),
        ("태그 `v1.1.0-rc.1`은 PM 승인 후에만 붙입니다", False),
        ("태그 `v1.1.0-rc.1`은 승인받은 뒤에 바로 붙입니다", False),
        ("PM이 승인하면 태그 `v1.1.0-rc.1`은 바로 붙입니다", False),
        ("태그 `v1.1.0-rc.1`은 바로 붙입니다만 승인을 기다립니다", False),
        ("태그 `v1.1.0-rc.1`은 바로 붙입니다 (승인을 받은 뒤에)", False),
        ("태그 `v1.1.0-rc.1`입니다", False),
    ],
)
def test_a_trial_says_in_fixed_words_that_nobody_waits(sentence, at_once):
    for end in ("입니다", ""):  # of the sentence before
        row = f"| 버전 | v1.1.0-rc.1. 평가한 커밋은 `b600e58`{end}. {sentence} |"
        assert told(row, "버전").at_once is at_once


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("b600e58", "b600e58", True),
        ("b600e58", "b600e58a1c", True),
        ("b600e58a1c", "b600e58", True),
        ("1234567a", "1234567b", False),  # the first seven are the same
        ("1234567a", "1234567bc", False),
        ("1234567", "2345678", False),
    ],
)
def test_two_names_of_one_commit(one, other, same):
    assert same_commit(one, other) is same


def test_the_documents_tell_the_version_of_the_package():
    """Who raises one of them has to raise the others. The tag that they name is the one
    to set after the approval. Whether Git has that tag is not looked at."""
    note, register = read("docs/release.md"), read("docs/register.md")
    (title,) = re.findall(r"\A# (\S+) 릴리스 노트$", note, re.MULTILINE)
    (entry,) = re.findall(r"^\| \S+ \| (\S+) 릴리스 노트 \|", register, re.MULTILINE)
    row, handed = told(note, "버전"), told(register, "코드")
    assert same_commit(row.commit, handed.commit)
    assert fits(row, version()) and fits(handed, version())
    assert {title, entry} <= names(version())


def test_the_lock_file_has_the_same_version():
    """uv changes both. A person who edits one of them forgets the other."""
    packages = tomllib.loads(read("uv.lock"))["package"]
    (own,) = (one for one in packages if one["name"] == "robo-cleaner")
    assert tag_of(own["version"]) == tag_of(version())
