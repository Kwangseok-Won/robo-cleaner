"""Opt-in local synchronization. Run from the root of a normal clone."""

import argparse
import csv
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

INSTALLED = Path(".git/robo-cleaner-sync.py")
WORKER = Path(".git/robo-cleaner-scheduled.py")
LOG = Path(".git/robo-cleaner-sync.log")
TASK = "robo-cleaner-main-sync"
GIT = "git"
REMOTE = "refs/remotes/origin/main"
PROJECT = "https://github.com/kwangseok-won/robo-cleaner"
OPERATIONS = (
    "index.lock",
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "rebase-apply",
    "rebase-merge",
    "sequencer",
    "BISECT_START",
)


def git(*args, timeout=None):
    return subprocess.check_output(
        [GIT, "--no-optional-locks", *args],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    )


def ready():
    if any(
        key in os.environ
        for key in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        )
    ):
        return False
    if not Path(".git").is_dir() or any(Path(".git", op).exists() for op in OPERATIONS):
        return False
    if git("symbolic-ref", "-q", "HEAD").strip() != b"refs/heads/main":
        return False
    if (
        git("rev-parse", "--symbolic-full-name", "@{upstream}").strip()
        != REMOTE.encode()
    ):
        return False
    urls = git("config", "--get-all", "remote.origin.url").decode().splitlines()
    if len(urls) != 1 or urls[0].lower().removesuffix(".git") != PROJECT:
        return False
    # Reject hidden changes (assume-unchanged or skip-worktree) and sparse trees.
    return all(
        row.startswith(b"H ") for row in git("ls-files", "-v", "-z").split(b"\0") if row
    )


def tracked_changes():
    return git(
        "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none"
    )


def normalize():
    """Only migrate CRLF files that reproduce the index byte for byte as LF."""
    converted = []
    for row in git("ls-files", "--eol", "-z").split(b"\0"):
        attrs, _, name = row.partition(b"\t")
        if b"i/lf" not in attrs or b"eol=lf" not in attrs:
            continue
        if b"w/crlf" not in attrs and b"w/mixed" not in attrs:
            continue
        path = Path(os.fsdecode(name))
        if path.is_symlink() or path.stat().st_nlink != 1:
            continue
        original = path.read_bytes()
        data = original.replace(b"\r\n", b"\n")
        if data == git("show", ":" + path.as_posix()) and path.read_bytes() == original:
            path.write_bytes(data)
            converted.append(path.as_posix())
    if converted:
        # A CRLF checkout may still cache the old file sizes in the index.
        git("diff", "--quiet", "--", *converted)
        git("add", "--renormalize", "--", *converted)
        git("diff", "--cached", "--quiet")
    print(f"Converted {len(converted)} tracked files to LF.")


def incoming_conflict(target):
    added = git(
        "diff",
        "--no-renames",
        "--diff-filter=A",
        "--name-only",
        "-z",
        "HEAD",
        target,
        "--",
    )
    for name in added.split(b"\0"):
        if not name:
            continue
        path = Path(os.fsdecode(name))
        if os.path.lexists(path):
            return True
        for parent in path.parents:
            if parent != Path(".") and (
                parent.is_symlink()
                or parent.is_junction()
                or (parent / ".git").exists()
                or (parent.exists() and not parent.is_dir())
            ):
                return True
    return False


def sync(install, scheduled=False):
    if not ready():
        return "Requires the main checkout tracking this project's HTTPS origin/main."
    if install:
        git("diff", "--cached", "--quiet")
        git("diff", "--quiet")
        git("merge-base", "--is-ancestor", "HEAD", REMOTE)
        source = Path(__file__).read_bytes()
        if source != git("show", "HEAD:scripts/sync_main.py"):
            return "Review local changes to the installer first."
        normalize()
    if not scheduled and tracked_changes():
        return "Tracked changes found."
    if install:
        if INSTALLED.exists() and INSTALLED.read_bytes() != source:
            return "Review the previous installation before replacing it."
        if not INSTALLED.exists():
            with INSTALLED.open("xb") as out:
                out.write(source)
        print("Local helper installed. Check /hooks in Codex CLI.")

    before = git("rev-parse", "HEAD").decode().strip()
    git(
        "fetch",
        "--no-tags",
        "--no-write-fetch-head",
        "--no-prune",
        "--no-recurse-submodules",
        "--refmap=",
        "origin",
        "refs/heads/main:" + REMOTE,
        timeout=20,
    )
    target = git("rev-parse", REMOTE).decode().strip()
    if before == target:
        report(f"Local main is current at {before[:12]}.", scheduled)
        return None
    try:
        git("merge-base", "--is-ancestor", before, target)
    except subprocess.CalledProcessError:
        return "Local commits or diverged history. Fast-forward unavailable."
    if not ready() or git("rev-parse", "HEAD").decode().strip() != before:
        return "Checkout changed during fetch."
    if scheduled:
        if git("diff", "--cached", "--name-only", "-z"):
            return "Staged changes found."
        # Git also checks the index and worktree during the actual fast-forward.
        dirty = git("diff", "--name-only", "-z").split(b"\0")
        if dirty != [b""]:
            incoming = git("diff", "--no-renames", "--name-only", "-z", before, target)
            if set(dirty[:-1]).intersection(incoming.split(b"\0")):
                return "Local edits overlap incoming changes."
    elif tracked_changes():
        return "Tracked changes found during fetch."
    if incoming_conflict(target):
        return "Incoming path would overlap a local file or directory."
    git(
        "merge",
        "--ff-only",
        "--no-autostash",
        "--no-overwrite-ignore",
        "--no-edit",
        "--no-stat",
        target,
    )
    report(f"Fast-forwarded local main to {target[:12]}.", scheduled)
    return None


