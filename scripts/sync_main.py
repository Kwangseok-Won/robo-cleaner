"""Opt-in local synchronization. Run from the root of a normal clone."""

import argparse
import contextlib
import csv
import errno
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import unicodedata
import uuid
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape

INSTALLED = Path(".git/robo-cleaner-sync.py")
WORKER = Path(".git/robo-cleaner-scheduled.py")
LOG = Path(".git/robo-cleaner-sync.log")
TASK = "robo-cleaner-main-sync"
VERSION = "v3.1"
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
V22 = {
    "16224e130d0b49ca4af8a50268b69368f078b39e1d61f46230bb22637df9ac62",
}
V3 = {
    "6695071c2e19694bd8749d753c87c44ce3e08de8886c9ce9dd1299ef14a3658c",
}
BOM = b"\xef\xbb\xbf"
CHANGED = ("diff", "--no-renames", "--name-only", "-z")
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


def new_file(path, data, *, mode=0o666):
    with open(path, "xb", opener=lambda p, flags: os.open(p, flags, mode)) as fp:
        fp.write(data)
        fp.flush()
        os.fsync(fp.fileno())
    check(path.read_bytes() == data, "File verification failed.")


def publish(path, data, *, mode=None):
    temp = path.with_name(path.name + "." + uuid.uuid4().hex)
    if mode is None:
        new_file(temp, data)
    else:
        new_file(temp, data, mode=mode)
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


def git(*args, timeout=30, stdout=subprocess.PIPE):
    return subprocess.run(
        [GIT, "--no-optional-locks", "--literal-pathspecs", *args],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdout=stdout,
        check=True,
        timeout=timeout,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    ).stdout


def rev(name):
    return git("rev-parse", "--verify", name).strip().decode("ascii")


def names(*args):
    return {n.decode("utf-8") for n in git(*args).split(b"\0") if n}


def ready(*, allow_staged=False):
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
    if not allow_staged:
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
        f"Linked or conflicting parent directory: {name}.",
    )
    return p


def guard_ignore(old, new, incoming, dirty):
    """Protect nested ignore rules before combining changes at different depths."""
    remote = {n for n in incoming if Path(n).name.casefold() == ".gitignore"}
    if not remote:
        return
    # Git also reads untracked .gitignore files which are themselves ignored.
    local = {n for n in dirty if Path(n).name.casefold() == ".gitignore"}
    local |= names(
        "--no-literal-pathspecs",
        "ls-files",
        "--others",
        "-z",
        "--",
        ":(glob,icase)**/.gitignore",
    )
    if not local:
        return
    # Only rules at different levels on the same path can interact here.
    # Same-file edits go through merge_ignore and the normal size limits.
    folders = {Path(n).parent for n in local}
    ancestors = {p for folder in folders for p in folder.parents}
    remote = {
        n
        for n in remote
        if Path(n).parent in ancestors or not folders.isdisjoint(Path(n).parent.parents)
    }
    check(len(remote) <= 32, "Too many related ignore files.")
    # A smudge driver can turn a blob comment into an active exclusion. Check
    # both sources of attributes and refuse concurrent changes to those rules.
    changed_attrs = {
        Path(n).parent for n in incoming if Path(n).name.casefold() == ".gitattributes"
    }
    for name in remote:
        reason = f"Check checkout attributes for {name}."
        check(changed_attrs.isdisjoint(Path(name).parents), reason)
        for source in ((), ("--cached",)):
            attrs = git(
                "check-attr",
                *source,
                "-z",
                "filter",
                "working-tree-encoding",
                "ident",
                "--",
                name,
            ).split(b"\0")[2::3]
            check(
                len(attrs) == 3
                and no_conversion(attrs[:2])
                and attrs[2] in (b"unset", b"unspecified"),
                reason,
            )
    remaining = 250_000

    def read(name, commit):
        nonlocal remaining
        if commit:
            entry = git("ls-tree", "-z", commit, "--", name)
            if not entry:
                return b""
            check(entry.startswith(b"100644 blob "), "Unusual ignore file.")
            data = blob(commit, name)
        else:
            path = safe_path(name)
            if not os.path.lexists(path):
                return b""
            check(
                ordinary(path) and path.stat().st_size <= LIMIT,
                "Oversized or unusual ignore file.",
            )
            with path.open("rb") as stream:
                data = stream.read(LIMIT + 1)
        remaining -= data.count(b"\n") + 1
        check(remaining >= 0 and len(data) <= LIMIT, "Too many ignore rules.")
        return data.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n")

    def patterns(data):
        # A comment must start at column zero. Preserve escapes, negations,
        # significant whitespace and rule order exactly as written.
        return [
            line
            for line in data.split(b"\n")
            if line.strip(b" ") and not line.startswith(b"#")
        ]

    def adds_only(name, commit):
        before, after = read(name, old), read(name, commit)
        if commit and patterns(before) == patterns(after):
            return True
        # Removing a parent exclusion can activate even a pre-existing exception
        # in the local child. Check all its rules, not just the appended lines.
        rules = after[len(before) :] if commit else after
        return (
            (not before or before.endswith(b"\n"))
            and after.startswith(before)
            and b"\n!" not in (b"\n" + rules)
        )

    # Appending plain rules cannot expose anything, even in ignored directories.
    changed = [name for name in remote if not adds_only(name, new)]
    if not changed:
        return
    examined = set()
    for other in changed:
        for name in local - {other}:
            parent, child = Path(name).parent, Path(other).parent
            if parent not in child.parents and child not in parent.parents:
                continue
            reason = f"{name}, {other}: Competing ignore rules."
            # A deeper exception could override a new local exclusion.
            check(child in parent.parents, reason)
            if name not in examined:
                check(len(examined) < 32, "Too many related ignore files.")
                check(adds_only(name, None), reason)
                examined.add(name)


def access_error(name, exc):
    if getattr(exc, "winerror", None) == 32:
        return f"Another program has {name} open."
    if isinstance(exc, PermissionError) or getattr(exc, "winerror", None) == 5:
        return f"No permission to replace {name}."
    return f"Check interrupted checkout of {name}."


def check_replaceable(path, name):
    """Git would stop half-way, and every later run would stop at its traces."""
    try:
        path.rename(path)  # nothing happens, but Windows asks for the same right
    except OSError as exc:
        raise PauseError(access_error(name, exc)) from exc


def paths(old, new):
    incoming = names(*CHANGED, old, new, "--")
    added = names(*CHANGED, "--diff-filter=A", old, new, "--")
    dirty = names(*CHANGED, "--")
    folded = Counter(name.casefold() for name in incoming | dirty)
    twins = sorted(n for n in incoming | dirty if folded[n.casefold()] > 1)
    check(not twins, f"Names that Windows cannot tell apart: {', '.join(twins)}.")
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
            check_replaceable(p, name)
    both = dirty & incoming
    if both:
        modified = names(*CHANGED, "--diff-filter=M", old, new, "--")
        gone = ", ".join(sorted(both - modified))
        check(not gone, f"Edited files are renamed or deleted: {gone}.")
        check(len(both) <= 32, "Too many overlapping paths.")
        check(
            not any(
                Path(n).name.casefold() == ".gitattributes" for n in incoming | dirty
            ),
            "Attribute change with overlapping edits.",
        )
    guard_ignore(old, new, incoming, dirty)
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


def insertions(base, side):
    """Find additions between the original items only when the anchors are unique."""

    def anchors(original, values):
        it = enumerate(values)
        for wanted in original:
            for i, value in it:
                if value == wanted:
                    yield i
                    break
            else:
                raise PauseError("Missing or reordered VS Code list item.")

    first = list(anchors(base, side))
    # Matching from both ends detects ambiguity without a quadratic diff.
    last = anchors(reversed(base), reversed(side))
    check(
        all(i == len(side) - 1 - j for i, j in zip(reversed(first), last, strict=True)),
        "Ambiguous VS Code list positions.",
    )
    start = 0
    for end in first:
        yield side[start:end]
        start = end + 1
    yield side[start:]


def validate_fields(base, mine, other, result, *, settings=False):
    """Check each setting in its original table without rewriting either format."""
    missing = object()

    def verify(old, local, remote, merged):
        items = (old, local, remote, merged)
        if all(isinstance(item, dict) for item in items):
            for key in old.keys() | local.keys() | remote.keys() | merged.keys():
                verify(*(table.get(key, missing) for table in items))
            return
        # JSON arrays may accept independent insertions if neither side lost
        # an item or changed its position. Keep TOML arrays atomic.
        if settings and all(isinstance(item, list) for item in items):
            a, b, c, actual = (
                [json.dumps(value, sort_keys=True) for value in side] for side in items
            )
            if a != b and a != c and b != c:
                # Count additions at each original position. An option such
                # as "-p" may be needed twice, with a different argument each time.
                reason = "Competing VS Code list changes."
                for left, right, combined in zip(
                    *(insertions(a, side) for side in (b, c, actual)), strict=True
                ):
                    check(not left or not right or left == right, reason)
                    check(combined == (left or right), reason)
                return
        # Keep missing, null, boolean and numeric values distinct.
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


def fence_after(fence, line):
    # Only top-level fences can be tracked without a block parser. An opener
    # after a list marker could turn its closer into a spurious new opener.
    if not fence:
        nested = re.match(
            rb"^[ \t]*(?:>[ \t]*|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)+(?:`{3}|~{3})",
            line,
        )
        indented = re.match(rb"^(?: {4}| {0,3}\t)[ \t]*(?:`{3}|~{3})", line)
        check(not (nested or indented), "Check nested Markdown fences.")
    # Four spaces or a tab are code content, not a closing fence.
    stripped = line.rstrip(b" \t\n").lstrip(b" ")
    if len(line) - len(line.lstrip(b" ")) > 3 or stripped.startswith(b"\t"):
        return fence
    if fence:
        if len(stripped) >= len(fence) and not stripped.strip(fence[:1]):
            return None
        return fence
    opening = re.match(rb"`{3,}|~{3,}", stripped)
    # A backtick fence cannot have backticks in its info string.
    if opening and stripped.startswith(b"`") and b"`" in stripped[opening.end() :]:
        return None
    return opening[0] if opening else None


