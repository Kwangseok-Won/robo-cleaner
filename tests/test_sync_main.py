"""Exercise local synchronization against isolated repositories, without GitHub."""

import hashlib
import json
import os
import runpy
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOM = "\ufeff".encode()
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
    git(local, "remote", "set-url", "origin", upstream.as_uri())
    for path in (".gitattributes", "scripts/sync_main.py", ".codex/hooks.json"):
        (upstream / path).parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT / path, upstream / path)
    # Pin the disposable installer to this fixture. Production rejects URL rewrites.
    installer = upstream / "scripts/sync_main.py"
    project = URL.removesuffix(".git").lower().encode()
    assert installer.read_bytes().count(project) == 1
    installer.write_bytes(
        installer.read_bytes().replace(project, upstream.as_uri().lower().encode())
    )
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
    (upstream / "tool.py").write_bytes(b"speed = 1\n")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Add code")
    git(local, "pull", "--ff-only")
    (upstream / "tool.py").write_bytes(b"speed = 2\n")
    git(upstream, "commit", "-qam", "Change code")
    code = local / "tool.py"
    original = code.read_bytes()
    code.write_bytes(b"speed = 3\n")
    assert scheduled(local).endswith(b"skipped. tool.py: Overlapping edits.")
    assert code.read_bytes() == b"speed = 3\n"
    code.write_bytes(original)
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert code.read_bytes() == b"speed = 2\n"


@pytest.fixture
def editable_files(clones):
    local, upstream = clones
    (upstream / ".vscode").mkdir()
    (upstream / ".vscode/settings.json").write_bytes(
        b'{\n  "files.eol": "\\n",\n  "xml.fileAssociations": [\n'
        b'    {"pattern": "desk_v0.xml", "systemId": "https://example.org/mjcf.xsd"}\n'
        b"  ],\n}\n"
    )
    (upstream / ".gitignore").write_bytes(b"cache/\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nOld footer\n")
    (upstream / "photo.png").write_bytes(b"\x00base")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Add editable files")
    git(local, "pull", "--ff-only")
    return local, upstream


def test_scheduled_merges_independent_edits_once(editable_files):
    local, upstream = editable_files
    settings = ".vscode/settings.json"
    base = (local / settings).read_bytes()
    originals = {
        settings: base.replace(b"{\n", b'{\n  "editor.tabSize": 2, // personal\n'),
        ".gitignore": b"cache/\nfoo/\n",
        "guide.md": b"# Local guide\n\nContent\n\nOld footer\n",
    }
    for name, data in originals.items():
        (local / name).write_bytes(data)
    pattern = b"**/models/robotstudio_so101/*.xml"
    (upstream / settings).write_bytes(base.replace(b"desk_v0.xml", pattern))
    # The suffix "foo/" must not be mistaken for a complete line in "bigfoo/".
    (upstream / ".gitignore").write_bytes(b"cache/\nbigfoo/\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Independent changes")

    assert b"v3 OK" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert git(local, "diff", "--cached", "--name-only") == b""
    assert git(local, "stash", "list") == b""
    backups = local / ".git/robo-cleaner-backups"
    (batch,) = backups.iterdir()
    records = json.loads((batch / "index.json").read_bytes())["files"]
    assert {
        record["path"]: (batch / str(i) / "local").read_bytes()
        for i, record in enumerate(records)
    } == originals
    assert b"v3 OK" in scheduled(local)
    assert list(backups.iterdir()) == [batch]
    assert (local / settings).read_bytes() == originals[settings].replace(
        b"desk_v0.xml", pattern
    )
    assert (local / ".gitignore").read_bytes() == b"cache/\nbigfoo/\nfoo/\n"
    assert (
        local / "guide.md"
    ).read_bytes() == b"# Local guide\n\nContent\n\nNew footer\n"


@pytest.fixture
def touching(editable_files):
    """The edits with which v2 stopped, and what the remote did beside them."""
    local, upstream = editable_files
    base = {
        ".gitignore": b"cache/\n\n# Viewer\nviewer/modules/\n",
        "guide.md": b"# Guide\n\n- Say what it does.\n- Run the fast checks.\n- Ask.\n",
    }
    mine = {
        ".gitignore": base[".gitignore"] + b"\ntmp/\n",
        "guide.md": base["guide.md"].replace(b"does", b"does, in short"),
    }
    theirs = {
        ".gitignore": b"cache/\n\n# Web pages\nweb/*/modules/\nweb/*/results/\n",
        "guide.md": base["guide.md"].replace(b"fast", b"fast and the slow"),
    }
    for repo, files in ((upstream, base), (local, mine), (upstream, theirs)):
        for name, data in files.items():
            (repo / name).write_bytes(data)
        if repo is upstream:
            git(upstream, "commit", "-qam", "Change both files")
        if files is base:
            git(local, "pull", "--ff-only")
    return local, upstream, mine