def report(message, scheduled):
    if scheduled:
        # pythonw has no console. Keep only the last attempt, without file names.
        line = f"{datetime.now().isoformat(timespec='seconds')} {message}\n"
        LOG.write_text(line, encoding="utf-8")
    else:
        print(message)


def task_xml(root, pythonw, git_exe, sid):
    start = (datetime.now() + timedelta(minutes=1)).isoformat(timespec="seconds")
    args = subprocess.list2cmdline(
        ["-I", "-S", str(root / WORKER), "--scheduled", git_exe]
    )
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers>
    <TimeTrigger>
      <Repetition><Interval>PT5M</Interval></Repetition>
      <StartBoundary>{start}</StartBoundary>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Owner">
      <UserId>{escape(sid)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
  </Settings>
  <Actions Context="Owner">
    <Exec>
      <Command>{escape(str(pythonw))}</Command>
      <Arguments>{escape(args)}</Arguments>
      <WorkingDirectory>{escape(str(root))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def install_task():
    if sys.platform != "win32":
        sys.exit("Run --install-task on the Windows computer holding the clone.")
    if not ready():
        sys.exit(
            "Run from the main checkout tracking this project's HTTPS origin/main."
        )
    # uv run --isolated uses a temporary environment. Pin its base interpreter.
    pythonw = Path(sys.base_prefix) / "pythonw.exe"
    if not pythonw.is_file():
        sys.exit("The Python installation must include pythonw.exe.")
    system = Path(os.environ["SYSTEMROOT"]) / "System32"
    identity = subprocess.check_output(
        [system / "whoami.exe", "/user", "/fo", "csv", "/nh"]
    )
    sid = next(csv.reader([identity.decode("ascii", "replace")]))[-1]
    source = Path(__file__).read_bytes()
    if WORKER.exists():
        if WORKER.is_symlink() or WORKER.read_bytes() != source:
            sys.exit("Review the existing scheduled helper before replacing it.")
    else:
        with WORKER.open("xb") as out:
            out.write(source)
    with tempfile.TemporaryDirectory() as temp:
        xml = Path(temp) / "task.xml"
        xml.write_text(task_xml(Path.cwd(), pythonw, GIT, sid), encoding="utf-16")
        # No /F: do not replace an existing task, even for another clone.
        subprocess.run(
            [system / "schtasks.exe", "/Create", "/TN", TASK, "/XML", xml],
            stdin=subprocess.DEVNULL,
            check=True,
        )
    print(f"Registered {TASK} for {Path.cwd()}.")
    subprocess.run([sys.executable, "-I", "-S", WORKER, "--scheduled", GIT], check=True)
    print(LOG.read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true", help="Migrate LF and opt in.")
    mode.add_argument(
        "--install-task", action="store_true", help="Schedule on Windows."
    )
    mode.add_argument("--scheduled", nargs="?", const="git", metavar="GIT")
    options = parser.parse_args()
    if options.install_task:
        os.environ["NODEFAULTCURRENTDIRECTORYINEXEPATH"] = "1"
        GIT = shutil.which("git") or sys.exit("Git for Windows is required.")
        install_task()
        sys.exit(0)
    if options.scheduled:
        GIT = options.scheduled
    try:
        reason = sync(options.install, bool(options.scheduled))
    except OSError, subprocess.SubprocessError, UnicodeError:
        reason = "Check Git status, connectivity and fast-forward eligibility."
    if reason:
        report("Local sync skipped. " + reason, bool(options.scheduled))
        sys.exit(1 if options.install else 0)