def front_matter_end(lines):
    if lines and lines[0].rstrip() in (b"---", b"+++"):
        delim = lines[0].rstrip()
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() == delim or (delim == b"---" and line.rstrip() == b"..."):
                return i + 1
            # A leading horizontal rule can precede a real code fence whose
            # contents look like the end of a YAML or TOML header.
            check(fence_after(None, line) is None, "Ambiguous Markdown header.")
        return len(lines)
    return 0


MARKUP = re.compile(
    rb"\](?:\(|:)|<(?:[!?]|/?[a-zA-Z][a-zA-Z0-9-]*(?=[\s/>]|$)"
    rb"|[a-zA-Z][a-zA-Z0-9+.\-]*:|[^\s<>@]+@)"
)


def escaped(line, pos):
    """An odd run of immediately preceding backslashes escapes punctuation."""
    start = pos
    while start and line[start - 1] == ord("\\"):
        start -= 1
    return (pos - start) % 2 == 1


def inline_context(line, markup=False):
    """Mask complete single-line code spans before scanning for HTML openers."""
    width = start = cursor = 0
    closing = None
    visible = bytearray(line)
    for match in re.finditer(rb"`+", line):
        size = len(match[0])
        if width == size:
            # The first tick may be literal inside a link title or attribute.
            # Never hide an HTML opener on the strength of such a pair.
            if HTML_START.search(line, start, match.end()) and (
                markup or MARKUP.search(line, 0, start)
            ):
                raise PauseError("Ambiguous HTML inside a Markdown code span.")
            visible[start : match.end()] = b" " * (match.end() - start)
            width = 0
            cursor = match.end()
        elif not width:
            # A tick in a comment cannot pair with one after its terminator.
            closing = pending_literal(line[cursor : match.start()], closing, prose=True)
            cursor = match.end()
            if closing:
                continue
            width = size - escaped(line, match.start())
            start = match.end() - width
    return visible, width


HTML_END = {b"<!--": b"-->", b"<?": b"?>", b"<![CDATA[": b"]]>", b"<!": b">"}
HTML_START = re.compile(rb"<!--|<\?|<!\[CDATA\[|<!(?=[A-Z])")
# GFM HTML blocks (types 6 and 7) continue until a blank line. Only the
# block-level names can interrupt a paragraph or have text after the tag.
BLOCK_TAGS = frozenset(
    b"address article aside base basefont blockquote body caption center col colgroup "
    b"dd details dialog dir div dl dt fieldset figcaption figure footer form frame "
    b"frameset h1 h2 h3 h4 h5 h6 head header hr html iframe legend li link main menu "
    b"menuitem nav noframes ol optgroup option p param search section source summary "
    b"table tbody td tfoot th thead title tr track ul".split()
)
HTML_TAG = re.compile(rb" {0,3}<(/?)([a-zA-Z][a-zA-Z0-9-]*)(?=[\s>]|/>|$)")
TAG_END = re.compile(
    rb"(?:[ \t]+[a-zA-Z_:][a-zA-Z0-9:._-]*"
    rb"""(?:[ \t]*=[ \t]*(?:"[^"]*"|'[^']*'|[^\x00-\x20"'=<>`]+))?)*+"""
    rb"[ \t]*/?>[ \t]*\n?"
)
CLOSE_TAG_END = re.compile(rb"[ \t]*>[ \t]*\n?")
HTML_CODE = re.compile(
    rb"</?(?:pre|code|script|style|textarea|xmp|listing|plaintext|samp|kbd)"
    rb"(?=[\s/>]|$)",
    re.IGNORECASE,
)


def pending_literal(line, closing=None, *, prose=False, mask=None):
    """Consume HTML literals and optionally hide their contents from inline scans."""
    pos = start = 0
    while True:
        if closing:
            end = line.find(closing, pos)
            if mask is not None:
                stop = len(line) if end < 0 else end + len(closing)
                mask[start:stop] = b" " * (stop - start)
            if end < 0:
                return closing
            pos = end + len(closing)
        match = HTML_START.search(line, pos)
        if not match:
            return None
        start, pos = match.span()
        closing = None if prose and escaped(line, start) else HTML_END[match[0]]


# Track the source of a backtick separately from the conservative check for
# edits in ambiguous paragraphs. A title or tag can end before the next span.
INLINE_TOKEN = re.compile(MARKUP.pattern + rb"""|`+|[()'"<>]""")
NON_SPACE = re.compile(rb"\S")
AUTOLINK_END = re.compile(rb"[^\x00-\x20<>]*>")
HTML_TAG_CONTEXT = -1
REFERENCE_TITLE = -2
REFERENCE_DESTINATION = -3
LINK_DESTINATION = -4


def mask_inline_literals(line, state, math, definition):
    """Hide code and quoted text from reference checks once the literal closes."""
    start = 0
    width, depth, quote = state
    markup_start = None
    closed_previous = False
    destination = 0 if depth == REFERENCE_DESTINATION else None
    # Positive depth counts link parentheses. Tags and reference definitions
    # end at a different delimiter or on a new line without a title.
    if depth == LINK_DESTINATION:
        depth = 1
    elif depth == REFERENCE_DESTINATION:
        # A definition may put both destination and title on subsequent lines.
        depth = REFERENCE_TITLE
    elif (
        depth == REFERENCE_TITLE
        and not quote
        and not line.lstrip().startswith((b'"', b"'", b"("))
    ):
        depth = 0
    for match in INLINE_TOKEN.finditer(line):
        token = match[0]
        if width:
            if token.startswith(b"`") and len(token) == width:
                line[start : match.end()] = b" " * (match.end() - start)
                width = 0
                math = False
            continue
        if math and not depth:
            break
        # HTML attributes do not use Markdown escapes. In link titles and
        # destinations an escaped parenthesis cannot close the link early.
        literal = depth != HTML_TAG_CONTEXT and escaped(line, match.start())
        if quote:
            if not literal and token == quote:
                line[start : match.end()] = b" " * (match.end() - start)
                quote = None
                if depth == REFERENCE_TITLE:
                    closed_previous |= bool(state[2])
                    math = False
        elif depth:
            if literal:
                continue
            separated = (
                not match.start() or line[match.start() - 1 : match.start()].isspace()
            )
            if token in (b'"', b"'") and (depth == HTML_TAG_CONTEXT or separated):
                quote = token
                start = match.start()
            elif depth == HTML_TAG_CONTEXT:
                if token == b">":
                    depth = 0
                    math = False
            elif token.startswith(b"<"):
                quote = b">"
                start = match.start()
            elif separated and token == b"(":
                quote = b")"
                start = match.start()
            elif depth > 0:
                if token in (b"(", b"]("):
                    depth += 1
                elif token == b")":
                    depth -= 1
                    if not depth:
                        math = False
            if not depth:
                # Keep the closing bracket of the link label and the prose
                # following the destination or HTML tag visible.
                if markup_start is None:
                    closed_previous = True
                begin = markup_start or 0
                line[begin : match.end()] = b" " * (match.end() - begin)
                markup_start = None
        elif token.startswith(b"`"):
            width = len(token) - literal
            start = match.end() - width
        elif not literal:
            if token == b"](":
                markup_start = match.end()
                depth = 1 if NON_SPACE.search(line, match.end()) else LINK_DESTINATION
            elif token == b"]:" and match.start() == definition:
                destination = match.end()
                depth = (
                    REFERENCE_TITLE
                    if NON_SPACE.search(line, match.end())
                    else REFERENCE_DESTINATION
                )
            elif token.startswith(b"<") and len(token) > 1:
                # A URI or email autolink ends on this line. Apostrophes in
                # the address are data, not HTML attribute delimiters.
                if token.endswith((b":", b"@")):
                    end = AUTOLINK_END.match(line, match.end())
                    if end:
                        pos = match.start()
                        line[pos : end.end()] = b" " * (end.end() - pos)
                else:
                    markup_start = match.start()
                    depth = HTML_TAG_CONTEXT
    if destination is not None:
        # Bare destinations in reference definitions end at whitespace.
        address = NON_SPACE.search(line, destination)
        if address:
            end = address.start()
            while end < len(line) and line[end] > 32:
                end += 1
            line[address.start() : end] = b" " * (end - address.start())
    # A continued link or tag also covers any intermediate lines. A
    # reference title can start on a separate line from its destination.
    if markup_start is None:
        if depth == HTML_TAG_CONTEXT or depth > 0:
            markup_start = 0
        elif depth == REFERENCE_TITLE and quote:
            markup_start = start
    return (width, depth, quote), math, closed_previous, markup_start


def raw_html_after(line, active, paragraph_start):
    if active:
        return bool(line.strip())
    tag = HTML_TAG.match(line)
    if not tag:
        return False
    if tag[2].lower() in BLOCK_TAGS:
        return True
    ending = CLOSE_TAG_END if tag[1] else TAG_END
    return paragraph_start and bool(ending.fullmatch(line, tag.end()))


def has_html_code(data):
    """Exempt tags only if the conflict scanner proves their fences closed."""
    if not HTML_CODE.search(data):
        return False
    lines = data.splitlines()
    try:
        body = front_matter_end(lines)
        if any(HTML_CODE.search(line) for line in lines[:body]):
            return True
        content = lines[body:]
        tags = {i for i, line in enumerate(content) if HTML_CODE.search(line)}
        guard_code_spans(content, set(), html_tags=tags)
    except PauseError:
        return True
    return False