def test_scheduled_puts_touching_edits_side_by_side(touching):
    local, upstream, mine = touching
    answer = scheduled(local)
    assert b"v3 OK" in answer and b"Kept" not in answer
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert (local / ".gitignore").read_bytes() == (
        b"cache/\n\n# Web pages\nweb/*/modules/\nweb/*/results/\n\ntmp/\n"
    )
    assert (local / "guide.md").read_bytes() == (
        b"# Guide\n\n- Say what it does, in short.\n"
        b"- Run the fast and the slow checks.\n- Ask.\n"
    )
    (batch,) = (local / ".git/robo-cleaner-backups").iterdir()
    assert (batch / "0/local").read_bytes() == mine[".gitignore"]


def test_scheduled_keeps_my_lines_of_a_document(touching):
    local, upstream, _ = touching
    (upstream / "guide.md").write_bytes(
        b"# A guide\n\n- Say what it does and why.\n- Name it.\n"
        b"- Run the fast checks.\n- Ask first.\n"
    )
    git(upstream, "commit", "-qam", "Change the same line and others")
    assert b"Kept your lines in guide.md." in scheduled(local)
    # Also the new line just behind mine is there.
    assert (local / "guide.md").read_bytes() == (
        b"# A guide\n\n- Say what it does, in short.\n- Name it.\n"
        b"- Run the fast checks.\n- Ask first.\n"
    )
    # The next change of the remote finds the same edit on the new version.
    (upstream / "guide.md").write_bytes(
        b"# A guide\n\n- Say what it does and why.\n- Name it.\n"
        b"- Run all checks.\n- Ask first.\n"
    )
    git(upstream, "commit", "-qam", "Change another line")
    answer = scheduled(local)
    assert b"v3 OK" in answer and b"Kept" not in answer
    assert (local / "guide.md").read_bytes() == (
        b"# A guide\n\n- Say what it does, in short.\n- Name it.\n"
        b"- Run all checks.\n- Ask first.\n"
    )


# Every word is a line, and every sign of it a word. So abc1, abc2 and abc3 are one line
# before and after small edits. An empty line is _.
@pytest.mark.parametrize(
    "base, mine, other, result, competes",
    [
        # Edits of neighbours.
        ("a b", "A b", "a B", "A B", False),
        ("a b", "a b m", "x y z", "x y z m", False),
        ("a b", "m a b", "x y z", "m x y z", False),
        ("a b", "a b m", "", "m", False),
        ("a b", "a m b", "x", "m x", False),
        ("abc1 b", "abc2 b", "abc1 o", "abc2 o", False),
        ("abc1 xyz1", "abc1 xyz1 m", "xyz2 abc2", "xyz2 abc2 m", False),
        # Both add something in the same place.
        ("", "m", "o", "o m", False),
        ("", "m n", "o n", "o n m n", False),
        ("", "m n", "n m", "n m m n", False),
        ("", "n", "n", "n", False),
        ("", "l n", "l o n", "l o n", False),
        ("", "l m n", "l n", "l m n", False),
        # An empty line does not hide that both have the same one with words.
        ("_ a", "a _ b", "a b", "a _ b", False),
        ("_", "m", "o _", "o m", False),
        # Both change the same line.
        ("abc1", "abc2", "abc2", "abc2", False),
        ("abc1", "abc2", "abc3", "abc2", True),
        ("abc1", "abc2", "abc3 o", "abc2 o", True),
        ("abc1", "abc2", "o abc3", "o abc2", True),
        ("abc1 b", "b", "abc2 b", "b", True),
        ("abc1 b", "abc2 b", "b", "abc2 b", True),
        # One line for another is the same line, however little they are alike.
        ("abc1", "abc2", "o", "abc2", True),
        ("abc1", "m", "abc2", "m", True),
        ("a b", "a", "a o", "a", True),
        ("a b", "m b", "x y", "m x y", True),
        # Otherwise nobody knows which is which. All new lines stay, and it is told.
        ("a b", "a", "x y z", "x y z", True),
        ("a b", "m", "x y z", "x y z m", True),
        ("abc1 b", "abc2 b", "x y z", "abc2 x y z", True),
    ],
)
def test_edits_that_touch_or_compete(base, mine, other, result, competes):
    def lines(words):
        words = words.replace("_", "\n").split(" ") if words else []
        return [" ".join(word).strip().encode() + b"\n" for word in words]

    settle = runpy.run_path(str(ROOT / "scripts/sync_main.py"))["settle"]
    assert settle(*map(lines, (mine, base, other))) == (lines(result), competes)


@pytest.mark.parametrize(
    "base, mine, other, result",
    [
        # The end of the last line is mine, also when it is missing.
        (b"a\n", b"a\nm", b"a\no\n", b"a\no\nm"),
        (b"a\n", b"a\nm\n", b"a\no", b"a\no\nm\n"),
        # My line ends stay, and a text may have rows of signs like those of Git.
        (b"a\nb\n", b"A\r\nb\r\n", b"a\nB\n", b"A\r\nB\r\n"),
        (b"a\nb\n", b"a\r\nb\r\n", b"a\nB\n", b"a\r\nB\r\n"),
        (b"=======\nb\n", b"=======\nB\n", b"<<<<<<<\nb\n", b"<<<<<<<\nB\n"),
        # The mark of a text in UTF-8 stays in front of the whole text.
        (b"a\n", BOM + b"m\na\n", b"o\na\n", BOM + b"o\nm\na\n"),
        (b"a\n", BOM + b"a\n", b"o\na\n", BOM + b"o\na\n"),
        (b"a\n", b"m\na\n", BOM + b"a\n", BOM + b"m\na\n"),
        (BOM + b"a\nb\n", BOM + b"A\nb\n", b"a\nB\n", b"A\nB\n"),
    ],
)
def test_merge_keeps_the_ends_of_lines(tmp_path, base, mine, other, result):
    combine = runpy.run_path(str(ROOT / "scripts/sync_main.py"))["combine"]
    assert combine("guide.md", base, mine, other, tmp_path) == (result, False)


