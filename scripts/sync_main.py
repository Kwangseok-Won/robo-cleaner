"""Opt-in local synchronization. Run from the root of a normal clone."""

import argparse
import contextlib
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

INSTALLED = Path(".git/robo-cleaner-sync.py")
WORKER = Path(".git/robo-cleaner-scheduled.py")
LOG = Path(".git/robo-cleaner-sync.log")
TASK = "robo-cleaner-main-sync"
VERSION = "v2.2"
BACKUP = Path(f".git/robo-cleaner-scheduled.before-{VERSION}.bak")
# Digest of the unmodified v1 scheduled copy, before overlap support.
V1 = "c5e5bffbccc4e0a49b006dea0abd7e9091b6fa746810f7037d88d57ebff5d06c"
# The repository installer and the standalone release have different bytes.
V2 = {
    "af2ae772208cdf38863fb988a8bcf429fbdbe601987bb26dd0dedf71d205f128",
    "0415590a8d1d0bae7477fe1b635d5bc41b5cb83c7c277739295a63cb33e951e5",
}
V21 = {
    "6051320de0c7cd379634ad10a6f2a966dc1c00fbbc89a7a199a042bfac41f9b2",
    "bbe49eb654e100bbe0ad417aff3499d920782c6e22a6fcf9fec6e0efda143266",
}
GIT = "git"
REMOTE = "refs/remotes/origin/main"
PROJECT = "https://github.com/kwangseok-won/robo-cleaner"
# Without REBASE_HEAD, which Git leaves behind when a rebase has ended.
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


STORE = Path(".git/robo-cleaner-backups")
JOURNAL = Path(".git/robo-cleaner-pending.json")
LOCK = Path(".git/robo-cleaner-sync.lock")
LIMIT = 2 * 1024 * 1024


class PauseError(Exception):
    """Expected safety stop, without disclosing any file content."""


def check(condition, message):
    if not condition:
        raise PauseError(message)


def ordinary(p):
    return (
        p.is_file()
        and not p.is_symlink()
        and not p.is_junction()
        and p.stat().st_nlink == 1
    )


def folder(p):
    return p.is_dir() and not p.is_symlink() and not p.is_junction()


def new_file(path, data):
    with path.open("xb") as fp:
        fp.write(data)
        fp.flush()
        os.fsync(fp.fileno())
    check(path.read_bytes() == data, "File verification failed.")


def publish(path, data):
    temp = path.with_name(path.name + "." + uuid.uuid4().hex)
    new_file(temp, data)
    os.replace(temp, path)