NUMBERED = re.compile(rb"^( {0,3})([0-9]{1,9})([.)])[ \t]+(?=\S)")
ATX_HEADING = re.compile(rb" {0,3}(#{1,6})(?:[ \t\n]|$)")
THEMATIC_BREAK = re.compile(rb" {0,3}([*_-])(?:[ \t]*\1){2,}[ \t]*\n?")
QUOTE_PREFIX = re.compile(rb"(?: {0,3}> ?)+")
QUOTED_ITEM = re.compile(rb" {0,3}(?:[-+*]|([0-9]{1,9})[.)])( +)(?=\S)")


def quoted_block(line, continuing, previous):
    """Return whether the block ended and the outer item's content column."""
    text = line.expandtabs(4)
    pos = QUOTE_PREFIX.match(text).end()
    level = text.count(b">", 0, pos)
    depth = previous[1] if previous and previous[0] == level else 0
    if not text[pos:].strip():
        return True, (level, depth)
    if depth and text.startswith(b" " * depth, pos):
        pos += depth
    elif depth:
        # An outdented marker starts a sibling, not text in the previous item.
        continuing = False
        depth = 0
    if text.startswith(b"    ", pos):
        # An empty quote line can separate two paragraphs of the same item.
        return not continuing and not previous, (level, depth)
    if THEMATIC_BREAK.fullmatch(text, pos):
        return True, (level, depth)
    while item := QUOTED_ITEM.match(text, pos):
        # A number other than 1 cannot interrupt an open paragraph.
        if continuing and item[1] and int(item[1]) != 1:
            return False, (level, depth)
        padding = len(item[2])
        if not depth:
            depth = item.start(2) - pos + (padding if padding <= 4 else 1)
        if padding > 4:
            return True, (level, depth)  # Indented code in the item.
        continuing = False
        pos = item.end()
        if nested := QUOTE_PREFIX.match(text, pos):
            pos = nested.end()
    body = text[pos:]
    ended = bool(
        not body.strip()
        or body.startswith(b"    ")
        or ATX_HEADING.match(body)
        or THEMATIC_BREAK.fullmatch(body)
        or (HTML_START.match(body.lstrip(b" ")) and not pending_literal(body))
    )
    return ended, (level, depth)


def list_depth(line, depth, after_blank, block, starts_item):
    """Track the outer item's content column across lazily continued paragraphs."""
    if not line.strip():
        return depth
    text = line.expandtabs(4)
    indent = len(text) - len(text.lstrip(b" "))
    if depth and indent >= depth:
        return depth
    if block:
        return None
    if not depth and not after_blank and not starts_item:
        return None
    start = re.match(rb" {0,3}(?:[-+*]|[0-9]{1,9}[.)])( +|$)", text)
    if start:
        # More than four spaces after the marker indent code in the item.
        padding = len(start[1])
        return start.start(1) + (padding if 1 <= padding <= 4 else 1)
    return None if after_blank else depth


def definition_marker(line, continuing, can_start):
    """Locate ]: only for a label at the beginning of a paragraph or definition."""
    pos = 0
    if not continuing:
        opening = can_start and re.match(rb" {0,3}\[", line)
        if not opening:
            return False, None
        pos = opening.end()
    for bracket in re.finditer(rb"[][]", line[pos:]):
        index = pos + bracket.start()
        if not escaped(line, index):
            return False, index if line.startswith(b"]:", index) else None
    return True, None


def reference_start(source, line, start, index, last_edit, definition):
    """Track possible reference labels, including shortcut links and definitions."""
    for bracket in re.finditer(rb"[][]", source):
        pos = bracket.start()
        # A definition can contain a literal HTML opener in the label and
        # its terminator in the title. Do not mask the intervening ]:.
        if source[pos] != line[pos] and pos != definition:
            continue
        if escaped(source, pos):
            continue
        if bracket[0] == b"[":
            start = index
        elif start is not None:
            check(
                start == index or last_edit < start,
                "Edit inside a multiline reference label.",
            )
            start = None
    return start


def guard_code_spans(lines, edited, *, html_tags=frozenset()):
    """Check edited paragraphs and return the enclosing section for list edits."""
    last = max(html_tags or edited, default=-1)
    fence = html_end = ordered = None
    section = []
    touched = ambiguous = markup = False
    depth = None
    quoted = False
    quote_context = None
    paragraph_start = True
    paragraph = 0
    tick_lines = 0
    label = None
    last_edit = -1
    defining = label_in_markup = False
    math = raw_html = inline_html = False
    span = (0, 0, None)
    for i, line in enumerate(lines):
        if html_tags and i > last and not fence:
            break
        if i in html_tags:
            check(fence, "HTML outside a code fence.")
        heading = ATX_HEADING.match(line)
        # A list can interrupt prose only with content, and an ordered
        # list can do so only at 1. Other numbers can belong to inline code.
        item = re.match(rb" {0,3}[-*+][ \t]+\S", line)
        marker = NUMBERED.match(line) if not fence and not html_end else None
        if marker and (int(marker[2]) == 1 or ordered == (marker[1], marker[3])):
            item = marker
            ordered = (marker[1], marker[3])
        else:
            ordered = None
        # A thematic break can interrupt lazy continuation text. A possible
        # Setext underline alone cannot end a containing quote or list item.
        rule = THEMATIC_BREAK.fullmatch(line)
        underline = not (depth or quoted) and re.fullmatch(
            rb" {0,3}(?:=+|-+)[ \t]*\n?", line
        )
        # Even '---' can turn the entire preceding paragraph into a heading.
        check(not (touched and underline), "Edit inside a Setext heading.")
        boundary = heading or rule or underline or item or not line.strip()
        if i > last and not html_tags and (boundary or not touched):
            break
        # A top-level HTML block interrupts prose even when it closes on
        # the same line. Its contents cannot open a Markdown code span.
        if html_end:
            if not line.strip():
                raw_html = False
            check(i not in edited, "Edit inside HTML.")
            check(
                b"~~~" not in line and b"```" not in line,
                "Ambiguous HTML or Markdown fence.",
            )
            if not inline_html or html_end not in line:
                html_end = pending_literal(line, html_end)
                continue
            # Keep a nonempty inline prefix so the tail cannot start a block.
            line = b"..." + line.partition(html_end)[2]
            html_end = None
        following = fence_after(fence, line)
        if not fence:
            # A raw block in a list cannot lazily continue outside its item.
            if (
                raw_html
                and depth
                and line.strip()
                and not line.expandtabs(4).startswith(b" " * depth)
            ):
                raw_html = False
                depth = None
                paragraph_start = True
            raw_html = raw_html_after(line, raw_html, paragraph_start)
            check(not (raw_html and following), "Ambiguous HTML or Markdown fence.")
        html_block = not line.startswith(b"    ") and HTML_START.match(
            line.lstrip(b" ")
        )
        # Preserve lazy continuation of quoted paragraphs and lists, but
        # keep a completed quoted block out of the document's heading stack.
        quote_end = False
        if not fence and re.match(rb" {0,3}>", line):
            quote_end, quote_context = quoted_block(line, quoted, quote_context)
            quoted = not quote_end
            boundary = True
        else:
            quote_context = None
            if boundary or following or fence or html_block:
                quoted = False
        block = heading or rule or underline or html_block or quote_end
        if not fence:
            depth = list_depth(
                line, depth, paragraph_start, block or following or raw_html, item
            )
            # An item's delimiter belongs to the list. Once a top-level
            # display starts, a minus sign in the formula is not a list.
            if (
                not raw_html
                and (math or not depth)
                and re.fullmatch(rb" {0,3}\$\$[ \t]*\n?", line)
            ):
                # A reference destination ends at the line break. An inline
                # destination still needs the closing parenthesis, optionally
                # after a title. Until it closes, protect a possible formula.
                width, context, quote = span
                if context == LINK_DESTINATION:
                    tail = lines[i + 1].lstrip() if i + 1 < len(lines) else b""
                    if not tail.startswith((b")", b"(", b'"', b"'")):
                        span = (0, 0, None)
                elif context != REFERENCE_DESTINATION and not (width or quote):
                    span = (0, 0, None)
                if context != REFERENCE_DESTINATION:
                    math = not math
                depth = None
            check(not math or i not in edited, "Edit inside a math block.")
        # Indented code cannot interrupt prose. At a block boundary it keeps
        # the next unindented line eligible to start a list at any number.
        if (
            paragraph_start
            and not (depth or fence)
            and re.match(rb"^(?: {4}| {0,3}\t)", line)
        ):
            check(i not in edited, "Edit inside a code block.")
            continue
        if paragraph_start or heading:
            paragraph = i
        if (
            i <= last
            and not (fence or depth)
            and (heading or (underline and not paragraph_start))
        ):
            # A repeated subheading alone cannot identify its parent section.
            # Include every line of a Setext title, not just its underline.
            level = len(heading[1]) if heading else (1 if b"=" in line else 2)
            while section and section[-1][0] >= level:
                section.pop()
            section.append((level, lines[paragraph : i + 1]))
        paragraph_start = bool(not line.strip() or block or fence)
        if boundary or fence or following or html_block or raw_html:
            label = None
            defining = label_in_markup = False
            span = (0, 0, None)
        if not fence and html_block:
            check(i not in edited, "Edit inside HTML.")
            touched = ambiguous = markup = False
            tick_lines = 0
            inline_html = False
            html_end = pending_literal(line)
            continue
        if not fence and not following and not quote_end:
            prior_markup = markup and not boundary
            visible, width = inline_context(line, prior_markup)
            unclosed = bool(width)
            inline_html = not raw_html
            text = bytearray(line)
            html_end = pending_literal(visible, prose=inline_html, mask=text)
            # A heading cannot start a span or a label in the next paragraph.
            if not (raw_html or heading):
                # Definitions may be adjacent, but cannot interrupt prose.
                can_start = i == paragraph or (
                    span[1] == REFERENCE_TITLE and not span[2]
                )
                defining, definition = definition_marker(line, defining, can_start)
                span, math, closed, opening = mask_inline_literals(
                    text, span, math, definition
                )
                # A bracket on an earlier line is ambiguous until the link
                # or tag actually closes. Never discard one from prior prose.
                if closed and label_in_markup:
                    label = None
                    label_in_markup = False
                # A tick in a closed title may leave an odd raw tick count.
                unclosed = unclosed and b"`" in text
                # A shortcut reference can be just [label]. Look beyond the
                # last edit until its closing bracket or the end of the paragraph.
                if i in edited:
                    last_edit = i
                label = reference_start(line, text, label, i, last_edit, definition)
                if label == i:
                    label_in_markup = opening is not None and b"[" in text[opening:]
            if html_end:
                check(i not in edited, "Edit inside HTML.")
                ambiguous |= unclosed
                continue
        previous, fence = fence, following
        if previous or fence:
            check(i not in edited, "Edit inside a code block.")
        if previous or fence or boundary:
            touched = ambiguous = markup = False
            tick_lines = 0
            if previous or fence or not item or rule:
                continue
        touched |= i in edited
        # A link title or HTML attribute may contain literal backticks.
        # Do not pair those across potential span boundaries.
        markup |= bool(MARKUP.search(line))
        tick_lines += b"`" in line
        ambiguous |= unclosed or (markup and tick_lines > 1)
        check(not (ambiguous and touched), "Ambiguous Markdown code span.")
        check(
            not ((depth or quoted) and i in edited and not item),
            "List continuation conflict.",
        )
    check(not (html_tags and fence), "HTML inside an unclosed fence.")
    return section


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
        body = front_matter_end(lines)
        check(position >= body, "List inside front matter.")
        return guard_code_spans(lines[body:], {position - body})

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
    section(mine, i)
    section(after, j)
    return b"\n".join(after)