@pytest.mark.parametrize(
    "name, base, mine, other, result",
    [
        # In code the mark tells the encoding, and so may the first line.
        ("tool.py", b"# a\nx\n", b"# coding: latin-1\nx\n", BOM + b"# a\nx\n", None),
        ("tool.py", b"a\nb\nc\n", b"a\nb\nC\n", BOM + b"a\nb\nc\n", BOM + b"a\nb\nC\n"),
        # Settings are looked at also when only the mark is mine.
        ("settings", b'{"a": 1}\n', BOM + b'{"a": 1}\n', b'{"a": 1, "a": 2}\n', None),
        (
            "settings",
            b'{"a": 1}\n',
            BOM + b'{"a": 1}\n',
            b'{"a": 2}\n',
            BOM + b'{"a": 2}\n',
        ),
    ],
)
def test_the_mark_of_a_text_does_not_hide_a_problem(
    tmp_path, name, base, mine, other, result
):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    name = module["SETTINGS"] if name == "settings" else name
    if result:
        assert module["combine"](name, base, mine, other, tmp_path) == (result, False)
    else:
        with pytest.raises(module["PauseError"]):
            module["combine"](name, base, mine, other, tmp_path)


@pytest.mark.parametrize(
    "name, document",
    [
        ("docs/guide.md", True),
        ("web/.gitignore", True),
        ("rules.gitignore", False),
        ("guide.md.py", False),
    ],
)
def test_only_documents_go_on_when_edits_compete(tmp_path, name, document):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    sides = b"a\n", b"A\n", b"B\n"
    if document:
        assert module["combine"](name, *sides, tmp_path) == (b"A\n", True)
    else:
        with pytest.raises(module["PauseError"], match="Overlapping edits"):
            module["combine"](name, *sides, tmp_path)


@pytest.mark.parametrize(
    "case",
    ["a long line", "one line for many", "many words", "many lines", "a long list"],
)
def test_a_large_file_does_not_keep_the_worker_busy(tmp_path, case):
    # Comparing it sign by sign, or counting every value again, would take hours.
    script = """if True:
        import pathlib, runpy, sys
        module = runpy.run_path(sys.argv[1])
        name, scratch = "guide.md", pathlib.Path(sys.argv[2])
        if sys.argv[3] == "a long line":
            text = b"ab " * 100_000
            sides = [text + word + b"\\n" for word in (b"old", b"mine", b"new")]
            result = sides[1], True
        elif sys.argv[3] == "one line for many":
            words = [b"%d" % i for i in range(200_000)]
            rows = b"\\n".join(words) + b"\\n"
            sides = b" ".join(words) + b"\\n", b"One sentence.\\n", rows
            result = b"One sentence.\\n" + rows, True
        elif sys.argv[3] in ("many words", "many lines"):
            assert module["alike"]([], [None]) == []  # nothing to compare with
            sides = [b"a\\n", b"a\\nm\\n", b"a\\n" + b"x\\n" * 1_000_000]
            if sys.argv[3] == "many words":
                rows = [range(start, start + 1000) for start in range(0, 400_000, 1000)]
                sides = [
                    b"".join(b" ".join(sign % i for i in row) + b"\\n" for row in rows)
                    for sign in (b"a%d", b"b%d", b"c%d")
                ]
            try:
                module["combine"](name, *sides, scratch)
            except module["PauseError"] as exc:
                sys.exit(str(exc) != "Large conflict.")
        else:
            name = module["SETTINGS"]
            rows = b"".join(b"%d,\\n" % i for i in range(200_000))
            sides = [
                b'{"list": [\\n' + first + rows + last + b"]}\\n"
                for first, last in ((b"", b""), (b"-1,\\n", b""), (b"", b"-2,\\n"))
            ]
            result = b'{"list": [\\n-1,\\n' + rows + b"-2,\\n]}\\n", False
        assert module["combine"](name, *sides, scratch) == result
    """
    script = [sys.executable, "-c", script, ROOT / "scripts/sync_main.py"]
    subprocess.run([*script, tmp_path, case], check=True, timeout=60)


