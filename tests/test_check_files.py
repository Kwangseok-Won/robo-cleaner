"""scripts/check_files.py: names for Windows, and JSON for a browser.

Written by the coding agent and not by QA. QA has to review this file.
"""

import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_files.py"
CODE = runpy.run_path(str(SCRIPT))


@pytest.mark.parametrize(
    "name",
    [
        "docs/plan.md.",
        "docs/plan.md ",
        "docs/folder./a.md",
        "a:b.md",
        "docs/a\\b.md",
        "docs/그림?.md",
        "docs/aux",
        "docs/com1/a.md",
        "COM¹.log",
        "LPT³/test.txt",
        "CONIN$.md",
        "NUL .txt",
    ],
)
def test_a_name_that_windows_cannot_keep(name):
    (problem,) = CODE["name_problems"](["README.md", name])
    assert problem == f"{name!r}: Windows cannot keep this name"


def test_names_that_windows_takes_for_one():
    names = ["docs/집게a.md", "docs/집게A.md", "web/Pages/one.js", "web/pages/two.js"]
    assert list(CODE["name_problems"](names)) == [
        "'docs/집게A.md' and 'docs/집게a.md': one name for Windows",
        "'web/Pages' and 'web/pages': one name for Windows",
    ]


def test_names_that_are_fine():
    names = [
        ".github/a.yml",
        "docs/console.md",
        "docs/common/null.md",
        "docs/straße.md",  # NTFS keeps these two apart
        "docs/strasse.md",
        "docs/v1.2/집게 두 개.md",
        "docs/v1.2/집게 세 개.md",
    ]
    assert not list(CODE["name_problems"](names))


@pytest.mark.parametrize(
    ("name", "text", "problem"),
    [
        ("a.json", '{"time": NaN}', "a.json: NaN is not a number for a browser"),
        (
            "a.jsonl",
            '{"a": 1}\n{"a": [-Infinity]}\n',
            "a.jsonl:2: -Infinity is not a number for a browser",
        ),
        ("a.json", '{"a": 1, "a": 2}', "a.json: A key is there twice"),
        ("a.json", "{a: 1}", "a.json: Expecting property name"),
        ("a.jsonl", '{"a": 1}\n\n{"a": 2}\n', "a.jsonl:2: Expecting value"),
        ("a.jsonl", "1\r2\n", "a.jsonl:1: Extra data"),
        ("a.JSON", "[1,]", "a.JSON: Illegal trailing comma"),
    ],
)
def test_json_that_a_browser_cannot_read(tmp_path, monkeypatch, name, text, problem):
    monkeypatch.chdir(tmp_path)
    Path(name).write_text(text, encoding="utf-8", newline="")
    (found,) = CODE["json_problems"]([name])
    assert found.startswith(problem)


def test_a_link_is_no_json_on_windows(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("data.txt").write_text("{}", encoding="utf-8")
    try:
        Path("data.json").symlink_to("data.txt")
    except OSError:
        pytest.skip("Links need more rights here")
    found = list(CODE["json_problems"](["data.json"]))
    assert found == ["data.json: Windows may keep a link as a text"]


def test_json_that_is_fine(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".vscode").mkdir()
    files = {
        "words.json": '{"note": "loss: NaN", "NaN": ["Infinity"]}',
        "words.jsonl": '{"reason": "value: Infinity\u2028next"}\n{"a": -1.5e3}',
        "windows.jsonl": '{"a": 1}\r\n{"a": 2}\r\n',
        ".vscode/settings.json": '{\n  // a note\n  "a": 1\n}\n',
        "note.md": '{"time": NaN}',
    }
    for name, text in files.items():
        Path(name).write_text(text, encoding="utf-8")
    assert not list(CODE["json_problems"]([*files, "deleted.json"]))


def test_what_git_is_about_to_track_is_checked(tmp_path, monkeypatch):
    for key in [key for key in os.environ if key.startswith("GIT_")]:
        monkeypatch.delenv(key)

    def run(*command, **more):
        return subprocess.run(
            command,
            check=False,
            cwd=tmp_path,
            capture_output=True,
            encoding="utf-8",
            **more,
        )

    run("git", "init", "-q")
    (tmp_path / "그래프.json").write_text("[NaN]", encoding="utf-8")
    check = (sys.executable, "-X", "utf8", str(SCRIPT))
    assert run(*check).returncode == 0  # Git does not know the file
    run("git", "add", ".")
    # Two entries for one name. A folder on Windows could not have both files.
    blob = run("git", "hash-object", "-w", "--stdin", input="").stdout.strip()
    for name in ("집게a.md", "집게A.md"):
        run("git", "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    done = run(*check)
    assert done.returncode == 1
    assert done.stdout.splitlines() == [
        "'집게A.md' and '집게a.md': one name for Windows",
        "그래프.json: NaN is not a number for a browser",
    ]
