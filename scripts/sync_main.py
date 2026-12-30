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
import time
import uuid
from collections import Counter
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

INSTALLED = Path(".git/robo-cleaner-sync.py")
WORKER = Path(".git/robo-cleaner-scheduled.py")
LOG = Path(".git/robo-cleaner-sync.log")
TASK = "robo-cleaner-main-sync"
VERSION = "v3"
EARLIER = ("v2", "v1")  # the newest first
# Digests of the scheduled copies that this version may replace.
RELEASES = {
    "c5e5bffbccc4e0a49b006dea0abd7e9091b6fa746810f7037d88d57ebff5d06c": "v1",
    "af2ae772208cdf38863fb988a8bcf429fbdbe601987bb26dd0dedf71d205f128": "v2",
    # The first v2. One clone had it before it came into the repository.
    "0415590a8d1d0bae7477fe1b635d5bc41b5cb83c7c277739295a63cb33e951e5": "v2",
}
GIT = "git"
REMOTE = "refs/remotes/origin/main"
PROJECT = "https://github.com/kwangseok-won/robo-cleaner"
OPERATIONS = (
    "index.lock",
    "MERGE_HEAD",
    "REBASE_HEAD",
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
REPLACED = b""  # a line of the base that is gone, with new lines in its place
SETTINGS = ".vscode/settings.json"
IGNORED = ".gitignore"
BOM = b"\xef\xbb\xbf"  # in front of a text in UTF-8, on Windows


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
                f"Incoming path overlaps a local file or directory: {name}.",
            )
        else:
            check(
                ordinary(p),
                f"Incoming update to a missing, linked or special file: {name}.",
            )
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
        gone = ", ".join(sorted(both - modified))
        check(not gone, f"Edited files are renamed or deleted: {gone}.")
        check(len(both) <= 32, "Too many overlapping paths.")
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

    try:
        value = json.loads(source, object_pairs_hook=unique)
    except json.JSONDecodeError:
        value = None
    check(isinstance(value, dict), "Unexpected VS Code settings format.")
    return written(value)