@pytest.mark.parametrize(
    "code, output",
    [
        (-9, b""),  # stopped by a signal before it could write
        (255, b""),
        (1, b"<<<<<<<< mine\nA\n"),  # not whole
        (2, b"<<<<<<<< mine\nA\n|||||||| base\na\n========\nB\n>>>>>>>> other\n"),
    ],
)
def test_a_broken_merge_never_becomes_the_file(tmp_path, monkeypatch, code, output):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    combine = module["combine"]
    calls = []

    def merge(*words, **_):
        calls.append(words)
        answer = (1, b"") if len(calls) == 1 else (code, output)
        raise subprocess.CalledProcessError(answer[0], words, answer[1])

    monkeypatch.setitem(combine.__globals__, "git", merge)
    with pytest.raises(module["PauseError"]):
        combine("guide.md", b"a\n", b"A\n", b"B\n", tmp_path)
    assert len(calls) == 2
    calls[:] = [None]  # and the same when the first merge breaks
    monkeypatch.setitem(
        combine.__globals__, "resolve", lambda *_: pytest.fail("It has gone on.")
    )
    if code in (-9, 255):
        (tmp_path / "again").mkdir()
        with pytest.raises(module["PauseError"]):
            combine("guide.md", b"a\n", b"A\n", b"B\n", tmp_path / "again")


@pytest.mark.parametrize(
    "merged, competes, told",
    [
        ("same same mine new", False, False),
        ("same same mine", True, True),  # mine stands for the new line
        ("same same mine", False, "pause"),
        ("same same new", True, "pause"),
        ("same mine new", True, "pause"),
        ("same same gone mine new", True, "pause"),  # I have taken it away
        ("same same both mine new", True, "pause"),  # and this one both of us
        ("same same old mine new", False, True),  # beside what became of it
        ("same same same mine new", False, True),
    ],
)
def test_a_merge_with_missing_or_old_lines_pauses_or_tells(
    tmp_path, monkeypatch, merged, competes, told
):
    def text(words):
        return "".join(f"{word}\n" for word in words.split()).encode()

    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    combine, answer = module["combine"], (text(merged), competes)
    monkeypatch.setitem(combine.__globals__, "resolve", lambda *_: answer)
    sides = (
        text(f"same same {words}")
        for words in ("gone old both", "old mine", "gone new")
    )
    if told == "pause":
        with pytest.raises(module["PauseError"], match="Overlapping edits"):
            combine("guide.md", *sides, tmp_path)
    else:
        assert combine("guide.md", *sides, tmp_path) == (text(merged), told)


@pytest.mark.parametrize(
    "name, base, mine, other, result",
    [
        # Both have moved it, so in one place it looks removed and in another one new.
        *(
            (
                name,
                "tmp/ private.log cache/ build/ private.log.2",
                "tmp/ private.log.2 build/ cache/ private.log",
                "tmp/ private.log.2 cache/ build/ private.log",
                None,
            )
            for name in (".gitignore", "guide.md")
        ),
        # Both have taken away another copy. For Git these are two edits.
        (".gitignore", "k c k", "k c", "c k", None),
        ("guide.md", "k c k", "k c", "c k", None),
        ("tool.py", "k c k", "k c", "c k", "c"),
        # Some are left when each has taken away another block.
        (
            "guide.md",
            "f a f x f b f y f c f",
            "x f b f y f c f",
            "f a f x f b f y",
            "x f b f y",
        ),
    ],
)
def test_a_line_that_both_sides_keep_cannot_get_lost(
    tmp_path, name, base, mine, other, result
):
    def text(words):
        return "".join(f"{word}\n" for word in words.split()).encode()

    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    sides = (name, *map(text, (base, mine, other)), tmp_path)
    if result:
        assert module["combine"](*sides) == (text(result), False)
    else:
        with pytest.raises(module["PauseError"], match="Overlapping edits"):
            module["combine"](*sides)


@pytest.mark.parametrize("length, conflicts", [(5000, 1), (900, 6000)])
def test_marks_cannot_fill_the_memory(tmp_path, length, conflicts):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    monkey = module["combine"].__globals__
    monkey["resolve"] = lambda *_: pytest.fail("Git has written all the marks.")
    sides = [
        b"=" * length + b"\n" + (word + b"\n-\n") * conflicts
        for word in (b"a", b"A", b"B")
    ]
    with pytest.raises(module["PauseError"]):
        module["combine"]("guide.md", *sides, tmp_path)


