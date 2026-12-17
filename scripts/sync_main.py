"""Opt-in local Codex synchronization. Run from the root of a normal clone."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

INSTALLED = Path(".git/robo-cleaner-sync.py")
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
        ["git", "--no-optional-locks", *args],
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


def sync(install):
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
    if tracked_changes():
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
        print("Local main is current.")
        return None
    git("merge-base", "--is-ancestor", before, target)
    if not ready() or git("rev-parse", "HEAD").decode().strip() != before:
        return "Checkout changed during fetch."
    if tracked_changes():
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
    print(f"Fast-forwarded local main to {target[:12]}.")
    return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Migrate LF and opt in.")
    options = parser.parse_args()
    try:
        reason = sync(options.install)
    except OSError, subprocess.SubprocessError, UnicodeError:
        reason = "Check Git status, connectivity and fast-forward eligibility."
    if reason:
        print("Local sync skipped.", reason)
        sys.exit(1 if options.install else 0)