def check_length(data):
    lines = data.count(b"\n") + int(bool(data) and not data.endswith(b"\n"))
    check(lines <= 50_000, "Too many Markdown lines.")


def plain_text(line):
    # Only plain prose can cross a conflict boundary. A fence, heading,
    # list marker or indentation can change the surrounding structure.
    return line.decode("utf-8")[:1].isalpha()


def numbered_edits(before, left, right, body, original):
    """Recognize separate edits to two consecutive items in an anchored list."""
    mine = [i for i, (a, b) in enumerate(zip(before, left, strict=True)) if a != b]
    theirs = [i for i, (a, c) in enumerate(zip(before, right, strict=True)) if a != c]
    if len(mine) != 1 or len(theirs) != 1 or abs(mine[0] - theirs[0]) != 1:
        return False
    end = max(mine[0], theirs[0])
    last = NUMBERED.match(before[end])
    if not last or last[1] or int(last[2]) < 3:
        return False
    # Require the original, unchanged first item, consecutive numbers and
    # identical markers. A stray "2." in a paragraph is not a new list.
    start = end + 1 - int(last[2])
    if start < body or original[before[start].removesuffix(b"\n")] != 1:
        return False

    def boundary(line):
        return not line.strip(b" \t\r\n") or re.match(rb"^#{1,6}(?:[ \t\n]|$)", line)

    # A second "1." can belong to the same list. Validate the entire run,
    # including any unchanged items after the two edits.
    if start > body and not boundary(before[start - 1]):
        return False
    for n, pos in enumerate(range(start, len(before)), 1):
        if pos > end and boundary(before[pos]):
            break
        row = NUMBERED.match(before[pos])
        if not row or row.groups() != (b"", str(n).encode(), last[3]):
            return False
        # Five padding spaces can introduce an indented code block.
        if b"\t" in row[0] or row[0].endswith(b"     "):
            return False
        for line in (left[pos], right[pos]):
            other = NUMBERED.match(line)
            if not other or other[0] != row[0]:
                return False
    return True


def merge_markdown(old, local, remote, *, agents=False):
    """Combine unambiguous adjacent edits only, never guess by word similarity."""
    before, left, right = (x.splitlines(keepends=True) for x in (old, local, remote))
    if (
        len(before) == 1
        and before[0].startswith(b"# ")
        and left
        and right
        and left[0].startswith(b"# ")
    ):
        # Ignore the final newline when comparing shared paragraphs, but
        # preserve the original bytes of the longer version.
        mine, theirs = local.splitlines(), remote.splitlines()
        check(mine[0] == theirs[0], "Competing headings.")
        if theirs == mine[: len(theirs)]:
            return local
        if mine == theirs[: len(mine)]:
            return remote
        check(
            all(plain_text(line) for line in mine[1:] + theirs[1:])
            and remote.endswith(b"\n")
            and not set(mine[1:]).intersection(theirs[1:]),
            "Ambiguous added paragraphs.",
        )
        additions = right[1:] + left[1:]
        guard_code_spans(additions, range(len(additions)))
        return remote + b"".join(left[1:])
    check(len(before) == len(left) == len(right), "Overlapping text edits.")
    # A duplicate at EOF may have no final newline. Preserve the actual
    # terminators for the merge, but compare line content for uniqueness.
    original = Counter(old.splitlines())
    result = []
    body = front_matter_end(before)
    edited = {
        i - body
        for i, (a, b, c) in enumerate(zip(before, left, right, strict=True))
        if a != b or a != c
    }
    for lines in (before, left, right):
        guard_code_spans(lines[body:], edited)
    numbered = agents and numbered_edits(before, left, right, body, original)
    for i, (a, b, c) in enumerate(zip(before, left, right, strict=True)):
        if a != b or a != c:
            check(
                i >= body
                and original[a.removesuffix(b"\n")] == 1
                and (all(plain_text(line) for line in (a, b, c)) or numbered)
                and (a in (b, c) or b == c)
                and all(
                    line == a or line.removesuffix(b"\n") not in original
                    for line in (b, c)
                ),
                "Ambiguous or competing Markdown edits.",
            )
        result.append(c if a == b else b)
    guard_code_spans(result[body:], edited)
    return b"".join(result)


def check_markdown(old, local, remote, result):
    """A clean merge can resurrect an old line that the other side moved."""

    def counts(data):
        return Counter(line for line in data.split(b"\n") if line.strip())

    base, left, right, merged = map(counts, (old, local, remote, result))
    missing = (left & right) - merged
    if missing:
        # Both sides can retain a different copy of a repeated sentence.
        # Accept only a complete, position-by-position three-way match.
        rows = [data.splitlines() for data in (old, local, remote, result)]
        # Ignore trailing blank lines for alignment only. Keep the merged bytes.
        for lines in rows:
            while lines and not lines[-1].strip(b" \t"):
                lines.pop()
        check(
            all(base[line] > 1 for line in missing)
            and len({len(lines) for lines in rows}) == 1
            and all(
                (a == b and d == c) or (a == c and d == b) or b == c == d
                for a, b, c, d in zip(*rows, strict=True)
            ),
            "Shared Markdown lines disappeared.",
        )
    for line in base:
        if not left[line] or not right[line]:
            check(not merged[line], "Removed Markdown line reappeared.")
        elif base[line] == left[line] == right[line] == 1:
            # A common deletion with two different destinations merges cleanly.
            check(merged[line] <= 1, "Duplicated Markdown line after competing moves.")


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
    # Windows treats case variants as the same file. Keep the spelling on disk.
    key_name = name.casefold()
    markdown = key_name.endswith(".md")
    ignore = Path(key_name).name == ".gitignore"
    settings = key_name == ".vscode/settings.json"
    mark = b""
    if markdown or ignore or settings:
        texts = old, local, remote
        was, own, their = (data.startswith(BOM) for data in texts)
        mark = BOM if (their if own == was else own) else b""
        old, local, remote = (data.removeprefix(BOM) for data in texts)
    if markdown:
        for data in (old, local, remote):
            check_length(data)
    if local == remote or remote == old:
        result = local
    elif local == old:
        result = remote
    elif ignore:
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
            if not markdown or not 1 <= exc.returncode <= 127:
                raise PauseError("Overlapping text edits.") from None
            # The line-based fallbacks cannot distinguish raw HTML code from
            # prose. Let Git's clean merges stand, but never guess in a conflict.
            check(
                not any(has_html_code(data) for data in (old, local, remote)),
                "Markdown conflict with literal HTML.",
            )
            if (
                key_name == "agents.md"
                and exc.returncode == 1
                and any(
                    a != b and a.startswith(b"- ") and b.startswith(b"- ")
                    for a, b in zip(old.splitlines(), local.splitlines(), strict=False)
                )
            ):
                result = replace_bullet(old, local, remote)
            else:
                result = merge_markdown(
                    old, local, remote, agents=key_name == "agents.md"
                )
        if markdown:
            check_markdown(old, local, remote, result)
    if markdown:
        check_length(result)
    if settings:
        validate_fields(
            *map(json_settings, (old, local, remote, result)), settings=True
        )
    elif key_name == "pyproject.toml":
        validate_fields(
            *(
                tomllib.loads(data.decode("utf-8"))
                for data in (old, local, remote, result)
            )
        )
    output = mark + (result.replace(b"\n", b"\r\n") if crlf else result)
    check(len(output) <= LIMIT, "Merged text too large.")
    return output