@pytest.mark.parametrize(
    "base, mine, other, result",
    [
        # An exception that moves behind other rules shows what these hide.
        ("!k c t", "c t !k", "!k * o", None),
        # So does a new one, also far from the edits that touch.
        ("c", "k c", "o c !k", None),
        ("c", "o c !k", "k c", None),
        ("c d", "k c d", "o c !k d", None),
        ("c", "k c", r"o c \!k", None),
        # Here the comments move, and the exception with them.
        ("#1 #2 #3 !k c", "!k c #1 #2 #3", "#1 #2 #3 o !k c", None),
        ("!k #1", "#1 !k", "!k o", None),
        # The same without a conflict, also when one side only relies on an older rule.
        ("a c d", "k a c d", "a c d !k", None),
        ("a c d", "a c d !k", "k a c d", None),
        ("*.log c k", "*.log c", "*.log !k c k", None),
        ("k a c k", "k a c", "k a !k c k", None),
        ("a b c", "!m a b c", "a b c !o", None),
        # One that comes before the new rules of the other side shows nothing of them.
        ("a c", "a c k", "a !k c", "a !k c k"),
        ("a b c d", "a !m b c d", "a b c d o", "a !m b c d o"),
        ("x a b", "x a b k", "!k x a B", "!k x a B k"),
        ("a !k c", "a k !k c", "a !k C d !e", None),
        ("k a", "k a k", "k !k a", "k !k a k"),
        ("a _ b c", "a b c", "a _ b !k c", "a b !k c"),
        ("#1 a b", "#2 a !k b", "o a b", "#2 a !k b"),
        # Each side relies on a rule that the other one has taken away.
        ("*.log run.log", "run.log", "*.log", None),
        ("*.log a b c run.log", "a b c run.log", "*.log a b c", None),
        ("a b c", "c", "b c o", "c o"),
        # What is there on all sides stays where it is, between the same rules.
        ("a !k c", "m a !k c", "o a !k d", "o m a !k d"),
        ("a !k c", "a !k c m", "b !k c o", "b !k c o m"),
        # Comments and empty lines hide nothing.
        ("#1 _ a !k c", "#1 _ a !k c _ #1 m", "#1 _ a !k c o", "#1 _ a !k c o _ #1 m"),
        (r"#a\b c", r"m #a\b c", r"o #a\c c", r"m o #a\c c"),
    ],
)
def test_exceptions_of_the_ignore_rules_keep_their_place(
    tmp_path, base, mine, other, result
):
    def text(rules):
        return "".join(f"{rule.replace('_', '')}\n" for rule in rules.split()).encode()

    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    sides = (".gitignore", *map(text, (base, mine, other)), tmp_path)
    if result:
        # Mine is the only line in place of the comment, and it is told.
        told = other == "o a b"
        assert module["combine"](*sides) == (text(result), told)
    else:
        with pytest.raises(module["PauseError"], match="Competing ignore rules"):
            module["combine"](*sides)


@pytest.mark.parametrize("places", [1, 3])
def test_conflicts_that_are_too_large_to_compare_pause(tmp_path, places):
    # In one place, and together in several ones.
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    size = 501 if places == 1 else 300
    sides = (
        b"same\nsame\nsame\nsame\n".join(
            b"".join(b"%s %d %d\n" % (word, place, i) for i in range(size))
            for place in range(places)
        )
        for word in (b"base", b"mine", b"other")
    )
    with pytest.raises(module["PauseError"], match="Large conflict"):
        module["combine"]("guide.md", *sides, tmp_path)


@pytest.mark.parametrize(
    "case",
    [
        "both add",
        "the same comment",
        "both add without commas",
        "the same entry",
        "the order",
        "the order in one line",
        "one takes away",
        "one takes away in the same line",
        "one takes all away",
        "the same value",
        "another kind of value",
    ],
)
def test_settings_are_merged_only_when_nothing_is_lost(tmp_path, case):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    end = b"" if case == "both add without commas" else b","

    def settings(*entries, size=2, note=b"mine"):
        rows = b"".join(b'    "' + entry + b'"' + end + b"\n" for entry in entries)
        return b'{ // %s\n  "list": [\n%s  ],\n  "size": %d,\n}\n' % (note, rows, size)

    base, mine, other, merged = {
        "both add": (
            settings(b"a"),
            settings(b"a", b"m1", b"m2"),
            settings(b"a", b"o"),
            settings(b"a", b"o", b"m1", b"m2"),
        ),
        # Only the words for people compete.
        "the same comment": (
            settings(note=b"a note of the team"),
            settings(note=b"a note of my team"),
            settings(b"o", note=b"a note of the whole team"),
            settings(b"o", note=b"a note of my team"),
        ),
        # Each side is right, and only the merged list lacks a comma.
        "both add without commas": (
            b'{"files": [\n]}\n',
            b'{"files": [\n"m"\n]}\n',
            b'{"files": [\n"o"\n]}\n',
            None,
        ),
        # In two places, so it would be there twice.
        "the same entry": (
            settings(b"a", b"b"),
            settings(b"n", b"a", b"b"),
            settings(b"a", b"b", b"n"),
            None,
        ),
        "the order": (
            settings(b"a", b"b"),
            settings(b"a", b"b", b"m"),
            settings(b"b", b"a"),
            None,
        ),
        # My line stays, and in it the new entry has another place.
        "the order in one line": (
            b'{"args": ["a", "b"]}\n',
            b'{"args": ["a", "b", "n"]}\n',
            b'{"args": ["a", "n", "b"]}\n',
            None,
        ),
        "one takes away": (
            settings(b"a", b"b", b"c"),
            settings(b"b", b"c"),
            settings(b"a", b"b", b"c", b"o"),
            None,
        ),
        "one takes away in the same line": (
            b'{"args": ["a", "b"]}\n',
            b'{"args": ["a", "b", "m"]}\n',
            b'{"args": ["a"]}\n',
            None,
        ),
        "one takes all away": (
            b'{"args": [\n"a", "b", "c"\n]}\n',
            b'{"args": [\n]}\n',
            b'{"args": [\n"a",\n"b",\n"c",\n"o"\n]}\n',
            None,
        ),
        "the same value": (
            settings(b"a"),
            settings(b"a", size=4),
            settings(b"a", size=8),
            None,
        ),
        # For Python these two are equal.
        "another kind of value": (
            b'{"demo.mode": 2}\n',
            b'{"demo.mode": false}\n',
            b'{"demo.mode": 0}\n',
            None,
        ),
    }[case]
    sides = (module["SETTINGS"], base, mine, other, tmp_path)
    if merged:
        assert module["combine"](*sides) == (merged, case == "the same comment")
    else:
        with pytest.raises(module["PauseError"]):
            module["combine"](*sides)


