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
    note = local / "note.md"
    original = note.read_bytes()
    note.write_bytes(b"editing\n")
    assert b"skipped" in scheduled(local)
    assert note.read_bytes() == b"editing\n"
    note.write_bytes(original)
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert note.read_bytes() == b"new\n"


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


def test_scheduled_keeps_appended_rules_and_adjacent_bullets(clones):
    local, upstream = clones
    original = {
        ".gitignore": b"logs/*\n!logs/keep\n\n# Web\nweb/compare/node_modules/\n",
        "AGENTS.md": b"## Tools\n- First\n- Local tool\n- Remote tool\n",
        "pyproject.toml": b'[project]\nname = "demo"\n\n[tool.qa]\nmode = 1\n',
    }
    for path, content in original.items():
        (upstream / path).write_bytes(content)
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Local sync base")
    git(local, "pull", "--ff-only")
    incoming = {
        ".gitignore": b"mutants/\nlogs/*\n!logs/keep\n\n# Pages\nweb/*/node_modules/\n",
        "AGENTS.md": original["AGENTS.md"].replace(b"Remote tool", b"New check"),
        "pyproject.toml": original["pyproject.toml"] + b"\n[tool.more]\nvalue = 1\n",
    }

    def edit(data):
        return {
            ".gitignore": data[".gitignore"] + b"\ntmp/\n",
            "AGENTS.md": data["AGENTS.md"].replace(b"Local tool", b"Manual note"),
            "pyproject.toml": data["pyproject.toml"].replace(b"demo", b"personal"),
        }

    for path, content in edit(original).items():
        (local / path).write_bytes(content)
        (upstream / path).write_bytes(incoming[path])
    git(upstream, "commit", "-qam", "Replace the last rule and edit the next bullet")
    for _ in range(2):
        assert b"v2.2 OK" in scheduled(local)
        assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
        assert git(local, "diff", "--cached", "--name-only") == b""
        assert git(local, "stash", "list") == b""
        for path, content in edit(incoming).items():
            assert (local / path).read_bytes() == content
    (batch,) = (local / ".git/robo-cleaner-backups").iterdir()
    for i, name in enumerate(sorted(original)):
        assert (batch / str(i) / "local").read_bytes() == edit(original)[name]
        assert (batch / str(i) / "merged").read_bytes() == edit(incoming)[name]


@pytest.mark.parametrize(
    ("name", "base", "mine", "remote"),
    [
        (".gitignore", b"old/\n", b"old/\n!keep\n", b"new/\n"),
        (".gitignore", b"old/\n", b"old/\ntmp/\n", b"!tmp/\nnew/\n"),
        (".gitignore", b"old/\n", b"old/\n\\!keep\n", b"new/\n"),
        (
            ".gitignore",
            b"*.log\na\nb\nprivate.log\n",
            b"a\nb\nprivate.log\n",
            b"*.log\na\nb\n",
        ),
        ("AGENTS.md", b"- A\n- B\n", b"- A\n- Local\n", b"- A\n- Remote\n"),
        (
            "AGENTS.md",
            b"- A\n- B\n- C\n",
            b"- A\n- Local\n- C\n",
            b"- A\n- B\n- D\n- B\n",
        ),
        (
            "AGENTS.md",
            b"## Allowed\n- A\n- B\n- C\n",
            b"## Allowed\n- A\n- Local\n- C\n",
            b"## Forbidden\n- A\n- B\n- D\n",
        ),
        ("README.md", b"more\n", b"mine\n", b"theirs\n"),
        (
            "pyproject.toml",
            b"x=1\n# gap\ny=2\n",
            b"y=1\n# gap\ny=2\n",
            b"x=1\n# gap\ny=3\n",
        ),
        (
            "pyproject.toml",
            b"[a]\n# gap\nx=1\n",
            b"[a]\n# gap\nx=2\n",
            b"[b]\n# gap\nx=1\n",
        ),
    ],
)
def test_unsafe_overlap_stops_before_backup(clones, name, base, mine, remote):
    local, upstream = clones
    (upstream / name).write_bytes(base)
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Base")
    git(local, "pull", "--ff-only")
    (local / name).write_bytes(mine)
    (upstream / name).write_bytes(remote)
    git(upstream, "commit", "-qam", "Concurrent edit")
    before = git(local, "rev-parse", "HEAD")
    log = scheduled(local)
    assert b"v2.2 PAUSED" in log and name.encode() in log
    assert git(local, "rev-parse", "HEAD") == before
    assert (local / name).read_bytes() == mine
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert not (local / ".git/robo-cleaner-backups").exists()