@contextlib.contextmanager
def exclusive():
    check(not os.path.lexists(LOCK) or ordinary(LOCK), "Check the lock path.")
    with LOCK.open("a+b") as lock:
        if not lock.tell():
            lock.write(b"\0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def git(*args, timeout=30):
    return subprocess.check_output(
        [GIT, "--no-optional-locks", "--literal-pathspecs", *args],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    )


def rev(name):
    return git("rev-parse", "--verify", name).strip().decode("ascii")


def names(*args):
    return {n.decode("utf-8") for n in git(*args).split(b"\0") if n}


def ready():
    check(
        not any(
            k in os.environ
            for k in (
                "GIT_DIR",
                "GIT_WORK_TREE",
                "GIT_INDEX_FILE",
                "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            )
        ),
        "Alternate Git environment.",
    )
    check(
        not any(os.path.lexists(Path(".git", item)) for item in OPERATIONS),
        "Git operation in progress.",
    )
    check(
        git("symbolic-ref", "-q", "HEAD").strip() == b"refs/heads/main", "Not on main."
    )
    check(
        git("rev-parse", "--symbolic-full-name", "@{upstream}").strip()
        == REMOTE.encode(),
        "Check main upstream.",
    )
    check(
        Path(git("rev-parse", "--show-toplevel").decode().strip()) == Path.cwd(),
        "Unexpected Git worktree.",
    )
    urls = git("config", "--get-all", "remote.origin.url").decode().splitlines()
    check(
        len(urls) == 1 and urls[0].lower().removesuffix(".git") == PROJECT,
        "Unexpected origin.",
    )
    check(
        git("remote", "get-url", "origin").decode().strip().lower().removesuffix(".git")
        == PROJECT,
        "Unexpected origin rewrite.",
    )
    check(
        all(
            row.startswith(b"H ")
            for row in git("ls-files", "-v", "-z").split(b"\0")
            if row
        ),
        "Hidden or unresolved index entries.",
    )
    check(not git("diff", "--cached", "--name-only", "-z", "--"), "Staged changes.")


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
        if not ordinary(path):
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


def safe_path(name):
    p = Path(name)
    check(
        not p.anchor
        and p.as_posix() == name
        and len(p.parts) > 0
        and not any(
            part.lower() == ".git"
            or part == ".."
            or ":" in part
            or part.endswith((" ", "."))
            for part in p.parts
        ),
        "Invalid relative path.",
    )
    check(
        all(
            not os.path.lexists(parent)
            or (
                folder(parent)
                and (parent == Path(".") or not os.path.lexists(parent / ".git"))
            )
            for parent in p.parents
        ),
        "Linked or conflicting parent directory.",
    )
    return p


def check_replaceable(path, name):
    """Git would stop half-way, and every later run would stop at its traces."""
    try:
        path.rename(path)  # nothing happens, but Windows asks for the same right
    except PermissionError as exc:
        shared = getattr(exc, "winerror", None) == 32  # a sharing violation
        raise PauseError(
            f"Another program has {name} open."
            if shared
            else f"No permission to replace {name}."
        ) from exc


def paths(old, new):
    incoming = names("diff", "--no-renames", "--name-only", "-z", old, new, "--")
    added = names(
        "diff", "--no-renames", "--diff-filter=A", "--name-only", "-z", old, new, "--"
    )
    dirty = names("diff", "--no-renames", "--name-only", "-z", "--")
    check(
        len({n.casefold() for n in incoming | dirty}) == len(incoming | dirty),
        "Case-insensitive filename collision.",
    )
    for name in incoming:
        p = safe_path(name)
        if name in added:
            check(
                not os.path.lexists(p),
                "Incoming path overlaps a local file or directory.",
            )
        else:
            check(ordinary(p), "Incoming update to a missing, linked or special file.")
            check_replaceable(p, name)
    both = dirty & incoming
    if both:
        modified = names(
            "diff",
            "--no-renames",
            "--diff-filter=M",
            "--name-only",
            "-z",
            old,
            new,
            "--",
        )
        check(
            both <= modified and len(both) <= 32,
            "Rename, deletion or too many overlapping paths.",
        )
        check(
            not any(Path(n).name == ".gitattributes" for n in incoming | dirty),
            "Attribute change with overlapping edits.",
        )
    return sorted(both)


def blob(commit, name):
    key = commit + ":" + name
    check(int(git("cat-file", "-s", key)) <= LIMIT, "Large overlapping file.")
    return git("cat-file", "blob", key)


def json_settings(data):
    # Strip comments and trailing commas for validation, never for writing.
    source = data.decode("utf-8-sig")
    quoted = r'"(?:\\.|[^"\\])*"'
    source = re.sub(
        "(" + quoted + r")|//[^\n]*|/\*.*?\*/",
        lambda m: m[1] or " ",
        source,
        flags=re.DOTALL,
    )
    source = re.sub("(" + quoted + r")|,(?=\s*[}\]])", lambda m: m[1] or "", source)

    def unique(items):
        check(len(dict(items)) == len(items), "Duplicate JSON settings key.")
        return dict(items)

    value = json.loads(source, object_pairs_hook=unique)
    check(isinstance(value, dict), "Unexpected VS Code settings format.")
    return value


def validate_fields(base, mine, other, result):
    """Check each setting in its original table without rewriting either format."""
    missing = object()

    def verify(old, local, remote, merged):
        items = (old, local, remote, merged)
        if all(isinstance(item, dict) for item in items):
            for key in old.keys() | local.keys() | remote.keys() | merged.keys():
                verify(*(table.get(key, missing) for table in items))
            return
        # Treat arrays as a unit. Keep missing, null, boolean and numeric
        # values distinct even where Python equality would conflate them.
        a, b, c, actual = map(repr, items)
        check(a in (b, c) or b == c, "Competing setting values.")
        check(actual == (c if a == b else b), "Setting changed unexpectedly.")

    verify(base, mine, other, result)


def merge_ignore(old, local, remote):
    """Preserve the upstream file and a local suffix of ordinary ignore rules."""
    check(
        (not old or old.endswith(b"\n")) and local.startswith(old) and remote,
        "Expected a local append to .gitignore.",
    )
    tail = local[len(old) :]

    def sensitive(data):
        return [
            line
            for line in data.split(b"\n")
            if line.lstrip().startswith(b"!") or b"\\" in line
        ]

    # Appending a positive rule cannot unignore a path. Never interleave the
    # suffix with changed exceptions or combine two independent rule removals.
    check(
        not sensitive(tail) and sensitive(old) == sensitive(remote),
        "Competing ignore rules.",
    )
    if remote == tail or remote.endswith(b"\n" + tail):
        return remote
    if remote.startswith(old) and tail.endswith(b"\n" + remote[len(old) :]):
        return local
    return remote + (b"" if remote.endswith(b"\n") else b"\n") + tail


def replace_bullet(old, local, remote):
    """Resolve one edited AGENTS.md item only if it is still unambiguous."""
    before, mine, after = (data.split(b"\n") for data in (old, local, remote))
    check(len(before) == len(mine), "List structure changed.")
    changes = [i for i, (a, b) in enumerate(zip(before, mine, strict=True)) if a != b]
    check(len(changes) == 1, "Multiple overlapping changes.")
    i = changes[0]
    item, replacement = before[i], mine[i]
    check(
        item.startswith(b"- ")
        and replacement.startswith(b"- ")
        and replacement[2:].strip()
        and before.count(item) == after.count(item) == 1
        and replacement not in after,
        "Ambiguous or competing list edits.",
    )

    def section(lines, position):
        heading = None
        fence = None
        for line in lines[:position]:
            stripped = line.lstrip()
            if fence:
                if stripped.rstrip() == fence:
                    fence = None
            elif stripped.startswith((b"```", b"~~~")):
                fence = stripped[:3]
            elif line.startswith(b"#"):
                heading = line
        check(fence is None, "List item inside a code block.")
        return heading

    j = after.index(item)
    check(
        section(before, i) == section(after, j)
        and i > 0
        and j > 0
        and before[i - 1] == after[j - 1]
        and i + 1 < len(before)
        and j + 1 < len(after)
        and before[i + 1].startswith(b"- ")
        and after[j + 1].startswith(b"- "),
        "List context changed.",
    )
    after[j] = replacement
    return b"\n".join(after)


def combine(name, base, mine, other, scratch):
    for data in (base, mine, other):
        check(
            b"\x00" not in data and b"\r" not in data.replace(b"\r\n", b""),
            "Binary or unsupported text.",
        )
        data.decode("utf-8")
    check(
        not (b"\r\n" in mine and b"\n" in mine.replace(b"\r\n", b"")),
        "Mixed local line endings.",
    )
    crlf = b"\r\n" in mine
    old, local, remote = (x.replace(b"\r\n", b"\n") for x in (base, mine, other))
    if local == remote or remote == old:
        result = local
    elif local == old:
        result = remote
    elif Path(name).name == ".gitignore":
        result = merge_ignore(old, local, remote)
    else:
        for key, content in (("local", local), ("base", old), ("remote", remote)):
            new_file(scratch / key, content)
        try:
            result = git(
                "merge-file",
                "-p",
                str(scratch / "local"),
                str(scratch / "base"),
                str(scratch / "remote"),
            )
        except subprocess.CalledProcessError as exc:
            if name != "AGENTS.md" or exc.returncode != 1:
                raise PauseError("Overlapping text edits.") from None
            result = replace_bullet(old, local, remote)
    if name == ".vscode/settings.json":
        validate_fields(*map(json_settings, (old, local, remote, result)))
    elif name == "pyproject.toml":
        validate_fields(
            *(
                tomllib.loads(data.decode("utf-8"))
                for data in (old, local, remote, result)
            )
        )
    return result.replace(b"\n", b"\r\n") if crlf else result


def prepare(old, new, overlap):
    edits = {}
    for name in overlap:
        path = safe_path(name)
        check(
            ordinary(path) and path.stat().st_size <= LIMIT,
            "Oversized or unusual local file.",
        )
        for commit in (old, new):
            entry = git("ls-tree", "-z", commit, "--", name)
            check(entry.startswith(b"100644 blob "), "Not an ordinary text file.")
        attrs = git(
            "check-attr",
            "-z",
            "filter",
            "working-tree-encoding",
            "text",
            "eol",
            "--",
            name,
        ).split(b"\0")[2::3]
        check(
            attrs[:2] == [b"unspecified"] * 2
            and attrs[2] != b"unset"
            and attrs[3] == b"lf",
            "Binary file, custom checkout filter or encoding.",
        )
        local = path.read_bytes()
        base = blob(old, name)
        other = blob(new, name)
        with tempfile.TemporaryDirectory(dir=Path(".git")) as tmp:
            try:
                merged = combine(name, base, local, other, Path(tmp))
            except PauseError as exc:
                raise PauseError(f"{name}: {exc}") from None
            except ValueError, RecursionError:
                raise PauseError(f"{name}: Invalid encoding or file format.") from None
        edits[name] = (local, base, other, merged)
    return edits


def move(src, dst):
    # Never replace a late save. Windows rename fails if dst is already taken.
    if os.name == "nt":
        src.rename(dst)
    else:
        os.link(src, dst)
        src.unlink()


def swap(path, expected, proposed, archive):
    check(ordinary(path) and path.read_bytes() == expected, "File changed during sync.")
    check(not os.path.lexists(archive), "Backup file exists.")
    path.rename(archive)
    try:
        check(
            archive.read_bytes() == expected,
            "Concurrent edit captured. Original saved.",
        )
        move(proposed, path)
    finally:
        if not os.path.lexists(path):
            move(archive, path)


def snapshot(old, new, edits):
    STORE.mkdir(exist_ok=True)
    check(folder(STORE), "Unexpected backup location.")
    batch = uuid.uuid4().hex
    root = STORE / batch
    root.mkdir()
    records = []
    for i, (name, data) in enumerate(edits.items()):
        slot = root / str(i)
        slot.mkdir()
        hashes = {}
        for field, content in zip(
            ("local", "base", "incoming", "merged"), data, strict=True
        ):
            new_file(slot / field, content)
            hashes[field] = hashlib.sha256(content).hexdigest()
        records.append({"path": name, "hashes": hashes})
    manifest = {"batch": batch, "old": old, "new": new, "files": records}
    raw = json.dumps(manifest, indent=2).encode()
    new_file(root / "index.json", raw)
    check(not os.path.lexists(JOURNAL), "Pending sync already exists.")
    publish(JOURNAL, raw)
    return root


def verify_backup(slot, hashes, key):
    path = slot / key
    check(ordinary(path), "Missing backup file.")
    data = path.read_bytes()
    check(hashlib.sha256(data).hexdigest() == hashes[key], "Backup changed.")
    return data


def restore_file(slot, record, arrived, head):
    path = safe_path(record["path"])
    check(folder(slot), "Missing backup folder.")
    hashes = record["hashes"]
    expected = verify_backup(slot, hashes, "incoming" if arrived else "base")
    desired = verify_backup(slot, hashes, "merged" if arrived else "local")
    saved = slot / "original"
    if os.path.lexists(saved):
        check(
            ordinary(saved)
            and saved.read_bytes() == verify_backup(slot, hashes, "local"),
            "Original changed.",
        )
    # A missing file could be a deliberate deletion while the worker was stopped.
    check(ordinary(path), "Missing or linked file. Review backup.")
    current = path.read_bytes()
    if current == desired:
        return
    check(current == expected and saved.exists(), "New edit during sync.")
    temp = slot / uuid.uuid4().hex
    new_file(temp, desired)
    ready()
    check(rev("HEAD") == head, "Checkout changed during recovery.")
    swap(path, expected, temp, slot / ("checkout-" + uuid.uuid4().hex))
    check(path.read_bytes() == desired, "Check the saved original.")


def recover():
    """Replay only a verified plan on its original or fast-forwarded revision."""
    ready()
    check(ordinary(JOURNAL), "Check the pending sync file.")
    raw = JOURNAL.read_bytes()
    manifest = json.loads(raw)
    batch = manifest["batch"]
    check(re.fullmatch("[0-9a-f]{32}", batch), "Unexpected backup ID.")
    root = STORE / batch
    index = root / "index.json"
    check(
        folder(STORE)
        and folder(root)
        and ordinary(index)
        and index.read_bytes() == raw,
        "Check the backup index.",
    )
    head = rev("HEAD")
    check(head in (manifest["old"], manifest["new"]), "Checkout changed.")
    arrived = head == manifest["new"]
    pending = []
    for i, record in enumerate(manifest["files"]):
        try:
            restore_file(root / str(i), record, arrived, head)
        except (
            PauseError,
            OSError,
            subprocess.SubprocessError,
            KeyError,
            ValueError,
            TypeError,
        ):
            # One late save must not block restoration of unrelated edits.
            pending.append(str(i))
    check(not pending, f"Check backup {batch}, slots {', '.join(pending)}.")
    check(rev("HEAD") == head and JOURNAL.read_bytes() == raw, "Checkout changed.")
    move(JOURNAL, root / ("applied.json" if arrived else "restored.json"))
    return batch


def advance(old, new, overlap, scheduled):
    edits = prepare(old, new, overlap)
    ready()
    check(
        rev("HEAD") == old and rev(REMOTE) == new and paths(old, new) == overlap,
        "Checkout changed during preparation.",
    )
    root = None
    if edits:
        root = snapshot(old, new, edits)
    try:
        # Return only the verified overlapping files to the exact clean base.
        # Keep the original files and independent backup copies outside the worktree.
        for i, (name, (local, base, _, _)) in enumerate(edits.items()):
            path = safe_path(name)
            slot = root / str(i)
            new_file(slot / "clean", base)
            swap(path, local, slot / "clean", slot / "original")
        ready()
        check(
            rev("HEAD") == old and rev(REMOTE) == new and not paths(old, new),
            "Edit or checkout change before fast-forward.",
        )
        if not scheduled:
            check(not tracked_changes(), "Tracked changes found during fetch.")
        git(
            "merge",
            "--ff-only",
            "--no-autostash",
            "--no-overwrite-ignore",
            "--no-edit",
            "--no-stat",
            new,
            timeout=120,
        )
    finally:
        if root is not None:
            recover()
    check(rev("HEAD") == new and rev(REMOTE) == new, "Check fast-forward result.")
    ready()
    message = "Fast-forwarded to " + new[:12] + "."
    if root:
        message += (
            " Preserved " + str(len(edits)) + " overlapping edits. Backup " + root.name
        )
    return message


def install_hook():
    git("diff", "--quiet")
    git("merge-base", "--is-ancestor", "HEAD", REMOTE)
    source = reviewed_source()
    if os.path.lexists(INSTALLED):
        check(
            ordinary(INSTALLED) and INSTALLED.read_bytes() == source,
            "Review the previous installation before replacing it.",
        )
    normalize()
    check(not tracked_changes(), "Check the converted files.")
    if not INSTALLED.exists():
        new_file(INSTALLED, source)
    print("Local helper installed. Check /hooks in Codex CLI.")


def reviewed_source():
    source = Path(__file__).read_bytes()
    check(
        source == git("show", "HEAD:scripts/sync_main.py"),
        "Review local changes to the installer first.",
    )
    return source


def sync(install, scheduled):
    ready()
    if os.path.lexists(JOURNAL):
        check(scheduled, "Scheduled recovery pending.")
        batch = recover()
        raise PauseError(f"Recovered local edits. Backup {batch}. Retry next cycle.")
    if install:
        install_hook()
    if not scheduled:
        check(not tracked_changes(), "Tracked changes found.")
    old = rev("HEAD")
    git(
        "fetch",
        "--no-tags",
        "--no-write-fetch-head",
        "--no-prune",
        "--no-recurse-submodules",
        "--refmap=",
        "origin",
        "refs/heads/main:" + REMOTE,
        timeout=60 if scheduled else 20,
    )
    new = rev(REMOTE)
    ready()
    check(rev("HEAD") == old, "Checkout changed during fetch.")
    if old == new:
        return "main = origin/main " + old[:12] + ". Local edits kept."
    try:
        git("merge-base", "--is-ancestor", old, new)
    except subprocess.CalledProcessError:
        raise PauseError("Local commits or divergent history.") from None
    if not scheduled:
        check(not tracked_changes(), "Tracked changes found during fetch.")
    overlap = paths(old, new)
    check(scheduled or not overlap, "Tracked changes found.")
    return advance(old, new, overlap, scheduled)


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


def task_owner(system):
    identity = subprocess.check_output(
        [system / "whoami.exe", "/user", "/fo", "csv", "/nh"], timeout=20
    )
    return next(csv.reader([identity.decode("oem")]))


def register_task(system, sid):
    # uv run --isolated uses a temporary environment. Pin its base interpreter.
    pythonw = Path(sys.base_prefix) / "pythonw.exe"
    if not pythonw.is_file():
        sys.exit("The Python installation must include pythonw.exe.")
    source = reviewed_source()
    if os.path.lexists(WORKER):
        check(
            ordinary(WORKER) and WORKER.read_bytes() == source,
            "Review the existing scheduled helper before replacing it.",
        )
    with tempfile.TemporaryDirectory() as temp:
        xml = Path(temp) / "task.xml"
        xml.write_text(task_xml(Path.cwd(), pythonw, GIT, sid), encoding="utf-16")
        # No /F: do not replace an existing task, even for another clone.
        subprocess.run(
            [system / "schtasks.exe", "/Create", "/TN", TASK, "/XML", xml],
            stdin=subprocess.DEVNULL,
            check=True,
        )
    # A failed registration must not reactivate a task whose worker was missing.
    if not os.path.lexists(WORKER):
        new_file(WORKER, source)
    check(ordinary(WORKER) and WORKER.read_bytes() == source, "Worker changed.")
    print(f"Registered {TASK} for {Path.cwd()}.")


def verify_task(data, owner):
    try:
        task = ElementTree.fromstring(data if b"\0" in data else data.decode("oem"))
    except ElementTree.ParseError:
        raise PauseError("Cannot verify the task XML.") from None
    actions = task.find("{*}Actions")
    check(actions is not None and len(actions) == 1, "Unexpected task actions.")
    folder_name = actions.findtext("{*}Exec/{*}WorkingDirectory")
    pythonw = Path(actions.findtext("{*}Exec/{*}Command", ""))
    args = subprocess.list2cmdline(
        ["-I", "-S", str(Path.cwd() / WORKER), "--scheduled", GIT]
    )
    check(
        folder_name
        and Path(folder_name) == Path.cwd()
        and pythonw.is_absolute()
        and pythonw.name.lower() == "pythonw.exe"
        and pythonw.is_file()
        and pythonw.with_name("python315.dll").is_file()
        and actions.findtext("{*}Exec/{*}Arguments") == args
        and task.findtext(".//{*}UserId", "").casefold()
        in {v.casefold() for v in owner}
        and task.findtext(".//{*}LogonType") == "InteractiveToken"
        and task.findtext(".//{*}RunLevel", "LeastPrivilege") == "LeastPrivilege",
        "Check the existing task owner, folder, Python 3.15 and command.",
    )
    triggers = task.find("{*}Triggers")
    trigger = task.find("{*}Triggers/{*}TimeTrigger")
    check(
        triggers is not None
        and len(triggers) == 1
        and trigger is not None
        and trigger.findtext("{*}Repetition/{*}Interval") == "PT5M"
        and trigger.find("{*}Repetition/{*}Duration") is None
        and trigger.find("{*}EndBoundary") is None
        and trigger.findtext("{*}Enabled", "true") == "true"
        and task.findtext("{*}Settings/{*}Enabled", "true") == "true"
        and task.findtext("{*}Settings/{*}MultipleInstancesPolicy", "IgnoreNew")
        == "IgnoreNew",
        "Check the enabled, repeating five-minute task and overlapping run policy.",
    )


def replace_worker(restore):
    """Keep one exact rollback copy without touching earlier version backups."""
    source = reviewed_source()
    check(ordinary(WORKER), "Missing or unsafe scheduled worker.")
    current = WORKER.read_bytes()
    old = hashlib.sha256(current).hexdigest() in {V1, *V2, *V21}
    check(old or current == source, "Different worker. Keep the existing copy.")
    if not restore and current == source:
        return
    if not restore and old and not os.path.lexists(BACKUP):
        new_file(BACKUP, current)
    check(ordinary(BACKUP), "Missing or unsafe pre-upgrade backup.")
    saved = BACKUP.read_bytes()
    check(
        hashlib.sha256(saved).hexdigest() in {V1, *V2, *V21}
        and (not old or current == saved),
        "Unexpected pre-upgrade backup.",
    )
    wanted = saved if restore else source
    if current != wanted:
        check(ordinary(WORKER) and WORKER.read_bytes() == current, "Worker changed.")
        publish(WORKER, wanted)
    check(WORKER.read_bytes() == wanted, "Worker verification failed.")


def configure_task(options):
    check(sys.platform == "win32", "Run on the Windows computer holding the clone.")
    with exclusive():
        ready()
        check(not os.path.lexists(JOURNAL), "Scheduled recovery pending.")
        system = Path(os.environ["SYSTEMROOT"]) / "System32"
        owner = task_owner(system)
        if options.install_task:
            register_task(system, owner[-1])
        else:
            data = subprocess.check_output(
                [system / "schtasks.exe", "/Query", "/TN", TASK, "/XML"], timeout=20
            )
            verify_task(data, owner)
            replace_worker(options.restore_task)
            if options.restore_task:
                print("Restored the previous scheduled worker.")
                return
            print(f"Verified scheduled worker {VERSION}.")
        # Run the verified code under the same lock. A competing task must not
        # leave us displaying an earlier run's success after installation.
        run(argparse.Namespace(install=False, scheduled=True))
        print(LOG.read_text(encoding="utf-8").strip())


def run(options):
    scheduled = bool(options.scheduled)
    try:
        message = sync(options.install, scheduled)
        status = "OK"
    except PauseError as exc:
        message, status = str(exc), "PAUSED"
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
    ):
        message, status = "Check Git status, connectivity and backup.", "PAUSED"
    if status == "PAUSED":
        message = "Local sync skipped. " + message
        if os.path.lexists(JOURNAL):
            message += " Keep .git/robo-cleaner-pending.json and backups."
    if scheduled:
        stamp = datetime.now().isoformat(timespec="seconds")
        message = " ".join(message.splitlines())
        publish(LOG, f"{stamp} {VERSION} {status} {message}\n".encode())
    else:
        print(message)
    return int(options.install and status == "PAUSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true", help="Migrate LF and opt in.")
    mode.add_argument(
        "--install-task", action="store_true", help="Schedule on Windows."
    )
    mode.add_argument(
        "--upgrade-task",
        action="store_true",
        help="Upgrade the stock v1, v2 or v2.1 worker.",
    )
    mode.add_argument(
        "--restore-task", action="store_true", help="Restore the pre-upgrade worker."
    )
    mode.add_argument("--scheduled", nargs="?", const="git", metavar="GIT")
    options = parser.parse_args()
    os.environ["NODEFAULTCURRENTDIRECTORYINEXEPATH"] = "1"
    GIT = shutil.which(options.scheduled or "git") or sys.exit("Git is required.")
    if not folder(Path(".git")):
        sys.exit("Requires a normal clone.")
    configure = options.install_task or options.upgrade_task or options.restore_task
    try:
        if configure:
            configure_task(options)
        else:
            with exclusive():
                sys.exit(run(options))
    except (OSError, PauseError, subprocess.SubprocessError, UnicodeError) as exc:
        if options.install or configure:
            sys.exit(str(exc))
        if not options.scheduled:
            print("Local sync skipped. Busy or unavailable.")