@pytest.mark.parametrize(
    "case", ["duplicate_key", "negation", "binary", "encoding", "deleted", "ignored"]
)
def test_scheduled_conflict_preserves_all_files(editable_files, case):
    local, upstream = editable_files
    # A mergeable document must stay untouched if another file is unsafe.
    guide = b"# Local guide\n\nContent\n\nOld footer\n"
    (local / "guide.md").write_bytes(guide)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    if case == "duplicate_key":
        # The same setting on different lines would pass a text-only merge.
        name = ".vscode/settings.json"
        base = (local / name).read_bytes()
        mine = base.replace(b"{\n", b'{\n  "editor.tabSize": 2,\n')
        theirs = base.replace(b"\n}\n", b'\n  "editor.tabSize": 8,\n}\n')
    elif case == "negation":
        name, mine, theirs = ".gitignore", b"cache/\n!foo/\n", b"cache/\nfoo/\n"
    elif case == "binary":
        name, mine, theirs = "photo.png", b"\x00local", b"\x00remote"
    elif case == "encoding":
        name, mine, theirs = "other.md", "한글\n".encode("cp949"), b"new\n"
    elif case == "deleted":
        name, mine, theirs = "other.md", b"mine\n", None
    else:
        name, mine, theirs = "cache/private", b"private", b"remote"
        for repo in (local, upstream):
            (repo / "cache").mkdir()
    (local / name).write_bytes(mine)
    if theirs is None:
        (upstream / name).unlink()
    else:
        (upstream / name).write_bytes(theirs)
    git(upstream, "add", "-f", name)
    git(upstream, "commit", "-qam", "Competing changes")
    before = git(local, "rev-parse", "HEAD")
    answer = scheduled(local)
    assert b"v3 PAUSED" in answer and name.encode() in answer
    assert git(local, "rev-parse", "HEAD") == before
    assert git(local, "diff", "--cached", "--name-only") == b""
    assert (local / name).read_bytes() == mine
    assert (local / "guide.md").read_bytes() == guide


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
    if case != "dirty":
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


@pytest.mark.parametrize("phase", ["before", "after", "save", "delete", "tamper"])
def test_pending_sync_recovers_only_unchanged_paths(editable_files, monkeypatch, phase):
    local, upstream = editable_files
    original = b"cache/\nprivate/\n"
    (local / ".gitignore").write_bytes(original)
    (upstream / ".gitignore").write_bytes(b"cache/\nout/\n")
    (local / "guide.md").write_bytes(b"# Personal\n\nContent\n\nOld footer\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Update both files")
    before = git(local, "rev-parse", "HEAD")
    target = git(upstream, "rev-parse", "HEAD")

    # Simulate stopping before or after the fast-forward, before restoring edits.
    monkeypatch.chdir(local)
    sync = runpy.run_path(HELPER)["sync"]
    namespace = sync.__globals__
    original_git = namespace["git"]

    def interrupted(*args, **kwargs):
        if phase == "before" and args[0] == "merge":
            raise InterruptedError
        return original_git(*args, **kwargs)

    def stop():
        raise InterruptedError

    namespace.update(git=interrupted, recover=stop)
    with pytest.raises(InterruptedError):
        sync(False, True)
    head = before if phase == "before" else target
    pending = local / ".git/robo-cleaner-pending.json"
    batch = json.loads(pending.read_bytes())["batch"]
    slot = local / ".git/robo-cleaner-backups" / batch / "0"
    # The clean-looking intermediate checkout is never for the SessionStart hook.
    assert b"skipped" in invoke(local, HELPER)
    assert git(local, "rev-parse", "HEAD") == head
    assert pending.is_file()

    first = local / ".gitignore"
    if phase == "save":
        first.write_bytes(b"new editor save\n")
    elif phase == "delete":
        first.unlink()
    elif phase == "tamper":
        (slot / "merged").write_bytes(b"not the original merge\n")
    assert b"v3 PAUSED" in scheduled(local)
    footer = b"Old" if phase == "before" else b"New"
    assert (local / "guide.md").read_bytes() == (
        b"# Personal\n\nContent\n\n" + footer + b" footer\n"
    )
    assert git(local, "rev-parse", "HEAD") == head
    assert not git(local, "diff", "--cached", "--name-only")
    assert (slot / "local").read_bytes() == original
    if phase in ("before", "after"):
        assert not pending.exists()
        if phase == "before":
            assert first.read_bytes() == original
        assert b"v3 OK" in scheduled(local)
        assert first.read_bytes() == b"cache/\nout/\nprivate/\n"
        assert git(local, "rev-parse", "HEAD") == target
    else:
        assert pending.is_file()
        if phase == "delete":
            assert not first.exists()
        elif phase == "save":
            assert first.read_bytes() == b"new editor save\n"
        else:
            assert first.read_bytes() == b"cache/\nout/\n"