def written(value):
    """Every value as JSON writes it. For Python, false would be the same as 0."""
    if isinstance(value, dict):
        return {key: written(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json.dumps(item, sort_keys=True) for item in value]
    return json.dumps(value)


def within(part, whole):
    """Whether all of a part is in the whole, in the same order."""
    rest = iter(whole)
    return all(item in rest for item in part)


def agrees(old, mine, other, merged):
    """Whether a merged value has what each side changed, and nothing else."""
    if old == mine:
        return merged == other
    if old == other or mine == other:
        return merged == mine
    values = (old, mine, other, merged)
    if all(isinstance(value, dict) for value in values):
        missing = object()
        return all(
            agrees(*(value.get(key, missing) for value in values))
            for key in set().union(*values)
        )
    if all(isinstance(value, list) for value in values):
        # Both sides may only add to a list, such as the file associations. Its order
        # can have a meaning, so all of both must be there in order, and nothing twice.
        return all(
            within(old, side) and within(side, merged) for side in (mine, other)
        ) and Counter(merged) == Counter(mine) | Counter(other)
    return False


def kind(name):
    """What a file is, because an update goes on with everything but code."""
    leaf = name.rpartition("/")[2]
    if leaf == IGNORED:
        return "rules"
    if leaf.endswith(".md"):
        return "document"
    return "settings" if name == SETTINGS else "code"


def fixed(rule):
    """Whether the place of an ignore rule matters, as for exceptions and escapes."""
    return rule.startswith(b"!") or (b"\\" in rule and not rule.startswith(b"#"))


def plain(rule):
    return bool(rule.strip()) and not rule.startswith(b"#") and not fixed(rule)


def same_places(old, new):
    """Whether every fixed rule still has the same rules in front of it and behind."""
    (fixes, parts), (others, places) = map(split_rules, (old, new))
    both = set().union(*parts) & set().union(*places)
    return fixes == others and all(
        part & both == place & both for part, place in zip(parts, places, strict=True)
    )


def behind(rule, text):
    """The fixed rules behind the last place of a plain one. They can overrule it."""
    lines = text.splitlines()
    last = len(lines) - lines[::-1].index(rule)
    return [line for line in lines[last:] if fixed(line)]


def rules_hold(old, mine, other, merged):
    """Whether no file comes to light that both sides ignore, as far as rules tell."""
    sides = (mine, other)
    had, *have = (Counter(filter(plain, x.splitlines())) for x in (old, *sides))
    gone = [had - rules for rules in have]
    if gone[0] - gone[1] and gone[1] - gone[0]:
        return False  # each side may rely on the rule that the other one took away
    calm = [same_places(old, side) for side in sides]
    if all(calm):
        return True
    if not any(calm):
        return False
    # The other side has changed an exception. So this one may only have added rules,
    # and the exception may not come behind them. A rule that is not there is told.
    k = calm.index(True)
    new = set(have[k] - had).intersection(merged.splitlines())
    return not gone[k] and all(behind(r, sides[k]) == behind(r, merged) for r in new)


def split_rules(text):
    """The fixed rules, and the plain ones in front of, between and behind them."""
    fixes, parts = [], [set()]
    for rule in text.splitlines():
        if fixed(rule):
            fixes.append(rule)
            parts.append(set())
        elif plain(rule):
            parts[-1].add(rule)
    return fixes, parts


def alike(old, new):
    """Pairs of places where a line is the same one before and after an edit."""
    near, pairs = [], []
    if not old or not new:
        return pairs
    # Words, because comparing the signs of a long line would take minutes.
    old, new = (
        [Counter(re.findall(r"\w+", line.decode())) for line in lines]
        for lines in (old, new)
    )
    work = min(len(a) * sum(map(len, b)) for a, b in ((old, new), (new, old)))
    check(work <= 20_000_000, "Large conflict.")
    lengths = [after.total() for after in new]
    for k, before in enumerate(old):
        length = before.total()
        for m, after in enumerate(new):
            few, many = sorted((before, after), key=len)
            same = 2 * sum(min(count, many.get(word, 0)) for word, count in few.items())
            # The same line still has most of its words.
            words = length + lengths[m]
            if same > 0.6 * words:
                near.append((-same / words, k, m))
    for _, k, m in sorted(near):  # the most alike first, and no pair may cross another
        if all((k - i) * (m - j) > 0 for i, j in pairs):
            pairs.append((k, m))
    return sorted(pairs)


def differences(base, lines, skip=lambda line: not line.strip()):
    """The parts that differ. Empty lines do not tell which parts are the same."""
    match = SequenceMatcher(skip, base, lines, autojunk=False)
    for tag, i, k, j, m in match.get_opcodes():
        if tag == "equal":
            continue
        if not skip:
            yield i, k, j, m
            continue
        for first, last, start, end in differences(base[i:k], lines[j:m], None):
            yield i + first, i + last, j + start, j + end


def changes(base, lines):
    """What became of every line of the base, and what was put in front of each."""
    fate, added = list(base), [[] for _ in range(len(base) + 1)]
    for i, k, j, m in differences(base, lines):
        pairs = [(i + old, j + now) for old, now in alike(base[i:k], lines[j:m])]
        if k - i == m - j == 1:  # one line for another is the same line in any case
            pairs = [(i, j)]
        for old, now in [*pairs, (k, m)]:
            fate[i:old] = [REPLACED if now > j else None] * (old - i)
            added[old] = lines[j:now]
            if old < k:
                fate[old] = lines[now]
            i, j = old + 1, now + 1
    return fate, added


def both_added(other, mine):
    """What both sides put in the same place, unless one of them has it all."""
    for part, whole in ((other, mine), (mine, other)):
        if within(part, whole):
            return whole
    return other + mine


def settle(mine, base, other):
    """Resolve one conflict of Git. Return its lines, and if both changed one line.

    Then mine stays. New lines and edits that only touch are all there."""
    (own, my_lines), (others, their_lines) = (changes(base, x) for x in (mine, other))
    result, competes = [], False
    for old, ours, theirs, lines, more in zip(
        [*base, None], [*own, None], [*others, None], my_lines, their_lines, strict=True
    ):
        result += both_added(more, lines)
        now = theirs if ours == old else ours
        result += [now] if now else []
        competes |= old not in (ours, theirs) and (ours != theirs or ours == REPLACED)
    return result, competes


def merge_file(files, *options):
    """Let Git merge. Return the text, and the number of conflicts marked in it."""
    try:
        return git("merge-file", "-p", *options, *map(str, files)), 0
    except subprocess.CalledProcessError as exc:
        # Everything else is an error or a signal, and the text may not be whole.
        check(0 < exc.returncode < 128, "Overlapping edits.")
        return exc.output, exc.returncode


def merge_text(name, old, local, remote, scratch):
    """Merge like Git, but in a document go on where Git would stop."""
    texts = (local, old, remote)
    files = [scratch / side for side in ("local", "base", "remote")]
    for path, text in zip(files, texts, strict=True):
        new_file(path, text)
    what = kind(name)
    rules = what == "rules"
    result, conflicts = merge_file(files)
    if not conflicts:
        if what in ("rules", "document"):
            fine = both_have(*count_lines(*texts, result))
            check(fine, "Overlapping edits.")
        fine = not rules or rules_hold(old, local, remote, result)
        check(fine, "Competing ignore rules.")
        return result, False
    check(what != "code", "Overlapping edits.")
    # Longer than all signs of that kind in the texts, so no line looks like a mark.
    size = 1 + max(map(len, re.findall(rb"[<|=>]+", b"\n".join(texts))), default=6)
    # Git writes four of them for a conflict, and there may be one for every line.
    lines = min(text.count(b"\n") for text in (local, remote))
    check(size <= 1000 and size * lines <= 5_000_000, "Overlapping edits.")
    marked, conflicts = merge_file(files, "--diff3", f"--marker-size={size}")
    result, competes = resolve(marked, conflicts, size, rules)
    counts = count_lines(*texts, result)
    check(nothing_lost(*counts, competes), "Overlapping edits.")
    fine = not rules or rules_hold(old, local, remote, result)
    check(fine, "Competing ignore rules.")
    competes |= still_there(*counts)
    # The end of the last line is the only one that may be missing. Mine stays.
    return result if local.endswith(b"\n") else result.removesuffix(b"\n"), competes


def count_lines(*texts):
    return [Counter(re.findall(rb"[^\n]+", text)) for text in texts]


def both_have(mine, base, other, merged):
    """Whether every old line of both sides is there, and as often if nobody cared.

    When each side has taken away another copy of it, Git leaves none."""
    return all(
        merged[line] >= (base[line] if mine[line] == base[line] == other[line] else 1)
        for line in mine & base & other
    )


def nothing_lost(mine, base, other, merged, competes):
    """Whether no edit is missing, however the text has been merged."""
    return (
        both_have(mine, base, other, merged)
        and mine - base <= merged
        and (competes or other - base <= merged)
        # A line that I took away does not come back, unless the other side adds it.
        and not any(
            other[line] <= base[line] > mine[line] and merged[line] > mine[line]
            for line in base
        )
    )


def still_there(mine, base, other, merged):
    """Whether an old line stayed beside a new one, or is there once more."""
    return any(mine[x] == base[x] and other[x] < merged[x] for x in merged)


def resolve(marked, conflicts, size, rules):
    """Settle every conflict in a text that Git has marked."""
    marks = [sign * size for sign in (b"<", b"|", b"=", b">")]
    result, sides, competes, found, work = [], [], False, 0, 0
    lines = marked.splitlines(keepends=True)
    check(len(lines) <= 500_000, "Large conflict.")
    for line in lines:
        mark = next((mark for mark in marks if line.startswith(mark)), None)
        if mark is None:
            (sides[-1] if sides else result).append(line)
        elif mark is not marks[-1]:
            sides.append([])  # my lines, those of the base, or those of the other side
        else:
            mine, base, other = sides
            work += len(base) * max(len(mine), len(other))
            check(work <= 250_000, "Large conflict.")
            if rules:
                place = any(map(fixed, mine + base + other))
                check(not place, "Competing ignore rules.")
            settled, competing = settle(mine, base, other)
            result += settled
            competes |= competing
            sides, found = [], found + 1
    # Git counts up to 127.
    check(not sides and min(found, 127) == conflicts, "Overlapping edits.")
    return b"".join(result), competes


def is_text(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in data and b"\r" not in data.replace(b"\r\n", b"")


def combine(name, base, mine, other, scratch):
    texts = (base, mine, other)
    check(all(map(is_text, texts)), "Binary or unsupported text.")
    check(
        not (b"\r\n" in mine and b"\n" in mine.replace(b"\r\n", b"")),
        "Mixed local line endings.",
    )
    crlf, mark = b"\r\n" in mine, b""
    if kind(name) != "code":
        # Only the start of a file may have the mark, so it takes no part in the merge.
        # In code it belongs to the first line, which may tell the encoding.
        was, own, their = (text.startswith(BOM) for text in texts)
        mark = BOM if (their if own == was else own) else b""
        texts = [text.removeprefix(BOM) for text in texts]
    old, local, remote = (text.replace(b"\r\n", b"\n") for text in texts)
    result, competes = local, False
    if local != remote != old:
        if local == old:
            result = remote
        else:
            result, competes = merge_text(name, old, local, remote, scratch)
        if name == SETTINGS:
            # Even a clean text merge can introduce a duplicate key or lose a value.
            check(
                agrees(*map(json_settings, (old, local, remote, result))),
                "Competing VS Code setting values.",
            )
    if crlf:
        result = result.replace(b"\n", b"\r\n")
    return mark + result, competes


def merge_edit(old, new, name):
    """Return the local, old, incoming and merged content, and if edits compete."""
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
        merged, competes = combine(name, base, local, other, Path(tmp))
    return (local, base, other, merged), competes


def prepare(old, new, overlap):
    edits, kept = {}, []
    for name in overlap:
        try:
            edits[name], competes = merge_edit(old, new, name)
        except PauseError as exc:
            raise PauseError(f"{name}: {exc}") from None
        if competes:
            kept.append(name)
    return edits, kept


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


def snapshot(old, new, edits, kept):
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
    manifest = {"batch": batch, "old": old, "new": new, "files": records, "kept": kept}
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
    # Nothing has been merged yet when the checkout is still the old one.
    return f"Backup {batch}." + (told(manifest.get("kept")) if arrived else "")


def told(kept):
    """Tell in which files a line of the other side is not there."""
    return " Kept your lines in " + ", ".join(kept) + "." if kept else ""


def advance(old, new, overlap, scheduled):
    edits, kept = prepare(old, new, overlap)
    ready()
    check(
        rev("HEAD") == old and rev(REMOTE) == new and paths(old, new) == overlap,
        "Checkout changed during preparation.",
    )
    root = None
    if edits:
        root = snapshot(old, new, edits, kept)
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
        message += f" Preserved {len(edits)} overlapping edits. Backup {root.name}."
    return message + told(kept)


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
    # A clone that an older copy could not update may use the version of the remote.
    check(
        any(
            source == git("show", f"{at}:scripts/sync_main.py")
            for at in ("HEAD", REMOTE)
        ),
        "Review local changes to the installer first.",
    )
    return source


def sync(install, scheduled):
    ready()
    if os.path.lexists(JOURNAL):
        check(scheduled, "Scheduled recovery pending.")
        raise PauseError(f"Recovered local edits. {recover()} Retry next cycle.")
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
    command = actions.findtext("{*}Exec/{*}Command", "")
    args = subprocess.list2cmdline(
        ["-I", "-S", str(Path.cwd() / WORKER), "--scheduled", GIT]
    )
    check(
        folder_name
        and Path(folder_name) == Path.cwd()
        and Path(command).name.lower() == "pythonw.exe"
        and actions.findtext("{*}Exec/{*}Arguments") == args
        and task.findtext(".//{*}UserId", "").casefold()
        in {v.casefold() for v in owner}
        and task.findtext(".//{*}LogonType") == "InteractiveToken"
        and task.findtext(".//{*}RunLevel", "LeastPrivilege") == "LeastPrivilege"
        and task.findtext(".//{*}Repetition/{*}Interval") == "PT5M",
        "Check the existing five-minute task, folder and command.",
    )


def backup_of(release):
    return WORKER.with_suffix(f".{release}.bak")


def replace_worker(restore):
    """Only replace a released worker or this reviewed version."""
    source = reviewed_source()
    check(ordinary(WORKER), "Missing or unsafe scheduled worker.")
    current = WORKER.read_bytes()
    release = RELEASES.get(hashlib.sha256(current).hexdigest())
    check(release or current == source, "Different worker. Keep the existing copy.")
    if release:
        backup = backup_of(release)
        if not os.path.lexists(backup):
            new_file(backup, current)
        check(
            ordinary(backup) and backup.read_bytes() == current,
            f"Another backup of the worker is at {backup}. Move it away first.",
        )
    wanted, version = source, VERSION
    if restore:
        older = EARLIER[EARLIER.index(release) + 1 :] if release else EARLIER
        saved = [name for name in older if os.path.lexists(backup_of(name))]
        check(saved, "No earlier worker to restore.")
        version = saved[0]
        check(ordinary(backup_of(version)), "Unsafe backup of the worker.")
        wanted = backup_of(version).read_bytes()
        check(
            RELEASES.get(hashlib.sha256(wanted).hexdigest()) == version,
            "Unexpected backup of the worker.",
        )
    if current != wanted:
        check(ordinary(WORKER) and WORKER.read_bytes() == current, "Worker changed.")
        publish(WORKER, wanted)
    check(WORKER.read_bytes() == wanted, "Worker verification failed.")
    return version


def configure_task(options):
    check(sys.platform == "win32", "Run on the Windows computer holding the clone.")
    with exclusive():
        ready()
        check(not os.path.lexists(JOURNAL), "Scheduled recovery pending.")
        system = Path(os.environ["SYSTEMROOT"]) / "System32"
        owner = task_owner(system)
        version = VERSION
        if options.install_task:
            register_task(system, owner[-1])
        else:
            data = subprocess.check_output(
                [system / "schtasks.exe", "/Query", "/TN", TASK, "/XML"], timeout=20
            )
            verify_task(data, owner)
            version = replace_worker(options.restore_task)
            print(f"The task now runs {version}.")
    first_run(version)


def first_run(version):
    """Run the installed copy once and show its own result, not an older one."""
    for _ in range(10):
        before = last_result()
        command = [sys.executable, "-I", "-S", WORKER, "--scheduled", GIT]
        subprocess.run(command, check=True)
        after = last_result()
        writer = re.match(r"\S+ (v\d+) ", after)  # only v1 does not name itself
        if after != before and (writer[1] if writer else "v1") == version:
            print(after)
            return
        time.sleep(3)  # another run holds the lock
    raise PauseError(f"Installed, but another run is busy. Look at {LOG} later.")


def last_result():
    if not ordinary(LOG):
        return ""
    text = LOG.read_text(encoding="utf-8", errors="replace")
    return "".join(text.splitlines()[-1:])


def write_log(answer):
    """The newest line is the last. The same answer again only gets a new time."""
    # The name of a file may have signs that end a line, or that nobody could see.
    answer = "".join(c if c.isprintable() else ascii(c)[1:-1] for c in answer)
    lines = []
    if ordinary(LOG):
        lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    if lines and lines[-1].partition(" ")[2] == answer:
        lines.pop()
    stamp = datetime.now().isoformat(timespec="seconds")
    publish(LOG, "\n".join([*lines[-99:], f"{stamp} {answer}", ""]).encode())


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
        write_log(f"{VERSION} {status} {message}")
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
        "--upgrade-task", action="store_true", help="Upgrade an earlier worker."
    )
    mode.add_argument(
        "--restore-task", action="store_true", help="Restore the earlier worker."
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
