"""Exercise local synchronization against isolated repositories, without GitHub."""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/Kwangseok-Won/robo-cleaner.git"
HELPER = ".git/robo-cleaner-sync.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="Needs Git")


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo).strip()


def invoke(repo, *args):
    return subprocess.check_output([sys.executable, "-I", *args], cwd=repo)


def scheduled(local):
    invoke(local, HELPER, "--scheduled")
    return (local / ".git/robo-cleaner-sync.log").read_bytes().splitlines()[-1]


@pytest.fixture
def clones(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    upstream = tmp_path / "upstream"
    local = tmp_path / "local copy"
    git(tmp_path, "init", "-q", "-b", "main", str(upstream))
    git(upstream, "config", "user.name", "Test")
    git(upstream, "config", "user.email", "test@example.invalid")
    (upstream / "note.md").write_bytes(b"old\n")
    (upstream / "other.md").write_bytes(b"untouched\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Original")
    git(tmp_path, "clone", "-q", "-c", "core.autocrlf=true", str(upstream), str(local))
    assert (local / "note.md").read_bytes() == b"old\r\n"
    git(local, "remote", "set-url", "origin", URL)
    git(local, "config", f"url.{upstream.as_uri()}.insteadOf", URL)
    for path in (".gitattributes", "scripts/sync_main.py", ".codex/hooks.json"):
        (upstream / path).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / path, upstream / path)
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Add LF and local sync")
    git(local, "pull", "--ff-only")
    invoke(local, "scripts/sync_main.py", "--install")
    assert (local / "note.md").read_bytes() == b"old\n"
    assert (local / HELPER).read_bytes() == (
        upstream / "scripts/sync_main.py"
    ).read_bytes()
    (upstream / "note.md").write_bytes(b"new\n")
    (upstream / "incoming").write_bytes(b"incoming\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Next")
    return local, upstream


def test_session_start_from_subdirectory(clones):
    local, upstream = clones
    extra = local / "private.txt"
    extra.write_bytes(b"keep\r\n")
    config = json.loads((local / ".codex/hooks.json").read_bytes())
    command = config["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    # The JSON command uses Git's own shell alias on both Linux and Windows.
    subprocess.run(shlex.split(command), cwd=local / "scripts", check=True)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert (local / "note.md").read_bytes() == b"new\n"
    assert extra.read_bytes() == b"keep\r\n"


def test_scheduled_preserves_unrelated_unstaged_edit(clones):
    local, upstream = clones
    (local / "other.md").write_bytes(b"editing\n")
    git(local, "add", "other.md")
    before = git(local, "rev-parse", "HEAD")
    assert b"skipped" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before
    assert git(local, "show", ":other.md") == b"editing"

    git(local, "restore", "--staged", "other.md")
    assert b"skipped" in invoke(local, HELPER)
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert (local / "note.md").read_bytes() == b"new\n"
    assert (local / "other.md").read_bytes() == b"editing\n"
    assert git(local, "diff", "--name-only") == b"other.md"


def test_scheduled_retries_after_overlap_clears(clones):
    local, upstream = clones
    note = local / "note.md"
    original = note.read_bytes()
    note.write_bytes(b"editing\n")
    assert b"skipped" in scheduled(local)
    assert note.read_bytes() == b"editing\n"
    note.write_bytes(original)
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert note.read_bytes() == b"new\n"


@pytest.mark.parametrize(
    "case",
    [
        "dirty",
        "staged",
        "branch",
        "untracked",
        "ignored",
        "directory",
        "diverged",
        "detached",
        "rebase",
    ],
)
def test_refuse_unsafe_update(clones, case):
    local, _ = clones
    if case in ("dirty", "staged"):
        (local / "note.md").write_bytes(b"editing\n")
        if case == "staged":
            git(local, "add", "note.md")
    elif case == "directory":
        (local / "incoming").mkdir()
    elif case == "diverged":
        git(
            local,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "Local only",
        )
    elif case == "detached":
        git(local, "switch", "--detach", "-q")
    elif case == "rebase":
        (local / ".git/rebase-merge").mkdir()
    elif case == "branch":
        git(local, "switch", "-qc", "topic")
    else:
        (local / "incoming").write_bytes(b"keep\n")
        if case == "ignored":
            (local / ".git/info/exclude").write_bytes(b"incoming\n")
    before = git(local, "rev-parse", "HEAD")
    assert b"skipped" in invoke(local, HELPER)
    assert b"skipped" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before
    if case in ("ignored", "untracked"):
        assert (local / "incoming").read_bytes() == b"keep\n"
    if case in ("dirty", "staged"):
        assert (local / "note.md").read_bytes() == b"editing\n"


def test_reject_alternate_index(clones, monkeypatch):
    local, _ = clones
    alternate = local / ".git/other-index"
    shutil.copyfile(local / ".git/index", alternate)
    before = git(local, "rev-parse", "HEAD")
    monkeypatch.setenv("GIT_INDEX_FILE", str(alternate))
    assert b"skipped" in invoke(local, HELPER)
    assert git(local, "rev-parse", "HEAD") == before


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("TEST_WINDOWS_TASK") != "1",
    reason="Registers a temporary task on a disposable Windows runner",
)
def test_windows_task(clones):
    import time
    from xml.etree import ElementTree

    local, upstream = clones
    name = "robo-cleaner-main-sync"
    worker = local / ".git/robo-cleaner-scheduled.py"
    log = local / ".git/robo-cleaner-sync.log"
    executable = str(Path(os.environ["SYSTEMROOT"]) / "System32/schtasks.exe")

    def task(action, *args):
        return subprocess.check_output([executable, action, "/TN", name, *args])

    # A developer's existing task must never be removed by this test.
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        pytest.skip("Requires a GitHub-hosted Windows runner")
    invoke(local, "scripts/sync_main.py", "--install-task")
    try:
        data = task("/Query", "/XML")
        # schtasks can emit console code-page text with a UTF-16 declaration.
        xml = ElementTree.fromstring(data if b"\0" in data else data.decode("oem"))
        assert xml.findtext(".//{*}Interval") == "PT5M"
        assert xml.findtext(".//{*}LogonType") == "InteractiveToken"
        # Task Scheduler omits the default RunLevel when exporting a task.
        assert xml.findtext(".//{*}RunLevel", "LeastPrivilege") == "LeastPrivilege"
        assert xml.findtext(".//{*}WorkingDirectory") == str(local)
        assert worker.read_bytes() == (local / "scripts/sync_main.py").read_bytes()
        assert "Fast-forwarded" in log.read_text(encoding="utf-8")
        # Changing the tracked script must not change the task's executable code.
        (local / "scripts/sync_main.py").write_text("raise RuntimeError()\n")
        (upstream / "note.md").write_bytes(b"next merge\n")
        git(upstream, "commit", "-qam", "Another update")
        task("/Run")
        for _ in range(45):
            time.sleep(1)
            if (local / "note.md").read_bytes() == b"next merge\n":
                break
        assert (local / "note.md").read_bytes() == b"next merge\n", (
            log.read_text(encoding="utf-8"),
            task("/Query", "/V", "/FO", "LIST"),
        )
        assert git(local, "diff", "--name-only") == b"scripts/sync_main.py"
        assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    finally:
        task("/Delete", "/F")