@pytest.mark.parametrize("phase", ["before", "after"])
def test_a_recovery_still_tells_which_file_kept_my_lines(touching, monkeypatch, phase):
    local, upstream, _ = touching
    (upstream / "guide.md").write_bytes(b"# Guide\n\n- Say what it does and why.\n")
    git(upstream, "commit", "-qam", "Change the same line")
    monkeypatch.chdir(local)
    sync = runpy.run_path(HELPER)["sync"]
    original_git = sync.__globals__["git"]

    def interrupted(*args, **kwargs):
        if phase == "before" and args[0] == "merge":
            raise InterruptedError
        return original_git(*args, **kwargs)

    def stop():
        raise InterruptedError

    # The computer stops right before or after the fast-forward.
    monkeypatch.setitem(sync.__globals__, "git", interrupted)
    monkeypatch.setitem(sync.__globals__, "recover", stop)
    with pytest.raises(InterruptedError):
        sync(False, True)
    answer = scheduled(local)
    assert b"v3 PAUSED" in answer and b"Recovered local edits." in answer
    assert (b"Kept your lines in guide.md." in answer) == (phase == "after")
    assert b"- Say what it does, in short.\n" in (local / "guide.md").read_bytes()
    assert b"v3 OK" in scheduled(local)


def test_refuse_rewritten_origin(clones):
    local, upstream = clones
    git(local, "config", "url.file:///other.insteadOf", upstream.as_uri())
    before = git(local, "rev-parse", "HEAD")
    assert b"Unexpected origin rewrite" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before


def test_explicit_upgrade_and_restore_preserve_private_workers(clones, monkeypatch):
    local, _ = clones
    monkeypatch.chdir(local)
    script = local / "scripts/sync_main.py"
    module = runpy.run_path(str(script))
    change, worker = module["replace_worker"], module["WORKER"]
    first, second = b"# first installer\n", b"# second installer\n"
    for release, data in (("v1", first), ("v2", second)):
        digest = hashlib.sha256(data).hexdigest()
        monkeypatch.setitem(module["RELEASES"], digest, release)
    backups = [module["backup_of"](release) for release in ("v1", "v2")]
    for old, backup in zip((first, second), backups, strict=True):
        worker.write_bytes(old)
        assert [change(False), change(False)] == ["v3", "v3"]
        assert worker.read_bytes() == script.read_bytes()
        assert backup.read_bytes() == old
    # The newest of the earlier ones comes back, and the other backup stays.
    assert change(True) == "v2"
    assert worker.read_bytes() == second
    assert backups[0].read_bytes() == first
    # A copy that could not come back is not replaced, and no other one comes instead.
    for wrong in (b"unverified", first):
        backups[1].write_bytes(wrong)
        for restore in (False, True):
            with pytest.raises(module["PauseError"], match="Another backup"):
                change(restore)
            assert worker.read_bytes() == second
    backups[1].write_bytes(second)
    assert change(False) == "v3"
    backups[1].write_bytes(b"unverified")
    with pytest.raises(module["PauseError"], match="Unexpected backup"):
        change(True)
    assert worker.read_bytes() == script.read_bytes()
    worker.write_bytes(b"separate installation")
    with pytest.raises(module["PauseError"]):
        change(False)
    assert worker.read_bytes() == b"separate installation"


def test_a_restore_goes_back_from_the_version_that_runs(clones, monkeypatch):
    local, _ = clones
    monkeypatch.chdir(local)
    module = runpy.run_path("scripts/sync_main.py")
    change, worker = module["replace_worker"], module["WORKER"]
    for release in ("v1", "v2"):
        digest = hashlib.sha256(release.encode()).hexdigest()
        monkeypatch.setitem(module["RELEASES"], digest, release)
    module["backup_of"]("v1").write_bytes(b"v1")  # made when v2 was installed
    worker.write_bytes(b"v2")
    assert change(True) == "v1"
    assert worker.read_bytes() == b"v1"
    assert module["backup_of"]("v2").read_bytes() == b"v2"
    with pytest.raises(module["PauseError"], match="No earlier worker"):
        change(True)
    assert worker.read_bytes() == b"v1"


def test_a_clone_that_is_behind_can_install_the_new_version(clones, monkeypatch):
    local, upstream = clones
    monkeypatch.chdir(local)
    name = "scripts/sync_main.py"
    newer = (upstream / name).read_bytes() + b"# Newer\n"
    (upstream / name).write_bytes(newer)
    git(upstream, "commit", "-qam", "Next version")
    git(local, "fetch", "-q")
    reviewed = runpy.run_path(name)["reviewed_source"]
    assert reviewed() == (local / name).read_bytes() != newer
    (local / name).write_bytes(newer)  # git restore --source=origin/main
    assert runpy.run_path(name)["reviewed_source"]() == newer
    (local / name).write_bytes(newer + b"# Mine\n")
    module = runpy.run_path(name)
    with pytest.raises(module["PauseError"], match="Review local changes"):
        module["reviewed_source"]()
    # The file is the same on both sides, so the next update has nothing to merge.
    (local / name).write_bytes(newer)
    assert b"v3 OK Fast-forwarded" in scheduled(local)
    assert git(local, "status", "--porcelain", "--untracked-files=no") == b""