def no_conversion(values):
    if len(values) != 2 or not all(v in (b"unspecified", b"unset") for v in values):
        return False
    # check-attr prints the same word for a disabled attribute and a
    # driver literally named "unset" (similarly for "unspecified").
    prefix = b"filter." + values[0] + b"."
    return not any(
        key.startswith(prefix)
        for key in git("config", "--null", "--name-only", "--list").split(b"\0")
    )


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
            "ident",
            "--",
            name,
        ).split(b"\0")[2::3]
        check(
            no_conversion(attrs[:2])
            and attrs[2] != b"unset"
            and attrs[3] == b"lf"
            and attrs[4] in (b"unset", b"unspecified"),
            "Binary file, custom checkout filter, ident or encoding.",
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


def matches(path, expected):
    if not ordinary(path):
        return False
    digest, executable = expected
    with path.open("rb") as stream:
        if os.name != "nt" and executable is not None:
            mode = os.fstat(stream.fileno()).st_mode
            # Git tracks the owner bit. Even a group-only change on an
            # ordinary file is a user edit that a rollback must preserve.
            if bool(mode & (0o100 if executable else 0o111)) != executable:
                return False
        return hashlib.file_digest(stream, "sha256").digest() == digest


def capture(path, expected, archive):
    """Check the moved file again, in case an editor saved it just before rename."""
    check(
        matches(path, expected),
        f"File changed during sync: {path}.",
    )
    check(not os.path.lexists(archive), "Backup file exists.")
    path.rename(archive)
    try:
        check(
            matches(archive, expected),
            f"Concurrent edit captured in backup: {path}.",
        )
    except BaseException:
        if not os.path.lexists(path):
            move(archive, path)
        raise


def swap(path, expected, proposed, archive):
    capture(path, (hashlib.sha256(expected).digest(), False), archive)
    try:
        limit_replacement(proposed, archive)
        move(proposed, path)
    finally:
        if not os.path.lexists(path):
            move(archive, path)


def attribute_files(settings):
    """Preserve link/../file traversal, which git var normalizes away."""
    yield Path(".git/info/attributes"), False
    explicit = any(
        item.startswith(b"core.attributesfile\n") for item in settings.split(b"\0")
    )
    for key in ("GIT_ATTR_GLOBAL", "GIT_ATTR_SYSTEM"):
        if key == "GIT_ATTR_GLOBAL" and explicit:
            raw = git("config", "-z", "--path", "--get", "core.attributesFile")
            raw = raw.removesuffix(b"\0")
        elif key == "GIT_ATTR_GLOBAL" and os.environ.get("XDG_CONFIG_HOME"):
            yield Path(os.environ["XDG_CONFIG_HOME"]) / "git/attributes", True
            continue
        elif key == "GIT_ATTR_GLOBAL" and os.environ.get("HOME"):
            yield Path(os.environ["HOME"]) / ".config/git/attributes", True
            continue
        else:
            # Git for Windows can supply a home directory even if HOME is unset.
            try:
                raw = git("var", key).removesuffix(b"\n")
            except subprocess.CalledProcessError as exc:
                if exc.returncode == 1:  # No path, e.g. GIT_ATTR_NOSYSTEM.
                    continue
                raise PauseError(
                    "Use Git 2.42 or later to verify attribute paths."
                ) from exc
        if raw and raw != b"/dev/null":
            yield Path(os.fsdecode(raw)), key == "GIT_ATTR_GLOBAL"


def attribute_prefixes(path):
    """Include directories consumed by '..' inside POSIX link targets."""
    parent = Path.cwd()
    pending = list(reversed(path.parts))
    links = 0
    while pending:
        part = pending.pop()
        if part == "..":
            yield parent
            parent = parent.parent
        elif part.startswith("/"):
            parent = Path("/")
        elif (parent / part).is_symlink():
            links += 1
            check(links <= 40, "Check the Git attributes link.")
            # Relative targets start in the directory containing the link.
            pending.extend(reversed((parent / part).readlink().parts))
        else:
            parent /= part


def attribute_key(path):
    """Compare possible aliases even before the checkout creates the file."""
    # Reorder combining marks before case folding can turn one into a letter.
    spelling = unicodedata.normalize("NFD", str(path))
    return Path(unicodedata.normalize("NFC", spelling.casefold()))


def checkout_config(*, revisions=()):
    """Record conversion settings without putting config values in the backup."""
    try:
        values = git(
            "config",
            "--null",
            "--get-regexp",
            r"^(core\.(autocrlf|eol|filemode|safecrlf|attributesfile|checkroundtripencoding|ignorecase)|filter\..*)$",
        )
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 1:
            raise
        values = b""
    digest = hashlib.sha256(values)
    root = attribute_key(Path.cwd().resolve())
    changes = names(*CHANGED, *revisions, "--") if revisions else ()
    incoming = {Path(name): attribute_key(name) for name in changes}
    # Spelling alone cannot identify every alias of an existing file.
    incoming_ids = set()
    for name in incoming:
        try:
            info = name.lstat()
        except (FileNotFoundError, NotADirectoryError):
            continue
        if info.st_ino and stat.S_ISREG(info.st_mode):
            incoming_ids.add((info.st_dev, info.st_ino))
    conflict = "Incoming change to Git attributes. Check the configured path."
    for path, user_file in attribute_files(values):
        if incoming:
            # The checkout must not invalidate its own recovery fingerprint.
            resolved = path.resolve()
            targets = {resolved}
            if os.name == "posix":
                targets.update(attribute_prefixes(path))
            for target in targets:
                key = attribute_key(target)
                if key == root or not key.is_relative_to(root):
                    continue
                relative = key.relative_to(root)
                overlaps = [
                    name
                    for name, alias in incoming.items()
                    if relative.is_relative_to(alias) or alias.is_relative_to(relative)
                ]
                if not overlaps:
                    continue
                if target != resolved and target.is_dir():
                    # A traversal directory stays usable if no files are removed
                    # or an existing tracked child remains through the checkout.
                    # Git pathspecs need the exact spelling in the tree.
                    prefixes = {
                        Path(*name.parts[: len(relative.parts)]).as_posix()
                        for name in overlaps
                    }
                    check(len(prefixes) == 1, conflict)
                    (prefix,) = prefixes
                    removed = names(
                        *CHANGED, "--diff-filter=D", *revisions, "--", prefix
                    )
                    if not removed or any(
                        os.path.lexists(child)
                        for child in names("ls-files", "-z", "--", prefix) - removed
                    ):
                        continue
                raise PauseError(conflict)
        digest.update(os.fsencode(path) + b"\0")
        try:
            path.lstat()
        except FileNotFoundError:
            digest.update(b"\0")
            continue
        if path.is_symlink():
            reason = "Check the Git attributes link."
            parent = attribute_key(path.parent.resolve())
            check(user_file and not parent.is_relative_to(root), reason)
            target = path.parent / path.readlink()
            check(ordinary(target), reason)
            resolved = path.resolve(strict=True)
            # Reject links through a directory the checkout could remove.
            check(
                not attribute_key(resolved).is_relative_to(root)
                and not any(
                    attribute_key(p.parent.resolve()).is_relative_to(root)
                    for p in target.parents
                    if p.name == ".."
                ),
                reason,
            )
            digest.update(b"\2" + os.fsencode(resolved) + b"\0")
            path = resolved
        check(ordinary(path), "Check Git attributes.")
        with path.open("rb") as fp:
            info = os.fstat(fp.fileno())
            check((info.st_dev, info.st_ino) not in incoming_ids, conflict)
            digest.update(b"\1" + hashlib.file_digest(fp, "sha256").digest())
    return digest.hexdigest()


def missing_parents(old, new):
    """Record only absent parents of incoming additions, never local folders."""
    absent = set()
    for name in names(*CHANGED, "--diff-filter=A", old, new, "--"):
        for parent in safe_path(name).parents:
            try:
                parent.lstat()
            except FileNotFoundError:
                absent.add(parent.as_posix())
            else:
                break
    return sorted(absent)


def checkout_permissions(old, new, edits):
    """Git's tree omits private read/write bits. Save them before checkout."""
    modes = {}
    if os.name == "posix":
        for name in sorted(names(*CHANGED, "--diff-filter=a", old, new, "--")):
            path = safe_path(name)
            check(ordinary(path), f"Check permissions of {name}.")
            mode = path.lstat().st_mode
            # Rollback must reopen and verify the copy without adding access.
            check(mode & 0o400, f"Check owner read permission of {name}.")
            # Overlap replacements support only ordinary read/write bits.
            # Refuse before creating a backup or a pending recovery journal.
            check(
                name not in edits or not mode & 0o7111,
                f"Check local execute or special bits of {name}.",
            )
            modes[name] = mode & 0o777
    return modes


def snapshot(old, new, edits):
    config = checkout_config(revisions=(old, new))
    missing_dirs = missing_parents(old, new)
    permissions = checkout_permissions(old, new, edits)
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
            new_file(slot / field, content, mode=0o600)
            hashes[field] = hashlib.sha256(content).hexdigest()
        records.append({"path": name, "hashes": hashes})
    manifest = {
        "batch": batch,
        "old": old,
        "new": new,
        "files": records,
        "checkout": config,
        "missing_dirs": missing_dirs,
        "permissions": permissions,
    }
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


def original_mode(permissions, name):
    if os.name != "posix":
        return 0o777
    mode = permissions.get(name)
    check(type(mode) is int and 0 <= mode <= 0o777, f"Check saved mode of {name}.")
    return mode


def check_mode(path, mode):
    # Re-check on retries too. A saved copy may have changed since it was created.
    if os.name == "posix":
        actual = path.lstat().st_mode & 0o7777
        check(
            ordinary(path)
            and not actual & ~mode
            and (actual & 0o100) == (mode & 0o100),
            "Check recovery permissions.",
        )


def restrict_checkout(path, before, desired, mode, head):
    """Tighten only the verified checkout inode. Never chmod through a link."""
    ready()
    check(rev("HEAD") == head, "Checkout changed during recovery.")
    restrict_permissions(path, before, mode, desired)


def limit_replacement(proposed, captured):
    """A same-content editor save can narrow permissions just before capture."""
    if os.name == "posix":
        check(ordinary(captured), "Check the captured file.")
        mode = captured.lstat().st_mode & 0o666
        before = proposed.lstat()
        if before.st_mode & 0o666 & ~mode:
            check(not before.st_mode & 0o7111, "Check replacement permissions.")
            restrict_permissions(proposed, before, mode)
        check_mode(proposed, mode)


def restrict_permissions(path, before, mode, desired=None):
    # Only the worker's staged copies are outside the worktree.
    def regular():
        return ordinary(path if desired is None else safe_path(str(path)))

    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    check(regular(), "New edit during sync.")
    with os.fdopen(os.open(path, flags), "rb") as stream:
        fd = stream.fileno()
        check(os.path.samestat(before, os.fstat(fd)), "New edit during sync.")
        if desired is not None:
            check(stream.read(len(desired) + 1) == desired, "New edit during sync.")
        after_read = os.fstat(fd)
        check(
            regular()
            and os.path.samestat(before, after_read)
            and os.path.samestat(after_read, path.lstat()),
            "New edit during sync.",
        )
        # Re-read after the final path lookup. The inode can be unchanged
        # while a concurrent chmod narrows access. POSIX has no atomic
        # compare-and-chmod, so keep this check immediately before fchmod.
        current = os.fstat(fd)
        check(
            os.path.samestat(before, current)
            and current.st_nlink == 1
            and current.st_ctime_ns == after_read.st_ctime_ns == before.st_ctime_ns
            and current.st_mode == after_read.st_mode == before.st_mode,
            "Checkout permissions changed during recovery.",
        )
        os.fchmod(fd, current.st_mode & mode)
        check(os.path.samestat(current, path.lstat()), "New edit during sync.")
        check_mode(path, mode)


def restore_file(slot, record, arrived, head, started, permissions):
    path = safe_path(record["path"])
    mode = original_mode(permissions, record["path"]) & 0o666
    hashes = record["hashes"]
    expected = verify_backup(slot, hashes, "incoming" if arrived else "base")
    desired = verify_backup(slot, hashes, "merged" if arrived else "local")
    # Once seen, a later save must never be mistaken for Git's work,
    # even if the user subsequently saves an exact copy of the remote file.
    held = slot / "manual-edit"

    def put_back_late_save(captured):
        # Persist the hold before moving. Only this exact captured edit can
        # resume the move. Once another save wins, preserve later deletions too.
        prefix = b""
        with captured.open("rb") as stream:
            fingerprint = hashlib.file_digest(stream, "sha256").digest()
            before = os.fstat(stream.fileno())
            if os.name == "posix":
                prefix = (before.st_mode & 0o666).to_bytes(2)
        source = captured.name.encode() + b":"
        intent = source + fingerprint
        if not os.path.lexists(held):
            publish(held, b"changed" if os.path.lexists(path) else prefix + intent)
        check(ordinary(held), "Check the manual edit marker.")
        state = held.read_bytes()
        # An editor may have saved a stricter mode than the original file.
        # Require its recorded limit before resuming a POSIX move.
        limit = mode
        if os.name == "posix" and state != b"changed":
            bits = int.from_bytes(state[:2])
            check(
                len(state) == len(intent) + 2 and not bits & ~0o666,
                "Check saved edit permissions.",
            )
            limit &= bits
            state = state[2:]
        if state not in (intent, b"changed"):
            # Once a different save is seen, returning to the old bytes
            # must not reactivate the interrupted move.
            check(
                len(state) == len(intent) and state.startswith(source),
                "Check the manual edit marker.",
            )
            publish(held, b"changed")
            raise PauseError("New edit during sync.")
        if os.path.lexists(path):
            if state == intent:
                publish(held, b"changed")
            # The user can finish by saving the exact target. Never move
            # either file, widen permissions or lose the captured backup.
            check(
                ordinary(path) and path.read_bytes() == desired,
                "New edit during sync.",
            )
            check_mode(path, mode)
            return
        check(state == intent, "New edit during sync.")
        ready()
        check(rev("HEAD") == head, "Checkout changed during recovery.")
        try:
            target = safe_path(record["path"])
            # Git checks may take long enough for a save or replacement.
            # Do not adopt a different file on this or a subsequent retry.
            if not matches(captured, (fingerprint, None)) or not os.path.samestat(
                before, captured.lstat()
            ):
                publish(held, b"changed")
                raise PauseError("New edit during sync.")
            check_mode(captured, limit)
            move(captured, target)
        except FileExistsError:
            publish(held, b"changed")
            raise
        raise PauseError("New edit during sync.")

    # A pending move still needs validation if the captured edit now
    # resembles the original local copy or a normal Git checkout.
    pending_source = b""
    if ordinary(held):
        offset = 2 if os.name == "posix" else 0
        pending_source = held.read_bytes()[offset:].partition(b":")[0]
    saved = slot / "original"
    if os.path.lexists(saved):
        check(ordinary(saved), "Check the saved original.")
        if (
            saved.read_bytes() != verify_backup(slot, hashes, "local")
            or pending_source == b"original"
        ):
            if (
                not started
                and not arrived
                and ordinary(slot / "clean")
                and (slot / "clean").read_bytes() == expected
            ):
                return put_back_late_save(saved)
            raise PauseError("Original changed.")
        if os.name == "posix":
            mode &= saved.lstat().st_mode
    temp, archive = slot / "replacement", slot / "checkout"
    interrupted = ordinary(archive) and ordinary(temp) and temp.read_bytes() == desired
    if interrupted and (
        archive.read_bytes() not in (expected, verify_backup(slot, hashes, "incoming"))
        or pending_source == b"checkout"
    ):
        return put_back_late_save(archive)
    if ordinary(path) and path.read_bytes() == desired:
        # Git may already have written the same bytes with a wider umask.
        # Leave tighter local permissions alone and pause on a manual chmod +x.
        if os.name == "posix":
            before = path.lstat()
            actual = before.st_mode & 0o7777
            if actual & ~mode:
                check(
                    (started or arrived)
                    and ordinary(saved)
                    and not os.path.lexists(held)
                    and not os.path.lexists(archive)
                    and not actual & ~0o666
                    and desired == verify_backup(slot, hashes, "incoming"),
                    "Check recovery permissions.",
                )
                restrict_checkout(path, before, desired, mode, head)
        return
    check(not os.path.lexists(held), "New edit during sync.")
    if not ordinary(path):
        # Only resume a proven interruption between the two moves. In every
        # other case the missing path may be an intentional deletion.
        if (
            not started
            and not arrived
            and not os.path.lexists(path)
            and ordinary(saved)
            and ordinary(slot / "clean")
            and (slot / "clean").read_bytes() == expected
        ):
            ready()
            check(rev("HEAD") == head, "Checkout changed during recovery.")
            check_mode(saved, mode)
            move(saved, safe_path(record["path"]))
            return
        if not os.path.lexists(path) and interrupted:
            ready()
            check(rev("HEAD") == head, "Checkout changed during recovery.")
            check_mode(temp, mode)
            limit_replacement(temp, archive)
            move(temp, safe_path(record["path"]))
            return
        new_file(held, b"missing")
        raise PauseError("Missing or linked file. Review backup.")
    current = path.read_bytes()
    if started and not arrived and current != expected:
        # Git can write an entire incoming file before it updates HEAD.
        expected = verify_backup(slot, hashes, "incoming")
    if current != expected or not saved.exists():
        new_file(held, b"changed")
        raise PauseError("New edit during sync.")
    check_replaceable(path, record["path"])
    if not os.path.lexists(temp):
        publish(temp, desired, mode=mode)
    check(ordinary(temp) and temp.read_bytes() == desired, "Check saved replacement.")
    check_mode(temp, mode)
    ready()
    check(rev("HEAD") == head, "Checkout changed during recovery.")
    try:
        swap(path, expected, temp, archive)
    except PauseError:
        new_file(held, b"concurrent")
        raise
    check(path.read_bytes() == desired, "Check the saved original.")


def fast_forward(new):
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


def checkout_digest(commit, name, base=None, *, mode=None):
    """Hash Git's checkout representation on disk, with its EOL conversion."""
    entry = git("ls-tree", "-z", commit, "--", name)
    attrs = git("check-attr", "-z", "filter", "working-tree-encoding", "--", name)
    check(
        entry.startswith((b"100644 blob ", b"100755 blob "))
        and no_conversion(attrs.split(b"\0")[2::3]),
        f"Check interrupted checkout of {name}.",
    )
    # Non-overlapping assets are not text merge inputs. Keep memory bounded
    # even for binary files above the text limit.
    with tempfile.TemporaryFile(dir=".git") as stream:
        git(
            "cat-file", "--filters", f"--path={name}", f"{commit}:{name}", stdout=stream
        )
        stream.seek(0)
        # For the rollback copy check_mode enforces the original local bits.
        # With core.fileMode=false they can differ from the tree's owner bit.
        executable = entry.startswith(b"100755 ") if base is None else None
        expected = hashlib.file_digest(stream, "sha256").digest(), executable
        if base is not None:
            # Never add access via the recovery process's more permissive umask.
            if not os.path.lexists(base):
                stream.seek(0)
                # Partial writes must not look like a completed base on retry.
                with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
                    staged = Path(tmp) / "copy"
                    flags = (
                        os.O_WRONLY
                        | os.O_CREAT
                        | os.O_EXCL
                        | getattr(os, "O_BINARY", 0)
                    )
                    # Apply the process umask at creation, including execute bits.
                    fd = os.open(staged, flags, mode)
                    with os.fdopen(fd, "wb") as saved:
                        shutil.copyfileobj(stream, saved)
                        saved.flush()
                        os.fsync(saved.fileno())
                    check(matches(staged, expected), f"Check copy of {name}.")
                    check_mode(staged, mode)
                    move(staged, base)
            check(matches(base, expected), f"Check saved base of {name}.")
            check_mode(base, mode)
        return expected


def checkout_directory(path, *, dir_fd=None):
    try:
        info = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not info.st_ino or not stat.S_ISDIR(info.st_mode):
        return None
    if os.name == "nt" and path.is_junction():
        return None
    key = [info.st_dev, info.st_ino, getattr(info, "st_birthtime_ns", None)]
    return [key, info.st_ctime_ns, info.st_mtime_ns]


def pruning_record(root, path):
    return root / ("pruning-" + hashlib.sha256(path.as_posix().encode()).hexdigest())


@contextlib.contextmanager
def track_checkout_parent(root, path, *, capture=False, dir_fd=None):
    """Pin ancestors before capture, even if other rollbacks postpone cleanup."""
    if not path.parent.parts:
        yield
        return
    if capture:
        for parent in path.parents:
            if parent.parts:
                marker = pruning_record(root, parent)
                if not os.path.lexists(marker):
                    publish(marker, json.dumps(checkout_directory(parent)).encode())
    marker = pruning_record(root, path.parent)
    parent = path.parent if dir_fd is None else Path(".")
    before = checkout_directory(parent, dir_fd=dir_fd)
    known = (
        before
        and ordinary(marker)
        and marker.read_bytes() == json.dumps(before).encode()
    )
    yield
    # Our successful removal changes the direct parent's timestamps. Never
    # adopt a replacement or a folder already changed before the operation.
    if known:
        after = checkout_directory(parent, dir_fd=dir_fd)
        if after and after[0] == before[0]:
            publish(marker, json.dumps(after).encode())


def undo_path(old, new, name, slot, added, deleted, clean, attributes, permissions):
    """Resume a single rollback, including a stop between its two moves."""
    path = safe_path(name)
    record, archive, base = slot / "path", slot / "incoming", slot / "base"
    if os.path.lexists(slot):
        check(
            folder(slot) and ordinary(record) and record.read_bytes() == name.encode(),
            "Check checkout backup path.",
        )
    captured = os.path.lexists(archive)
    held = slot.with_suffix(".hold")
    reason = f"Partial checkout or new edit in {name}."

    def hold():
        if not os.path.lexists(held):
            new_file(held, name.encode())

    # A path cleared by the user no longer needs a rollback. An archive
    # still has to be checked, even if the worktree path is now absent.
    if clean and not captured:
        return
    if any(str(parent).casefold() in attributes for parent in path.parents):
        hold()
        raise PauseError(f"Attributes changed during checkout of {name}.")
    if not deleted:
        expected = checkout_digest(new, name)
        if captured and not matches(archive, expected):
            # The worker could have stopped after capturing a concurrent
            # save but before validating it. Put that save back without clobbering.
            hold()
            if ordinary(archive) and not os.path.lexists(path):
                ready()
                check(rev("HEAD") == old, "Checkout changed during recovery.")
                move(archive, safe_path(name))
            raise PauseError(reason)
    if clean:
        return
    check(not os.path.lexists(held), reason)
    if deleted or captured:
        if os.path.lexists(path):
            hold()
            raise PauseError(f"New edit in {name}.")
    else:
        if not matches(path, expected):
            hold()
            raise PauseError(reason)
        check_replaceable(path, name)
    if not slot.exists():
        # A crash before recording the path must not leave a half-created slot.
        with tempfile.TemporaryDirectory(dir=slot.parent) as tmp:
            staged = Path(tmp) / "slot"
            staged.mkdir()
            new_file(staged / "path", name.encode())
            staged.rename(slot)
    if not added:
        mode = original_mode(permissions, name)
        previous = checkout_digest(old, name, base, mode=mode)
    ready()
    check(rev("HEAD") == old, "Checkout changed during recovery.")
    safe_path(name)
    if not deleted and not captured:
        try:
            if added:
                with track_checkout_parent(slot.parent, path, capture=True):
                    capture(path, expected, archive)
            else:
                capture(path, expected, archive)
        except BaseException as exc:
            if isinstance(exc, PauseError):
                hold()
            # A lock may appear after the initial check. Only remove our
            # verified scratch copy when the worktree file was never moved.
            if not added and not os.path.lexists(archive) and matches(base, previous):
                base.unlink()
            raise
    if not added:
        # Git removes empty directories after deleting their final file.
        for parent in reversed(path.parents):
            if not os.path.lexists(parent):
                parent.mkdir()
            safe_path(name)
        check(not os.path.lexists(path), f"New edit in {name}.")
        check(matches(base, previous), "Checkout backup changed.")
        check_mode(base, mode)
        move(base, path)


def undo_checkout(old, new, root, edited, permissions):
    """Archive only complete checkout files. Never remove a partial or later save."""
    changed = names(*CHANGED, old, new, "--")
    added = names(*CHANGED, "--diff-filter=A", old, new, "--")
    deleted = names(*CHANGED, "--diff-filter=D", old, new, "--")
    dirty = names(*CHANGED, "--")
    # Local checkout rules can override a tracked parent, even when ignored.
    extra = names(
        "--no-literal-pathspecs",
        "ls-files",
        "--others",
        "-z",
        "--",
        ":(glob,icase)**/.gitattributes",
    )
    attributes = {
        str(Path(p).parent).casefold()
        for p in changed | dirty | extra
        if Path(p).name.casefold() == ".gitattributes"
    }
    # Freeze the candidate set. A later save to a previously clean path is
    # never part of this checkout, even if it matches the remote byte for byte.
    plan = root / "checkout-paths.json"
    if not os.path.lexists(plan):
        present = set()
        for name in added:
            try:
                if os.path.lexists(safe_path(name)):
                    present.add(name)
            except PauseError, OSError:
                present.add(name)
        candidates = sorted((present | (dirty & changed)) - edited)
        publish(plan, json.dumps(candidates).encode())
    check(ordinary(plan), "Missing checkout recovery plan.")
    candidates = json.loads(plan.read_bytes())
    check(
        isinstance(candidates, list) and set(candidates) <= changed - edited,
        "Check checkout recovery plan.",
    )
    failures = []
    for name in candidates:
        try:
            token = hashlib.sha256((old + new + name).encode()).hexdigest()
            done = root / ("restored-" + token)
            if os.path.lexists(done):
                check(
                    ordinary(done) and done.read_bytes() == name.encode(),
                    "Check recovery marker.",
                )
                continue
            path = safe_path(name)
            clean = not os.path.lexists(path) if name in added else name not in dirty
            undo_path(
                old,
                new,
                name,
                root / ("undo-" + token[:16]),
                name in added,
                name in deleted,
                clean,
                attributes,
                permissions,
            )
            publish(done, name.encode())
        except PauseError as exc:
            failures.append(str(exc))
        except (OSError, subprocess.SubprocessError) as exc:
            failures.append(access_error(name, exc))
    if failures:
        raise PauseError(" ".join(failures[:3]))


@contextlib.contextmanager
def pruning_parent(path):
    """Keep the same parent for the final identity check, removal and stamps."""
    if os.name != "posix":
        yield None
        return
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_PATH", os.O_RDONLY)
    # O_NOFOLLOW guards only the last component of each open.
    with contextlib.ExitStack() as stack:
        fd = None
        for part in (".", *path.parent.parts):
            fd = os.open(part, flags, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd


def prune_checkout_dirs(root, manifest):
    """Remove only empty parents of files actually archived during rollback."""
    missing = set(manifest["missing_dirs"])
    if not missing:
        return
    old, new = manifest["old"], manifest["new"]
    candidates = set()
    for name in names(*CHANGED, "--diff-filter=A", old, new, "--"):
        token = hashlib.sha256((old + new + name).encode()).hexdigest()
        slot = root / ("undo-" + token[:16])
        if folder(slot) and ordinary(slot / "incoming"):
            candidates.update(p for p in Path(name).parents if p.as_posix() in missing)
    for parent in sorted(candidates, key=lambda p: len(p.parts), reverse=True):
        name = parent.as_posix()
        token = hashlib.sha256(name.encode()).hexdigest()
        done = root / ("pruned-" + token)
        if os.path.lexists(done):
            check(
                ordinary(done) and done.read_bytes() == name.encode(),
                "Check directory recovery marker.",
            )
            continue
        # A local file can replace an ancestor while cleanup is paused.
        # Check from the root without following links into another tree.
        if any(
            p.parts and safe_path(p.as_posix()).is_file(follow_symlinks=False)
            for p in reversed(parent.parents)
        ):
            publish(done, name.encode())
            continue
        path = safe_path(name)
        attempt = pruning_record(root, path)
        if ordinary(attempt):
            stamp = attempt.read_bytes()
            # An interruption before recording our own timestamp change can
            # leave an empty folder. Never guess when its identity is unclear.
            try:
                with (
                    pruning_parent(path) as fd,
                    track_checkout_parent(root, path, dir_fd=fd),
                ):
                    target = safe_path(name) if fd is None else Path(path.name)
                    current = checkout_directory(target, dir_fd=fd)
                    if current and stamp == json.dumps(current).encode():
                        os.rmdir(target, dir_fd=fd)
            except OSError as exc:
                if exc.errno not in (errno.ENOENT, errno.ENOTEMPTY, errno.EEXIST):
                    raise
        publish(done, name.encode())


def resume_index(old, new, attempted):
    """Complete a stopped fast-forward only if its entire index is already in place."""
    if not git("diff", "--cached", "--name-only", "-z", "--"):
        return
    check(attempted and rev("HEAD") == old, "Staged changes.")
    # Another fetch can advance the tracking ref during the interruption.
    # Only finish the recorded revision, and only on the same history.
    git("merge-base", "--is-ancestor", new, rev(REMOTE))
    changed = names(*CHANGED, old, new, "--")
    deleted = names(*CHANGED, "--diff-filter=D", old, new, "--")
    check(
        not git("diff", "--cached", "--name-only", "-z", new, "--")
        and not changed.intersection(names(*CHANGED, "--"))
        and not any(os.path.lexists(safe_path(name)) for name in deleted),
        "Index or worktree differs from the interrupted update.",
    )
    ready(allow_staged=True)
    check(rev("HEAD") == old, "Checkout changed.")
    git("merge-base", "--is-ancestor", new, rev(REMOTE))
    fast_forward(new)
    check(rev("HEAD") == new, "Check the interrupted fast-forward.")


def recover():
    """Replay only a verified plan on its original or fast-forwarded revision."""
    ready(allow_staged=True)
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
    old, new = manifest["old"], manifest["new"]
    permissions = manifest.get("permissions")
    check(isinstance(permissions, dict), "Check saved checkout permissions.")
    check(
        all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (old, new)),
        "Unexpected revision.",
    )
    check(rev("HEAD") in (old, new), "Checkout changed.")
    check(
        manifest.get("checkout") == checkout_config(),
        "Checkout settings changed. Check Git attributes and line endings.",
    )
    marker = root / "merge-started"
    started = os.path.lexists(marker)
    if not started:
        marker = root / "merge-failed"
    attempted = os.path.lexists(marker)
    if attempted:
        check(
            ordinary(marker) and marker.read_bytes() == hashlib.sha256(raw).digest(),
            "Check the interrupted update marker.",
        )
        git("merge-base", "--is-ancestor", old, new)
    phase = root / "recovery-head"
    if not os.path.lexists(phase):
        # A ref lock can reject the final HEAD update after Git has already
        # written the entire index. Only a verified full checkout can resume.
        resume_index(old, new, attempted)
        ready()
        publish(phase, rev("HEAD").encode())
    ready()
    head = rev("HEAD")
    check(
        head in (old, new) and ordinary(phase) and phase.read_bytes() == head.encode(),
        "Checkout changed during recovery.",
    )
    arrived = head == new
    pending = []
    for i, record in enumerate(manifest["files"]):
        try:
            # A previous attempt may have restored this file and paused on a
            # different one. All later edits, including a revert, belong to the user.
            slot = root / str(i)
            done = slot / "restored"
            token = hashlib.sha256(raw + head.encode() + str(i).encode()).digest()
            check(folder(slot), "Missing backup folder.")
            if os.path.lexists(done):
                check(
                    ordinary(done) and done.read_bytes() == token,
                    "Check recovery marker.",
                )
                continue
            restore_file(slot, record, arrived, head, started, permissions)
            publish(done, token)
        except OSError as exc:
            pending.append(f"{i} ({access_error(record['path'], exc)})")
        except PauseError as exc:
            pending.append(f"{i} ({exc})")
        except (
            subprocess.SubprocessError,
            KeyError,
            ValueError,
            TypeError,
        ):
            # One late save must not block restoration of unrelated edits.
            pending.append(str(i))
    if not arrived:
        edited = {entry["path"] for entry in manifest["files"]}
        if started:
            undo_checkout(old, new, root, edited, permissions)
        elif attempted:
            # A refusal and a partial checkout can have the same exit code.
            # Never move unowned files, even on the next retry.
            check(
                set(paths(old, new)) <= edited,
                "Inspect local changes after failed merge.",
            )

    def verify_pending():
        check(
            rev("HEAD") == head and ordinary(JOURNAL) and JOURNAL.read_bytes() == raw,
            "Checkout changed.",
        )

    check(not pending, f"Check backup {batch}, slots {', '.join(pending)}.")
    if started and not arrived:
        verify_pending()
        prune_checkout_dirs(root, manifest)
    completed = root / ("applied.json" if arrived else "restored.json")
    verify_pending()
    move(JOURNAL, completed)
    if attempted and not started and not arrived and not manifest["files"]:
        # Git refused before any file changed. Only discard this attempt's
        # verified bookkeeping. Never recurse into a backup directory.
        empty = {
            index: raw,
            completed: raw,
            phase: head.encode(),
            marker: hashlib.sha256(raw).digest(),
        }
        if set(root.iterdir()) == empty.keys() and all(
            ordinary(path) and path.read_bytes() == expected
            for path, expected in empty.items()
        ):
            for path in empty:
                path.unlink()
            root.rmdir()
    return batch


def branch_options(raw):
    """Git's split_cmdline quotes the next byte even inside double quotes."""
    args = []
    word = bytearray()
    quote = None
    escaped = started = False
    for ch in raw.removesuffix(b"\n"):
        if escaped:
            word.append(ch)
            escaped = False
        elif ch == ord("\\") and quote != ord("'"):
            escaped = True
        elif ch == quote:
            quote = None
        elif quote is None and ch in b"'\"":
            quote = ch
        elif quote is None and ch in b" \t\r\n":
            if started:
                args.append(os.fsdecode(bytes(word)))
                word.clear()
                started = False
            continue
        else:
            word.append(ch)
        started = True
    check(not escaped and quote is None, "Check branch.main.mergeOptions.")
    if started:
        args.append(os.fsdecode(bytes(word)))
    return iter(args)


def verify_signatures():
    """Match explicit branch overrides for the preflight. Git enforces the merge."""
    required = (
        git("config", "--bool", "--default", "false", "--get", "merge.verifySignatures")
        == b"true\n"
    )
    raw = git("config", "--default", "", "--get", "branch.main.mergeOptions")
    options = branch_options(raw)
    needs_value = (
        "--message",
        "--file",
        "--strategy",
        "--strategy-option",
        "--into-name",
        "--cleanup",
    )
    for option in options:
        if option == "--":
            break
        # Git accepts unambiguous prefixes. --[no-]verify alone controls
        # hooks and must never be treated as a signature policy.
        if option.startswith("--verify-") and "--verify-signatures".startswith(option):
            required = True
        elif option.startswith("--no-verify-") and "--no-verify-signatures".startswith(
            option
        ):
            required = False
        # A required short option can end a cluster (-qm MESSAGE).
        # An attached value (-qmMESSAGE) consumes no further argument.
        elif re.fullmatch(r"-[nveq]*[mFsX]", option) or (
            option.startswith("--") and any(k.startswith(option) for k in needs_value)
        ):
            next(options, None)
    return required


def advance(old, new, overlap, scheduled):
    # Avoid moving user edits and filling the backup store on every retry of
    # an unsigned tip. Git still enforces its trust policy during the merge.
    if scheduled and overlap and verify_signatures():
        try:
            # Unlike verify-commit, merge defaults to at least marginal trust.
            level = git("config", "--default", "marginal", "--get", "gpg.minTrustLevel")
            trust = os.fsdecode(level.removesuffix(b"\n"))
            git("-c", f"gpg.minTrustLevel={trust}", "verify-commit", new)
        except subprocess.CalledProcessError as exc:
            raise PauseError("Cannot verify the incoming commit signature.") from exc
    edits = prepare(old, new, overlap)
    ready()
    check(
        rev("HEAD") == old and rev(REMOTE) == new and paths(old, new) == overlap,
        "Checkout changed during preparation.",
    )
    # Even an update without overlapping edits can stop between checkout and HEAD.
    root = snapshot(old, new, edits) if scheduled else None
    try:
        # Return only the verified overlapping files to the exact clean base.
        # Keep the original files and independent backup copies outside the worktree.
        for i, (name, (local, base, _, _)) in enumerate(edits.items()):
            path = safe_path(name)
            slot = root / str(i)
            new_file(slot / "clean", base, mode=path.stat().st_mode & 0o666)
            swap(path, local, slot / "clean", slot / "original")
        ready()
        check(
            rev("HEAD") == old and rev(REMOTE) == new and not paths(old, new),
            "Edit or checkout change before fast-forward.",
        )
        if not scheduled:
            check(not tracked_changes(), "Tracked changes found during fetch.")
        if root is not None:
            publish(
                root / "merge-started", hashlib.sha256(JOURNAL.read_bytes()).digest()
            )
        try:
            fast_forward(new)
        except subprocess.CalledProcessError as exc:
            # A negative return code denotes interruption by a signal.
            if root is not None and exc.returncode > 0:
                (root / "merge-started").rename(root / "merge-failed")
            raise
    finally:
        if root is not None:
            recover()
    check(rev("HEAD") == new and rev(REMOTE) == new, "Check fast-forward result.")
    ready()
    message = "Fast-forwarded to " + new[:12] + "."
    if edits:
        message += f" Preserved edits in {len(edits)} file(s). Backup {root.name}."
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
    if os.path.lexists(JOURNAL):
        check(scheduled, "Scheduled recovery pending.")
        batch = recover()
        raise PauseError(f"Recovered local edits. Backup {batch}. Retry next cycle.")
    ready()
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
    supported = {V1, *V2, *V21, *V22, *V3}
    old = hashlib.sha256(current).hexdigest() in supported
    check(old or current == source, "Different worker. Keep the existing copy.")
    if not restore and current == source:
        return
    if not restore and old and not os.path.lexists(BACKUP):
        new_file(BACKUP, current)
    check(ordinary(BACKUP), "Missing or unsafe pre-upgrade backup.")
    saved = BACKUP.read_bytes()
    check(
        hashlib.sha256(saved).hexdigest() in supported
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
        print(LOG.read_text(encoding="utf-8").splitlines()[-1])


def write_log(answer):
    """The newest line is the last. The same answer again only gets a new time."""
    # The name of a file may have signs that end a line, or that nobody could see.
    answer = "".join(c if c.isprintable() else ascii(c)[1:-1] for c in answer)
    lines = []
    if ordinary(LOG) and LOG.stat().st_size <= LIMIT:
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
        "--upgrade-task",
        action="store_true",
        help="Upgrade a stock v1, v2, v2.1, v2.2 or v3 worker.",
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
