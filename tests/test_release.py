"""docs/release.md: the package, its lock file and the documents tell one version."""

import re
import tomllib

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


def told(text, row):
    """What this row of a table tells: the name of the version, the commit that was
    evaluated, and the tag to set. Other places may have those of other versions."""
    (line,) = re.findall(rf"^\| {row} \| (.*)$", text, re.MULTILINE)
    (name,) = re.findall(r"^(\S+)\. ", line)
    (commit,) = re.findall(r"평가한 커밋\S* `([0-9a-f]{7,40})`", line)
    (tag,) = re.findall(r"태그\S* `(v[^`]*)`", line)
    return name, commit, tag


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
    row = "| 버전 | v1.0. 평가한 커밋은 `b600e58`이고, 태그 `v1.0.0`은 |"
    text = f"{row}\n\n시험판은 태그 `v1.1.0-rc.1`입니다.\n"
    assert told(text, "버전") == ("v1.0", "b600e58", "v1.0.0")
    for lost in ("v1.0. ", "평가한 커밋은 ", "태그 `v1.0.0`은 ", "| 버전 "):
        with pytest.raises(ValueError, match="to unpack"):
            told(text.replace(lost, ""), "버전")
    # Any particle, and a longer name of the commit.
    whole = "| 코드 | v1.1.0. 평가한 커밋이 `0123456789`이고 태그는 `v1.1.0`이다 |"
    assert told(whole, "코드") == ("v1.1.0", "0123456789", "v1.1.0")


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
    assert same_commit(row[1], handed[1])
    assert row[-1] == handed[-1] == tag_of(version())
    assert {title, row[0], handed[0], entry} <= names(version())


def test_the_lock_file_has_the_same_version():
    """uv changes both. A person who edits one of them forgets the other."""
    packages = tomllib.loads(read("uv.lock"))["package"]
    (own,) = (one for one in packages if one["name"] == "robo-cleaner")
    assert tag_of(own["version"]) == tag_of(version())