def test_the_first_run_waits_for_another_one(clones, monkeypatch, capsys):
    local, _ = clones
    monkeypatch.chdir(local)
    module = runpy.run_path("scripts/sync_main.py")
    module["WORKER"].write_bytes(Path("scripts/sync_main.py").read_bytes())
    old = "2026-01-01T00:00:00 v2 OK main = origin/main.\n"
    module["LOG"].write_text(old, encoding="utf-8")
    busy = module["exclusive"]()
    busy.__enter__()  # a run of the task has just begun
    waits = []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) == 1:  # it ends with the words of the version before
            module["LOG"].write_text(old.replace("00:00", "05:00"), encoding="utf-8")
        elif len(waits) == 2:
            busy.__exit__(None, None, None)

    monkeypatch.setattr(module["time"], "sleep", wait)
    module["first_run"]("v3")
    assert len(waits) == 2
    assert " v3 OK Fast-forwarded" in capsys.readouterr().out
    # When the other one never ends, no older result is shown for the new one.
    busy = module["exclusive"]()
    busy.__enter__()
    monkeypatch.setattr(module["time"], "sleep", lambda _: None)
    with pytest.raises(module["PauseError"], match="another run"):
        module["first_run"]("v3")
    busy.__exit__(None, None, None)
    assert capsys.readouterr().out == ""
    # The first version does not write its name.
    line = "2026-01-02T00:00:00 Local sync skipped.\n"
    module["WORKER"].write_text(
        f"open('.git/robo-cleaner-sync.log', 'w').write({line!r})", encoding="utf-8"
    )
    with pytest.raises(module["PauseError"], match="another run"):
        module["first_run"]("v2")
    module["LOG"].write_text(old, encoding="utf-8")
    capsys.readouterr()
    module["first_run"]("v1")
    assert capsys.readouterr().out == line


def test_the_log_keeps_what_happened_before(clones):
    local, _ = clones
    log = local / ".git/robo-cleaner-sync.log"
    old = b"2026-01-01T00:00:00 v2 PAUSED Local sync skipped. An older reason."
    log.write_bytes(b"\xff\n" + b"first\n" * 120 + old + b"\n")
    (local / "incoming").write_bytes(b"mine\n")
    reason = scheduled(local)
    assert reason.endswith(b"overlaps a local file or directory: incoming.")
    scheduled(local)  # the same answer again only gets a new time
    lines = log.read_bytes().splitlines()
    assert len(lines) == 100
    assert lines[-2] == old and lines[-3] == b"first"
    (local / "incoming").unlink()
    assert b"v3 OK" in scheduled(local)
    assert log.read_bytes().splitlines()[-2].partition(b" ")[2] in reason


def test_the_log_has_one_line_for_a_result(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".git").mkdir()
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    for _ in range(2):  # the same result again
        module["write_log"]("v3 PAUSED 한글 a\u2028b\x85c\nd.md: Overlapping edits.")
    text = module["LOG"].read_text(encoding="utf-8")
    assert len(text.splitlines()) == 1
    assert text.partition(" ")[2] == (
        r"v3 PAUSED 한글 a\u2028b\x85c\nd.md: Overlapping edits." + "\n"
    )


def test_verify_scheduled_copy_has_the_right_clone(clones, monkeypatch):
    local, upstream = clones
    monkeypatch.chdir(local)
    module = runpy.run_path("scripts/sync_main.py")
    verify = module["verify_task"]
    for root in (local, upstream):
        xml = module["task_xml"](root, Path("pythonw.exe"), "git", "test")
        if root == local:
            verify(xml.encode("utf-16"), ["test"])
            with pytest.raises(module["PauseError"]):
                verify(xml.encode("utf-16"), ["other-owner"])
        else:
            with pytest.raises(module["PauseError"]):
                verify(xml.encode("utf-16"), ["test"])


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
        # The upgrade finds the task of this clone and runs the new copy at once.
        answer = invoke(local, "scripts/sync_main.py", "--upgrade-task")
        assert b"The task now runs v3." in answer and b" v3 OK " in answer
        # Changing the tracked script must not change the task's executable code.
        script = local / "scripts/sync_main.py"
        original = script.read_bytes()
        edited = b"raise RuntimeError()\n" + original
        script.write_bytes(edited)
        suffix = b"\n# Upstream change\n"
        (upstream / "scripts/sync_main.py").write_bytes(original + suffix)
        (upstream / "note.md").write_bytes(b"next merge\n")
        git(upstream, "commit", "-qam", "Another update")
        task("/Run")
        for _ in range(45):
            time.sleep(1)
            if (local / "note.md").read_bytes() == b"next merge\n" and not (
                local / ".git/robo-cleaner-pending.json"
            ).exists():
                break
        assert (local / "note.md").read_bytes() == b"next merge\n", (
            log.read_text(encoding="utf-8"),
            task("/Query", "/V", "/FO", "LIST"),
        )
        assert git(local, "diff", "--name-only") == b"scripts/sync_main.py"
        assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
        assert script.read_bytes() == edited + suffix
    finally:
        task("/Delete", "/F")