def test_merge_nested_settings_without_rewriting_comments(tmp_path):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    name = ".vscode/settings.json"
    base = (
        b'{\n  "files.associations": {\n'
        b'    "*.mjcf": "xml",\n    // Keep this note\n    "*.log": "text",\n  },\n}\n'
    )
    local = base.replace(b'"xml"', b'"mjcf"')
    remote = base.replace(b'"text"', b'"log"')
    merged = module["combine"](name, base, local, remote, tmp_path)
    assert merged == remote.replace(b'"xml"', b'"mjcf"')


def test_conflicting_values_do_not_merge_by_type_coercion_or_array_position():
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    for values in ((1, True, 2, 2), ([1, 2], [0, 2], [1, 3], [0, 3])):
        with pytest.raises(module["PauseError"]):
            module["validate_fields"](*({"setting": value} for value in values))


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

    assert b"v2.2 OK" in scheduled(local)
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
    assert b"v2.2 OK" in scheduled(local)
    assert list(backups.iterdir()) == [batch]
    assert (local / settings).read_bytes() == originals[settings].replace(
        b"desk_v0.xml", pattern
    )
    assert (local / ".gitignore").read_bytes() == b"cache/\nbigfoo/\nfoo/\n"
    assert (
        local / "guide.md"
    ).read_bytes() == b"# Local guide\n\nContent\n\nNew footer\n"


@pytest.mark.parametrize("case", ["duplicate_key", "negation", "binary", "ignored"])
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
    else:
        name, mine, theirs = "cache/private", b"private", b"remote"
        for repo in (local, upstream):
            (repo / "cache").mkdir()
    (local / name).write_bytes(mine)
    (upstream / name).write_bytes(theirs)
    git(upstream, "add", "-f", name)
    git(upstream, "commit", "-qam", "Competing changes")
    before = git(local, "rev-parse", "HEAD")
    assert b"v2.2 PAUSED" in scheduled(local)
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
    assert b"skipped" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before
    if case in ("ignored", "untracked"):
        assert (local / "incoming").read_bytes() == b"keep\n"
    if case in ("dirty", "staged"):
        assert (local / "note.md").read_bytes() == b"editing\n"


def test_an_ended_rebase_does_not_stop_the_updates(clones):
    local, upstream = clones
    # Git leaves this behind when the last commit of a rebase had a conflict.
    (local / ".git/REBASE_HEAD").write_bytes(git(local, "rev-parse", "HEAD") + b"\n")
    assert b"v2.2 OK" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (32, b"Another program has photo.png open."),
        (5, b"No permission to replace photo.png."),
    ],
)
def test_a_file_that_git_cannot_replace_is_told_before_anything_changes(
    editable_files, monkeypatch, code, reason
):
    local, upstream = editable_files
    for name in ("photo.png", "guide.md"):
        (upstream / name).write_bytes(b"# From upstream\n")
    git(upstream, "commit", "-qam", "Two files")
    (local / ".gitignore").write_bytes(b"cache/\nmine/\n")
    head, rename = git(local, "rev-parse", "HEAD"), Path.rename

    def refuse(path, target):
        if path.name != "photo.png":
            return rename(path, target)
        error = PermissionError()
        error.winerror = code
        raise error

    with monkeypatch.context() as patch, (local / "photo.png").open("rb"):
        patch.chdir(local)
        if os.name != "nt" or code == 5:  # Windows itself refuses an open file
            patch.setattr(Path, "rename", refuse)
        module = runpy.run_path(HELPER)
        module["run"](module["argparse"].Namespace(scheduled="git", install=False))
    log = (local / ".git/robo-cleaner-sync.log").read_bytes()
    assert b"v2.2 PAUSED" in log and reason in log
    assert git(local, "rev-parse", "HEAD") == head
    assert git(local, "status", "--porcelain") == b"M .gitignore"
    assert b"v2.2 OK" in scheduled(local)
    assert (local / ".gitignore").read_bytes() == b"cache/\nmine/\n"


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
    assert b"v2.2 PAUSED" in scheduled(local)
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
        assert b"v2.2 OK" in scheduled(local)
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


def test_refuse_rewritten_origin(clones):
    local, upstream = clones
    git(local, "config", "url.file:///other.insteadOf", upstream.as_uri())
    before = git(local, "rev-parse", "HEAD")
    assert b"Unexpected origin rewrite" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("version", ["V1", "V2", "V21"])
def test_explicit_upgrade_and_restore_preserve_private_workers(
    clones, monkeypatch, version
):
    local, _ = clones
    monkeypatch.chdir(local)
    script = local / "scripts/sync_main.py"
    module = runpy.run_path(str(script))
    change = module["replace_worker"]
    worker, backup = module["WORKER"], module["BACKUP"]
    old = b"# old installer\n"
    older = [
        Path(f".git/robo-cleaner-scheduled.{name}.bak")
        for name in ("v1", "before-v2.1")
    ]
    for previous in older:
        previous.write_bytes(b"unrelated older backup")
    digest = hashlib.sha256(old).hexdigest()
    monkeypatch.setitem(
        change.__globals__, version, digest if version == "V1" else {digest}
    )
    worker.write_bytes(old)
    change(False)
    change(False)
    assert worker.read_bytes() == script.read_bytes()
    assert backup.read_bytes() == old
    change(True)
    assert worker.read_bytes() == old
    backup.write_bytes(b"unverified")
    with pytest.raises(module["PauseError"]):
        change(False)
    assert worker.read_bytes() == old
    worker.write_bytes(b"separate installation")
    with pytest.raises(module["PauseError"]):
        change(False)
    assert worker.read_bytes() == b"separate installation"
    for previous in older:
        assert previous.read_bytes() == b"unrelated older backup"


def test_verify_scheduled_copy_has_the_right_clone(clones, monkeypatch):
    local, upstream = clones
    monkeypatch.chdir(local)
    module = runpy.run_path("scripts/sync_main.py")
    verify = module["verify_task"]
    pythonw = local.parent / "pythonw.exe"
    pythonw.touch()
    dll = pythonw.with_name("python315.dll")
    dll.touch()

    def xml(root=local, executable=pythonw):
        return module["task_xml"](root, executable, "git", "test")

    valid = xml()
    verify(valid.encode("utf-16"), ["test"])
    with pytest.raises(module["PauseError"]):
        verify(valid.encode("utf-16"), ["other-owner"])
    for invalid in (
        xml(upstream),
        xml(executable=Path("pythonw.exe")),
        valid.replace("PT5M", "PT15M"),
        valid.replace("TimeTrigger", "LogonTrigger"),
        valid.replace("IgnoreNew", "Parallel"),
        valid.replace("<Settings>", "<Settings><Enabled>false</Enabled>"),
        valid.replace("<TimeTrigger>", "<TimeTrigger><Enabled>false</Enabled>"),
        valid.replace("</Triggers>", "<LogonTrigger/></Triggers>"),
        valid.replace("</Repetition>", "<Duration>PT1H</Duration></Repetition>"),
        valid.replace(
            "</TimeTrigger>",
            "<EndBoundary>2030-01-01T00:00:00</EndBoundary></TimeTrigger>",
        ),
    ):
        with pytest.raises(module["PauseError"]):
            verify(invalid.encode("utf-16"), ["test"])
    dll.unlink()
    with pytest.raises(module["PauseError"]):
        verify(valid.encode("utf-16"), ["test"])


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
    # Use a known fixture as the previous worker, never a personal installation.
    previous = b"# Mock stock worker" + b"\n"
    installer = upstream / "scripts/sync_main.py"
    installer.write_bytes(
        installer.read_bytes().replace(
            b"V2 = {",
            b'V2 = {"' + hashlib.sha256(previous).hexdigest().encode() + b'",',
            1,
        )
    )
    git(upstream, "commit", "-qam", "Recognize a disposable worker")
    git(local, "pull", "--ff-only")
    (upstream / "note.md").write_bytes(b"ready\n")
    git(upstream, "commit", "-qam", "Before registration")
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
        worker.write_bytes(previous)
        result = invoke(local, "scripts/sync_main.py", "--upgrade-task")
        assert b"v2.2 OK" in result
        assert worker.read_bytes() == (local / "scripts/sync_main.py").read_bytes()
        assert (
            local / ".git/robo-cleaner-scheduled.before-v2.2.bak"
        ).read_bytes() == previous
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
