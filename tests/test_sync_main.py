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
        assert b"v3.1 OK" in scheduled(local)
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
    assert b"v3.1 PAUSED" in log and name.encode() in log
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

    assert b"v3.1 OK" in scheduled(local)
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
    assert b"v3.1 OK" in scheduled(local)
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
    assert b"v3.1 PAUSED" in scheduled(local)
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
    assert b"v3.1 OK" in scheduled(local)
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
    assert b"v3.1 PAUSED" in log and reason in log
    assert git(local, "rev-parse", "HEAD") == head
    assert git(local, "status", "--porcelain") == b"M .gitignore"
    assert b"v3.1 OK" in scheduled(local)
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
    assert b"v3.1 PAUSED" in scheduled(local)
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
        assert b"v3.1 OK" in scheduled(local)
        assert first.read_bytes() == b"cache/\nout/\nprivate/\n"
        assert git(local, "rev-parse", "HEAD") == target
    else:
        assert pending.is_file()
        if phase == "delete":
            assert not first.exists()
        elif phase == "save":
            assert first.read_bytes() == b"new editor save\n"
            # While the first file needs attention, a completed slot is the user's
            # again. Reverting it deliberately must not replay the old local edit.
            guide = local / "guide.md"
            reverted = (upstream / "guide.md").read_bytes()
            guide.write_bytes(reverted)
            # A later save of exactly the remote file is still a manual edit.
            first.write_bytes((slot / "incoming").read_bytes())
            assert b"PAUSED" in scheduled(local) and pending.exists()
            assert first.read_bytes() == (slot / "incoming").read_bytes()
            first.write_bytes((slot / "merged").read_bytes())
            assert b"Recovered" in scheduled(local)
            assert not pending.exists()
            assert guide.read_bytes() == reverted
        else:
            assert first.read_bytes() == b"cache/\nout/\n"


def test_refuse_rewritten_origin(clones):
    local, upstream = clones
    git(local, "config", "url.file:///other.insteadOf", upstream.as_uri())
    before = git(local, "rev-parse", "HEAD")
    assert b"Unexpected origin rewrite" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == before


@pytest.mark.parametrize("version", ["V1", "V2", "V21", "V22", "V3"])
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
        for name in ("v1", "before-v2.1", "before-v2.2", "before-v3")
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
        assert b"v3.1 OK" in result
        assert worker.read_bytes() == (local / "scripts/sync_main.py").read_bytes()
        assert (
            local / ".git/robo-cleaner-scheduled.before-v3.1.bak"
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


@pytest.fixture
def helper():
    return runpy.run_path(str(ROOT / "scripts/sync_main.py"))


@pytest.mark.parametrize(
    "name,old,local,remote,expected",
    [
        (
            "guide.md",
            "초안 A\n초안 B\n",
            "완료 A\n초안 B\n",
            "초안 A\n승인 B\n",
            "완료 A\n승인 B\n",
        ),
        (
            "guide.md",
            "# Plan\n",
            "# Done\n",
            "# Done\nPlan summary\n",
            "# Done\nPlan summary\n",
        ),
        (
            "guide.md",
            "# Plan\n",
            "# Done\nLocal note\n",
            "# Done\nPlan summary\n",
            "# Done\nPlan summary\nLocal note\n",
        ),
        ("guide.md", "# Allow\n", "# Allow\n- A\n", "# Allow\n# Deny\n", None),
        ("guide.md", "# Plan\n", "# Plan\nNote\n", "# Plan\nNew\n===\n", None),
        ("guide.md", "a\nb\n", "x\nb\n", "a\ny\n", "x\ny\n"),
        ("guide.md", "a\nb\n", "mine\nb\n", "theirs\nb\n", None),
        (
            "guide.md",
            "old\nA\nB\nC\nD\n",
            "A\nB\nold\nC\nD\n",
            "A\nB\nC\nD\nnew\n",
            None,
        ),
        (
            "guide.md",
            "old\nA\nold\nB\nC\nD\n",
            "A\nB\nold\nC\nD\n",
            "A\nB\nC\nD\nnew\n",
            None,
        ),
        ("helpers.py", "a\nb\n", "x\nb\n", "a\ny\n", None),
        (
            ".gitignore",
            "",
            "\ufeffprivate.log\n",
            "cache/\n",
            "\ufeffcache/\nprivate.log\n",
        ),
        (".gitignore", "*.log\nrun.log\n", "*.log\n", "run.*\n", None),
        (
            ".gitignore",
            "# old\ncache/\ntmp/\n*.log\n",
            "# new\ncache/\ntmp/\n*.log\n",
            "run.log\ncache/\ntmp/\n",
            None,
        ),
        (
            ".gitignore",
            "k\n!k\nk\nx\nk\ny\n",
            "k\n!k\nx\nk\ny\na\n",
            "k\n!k\nk\nx\ny\nb\n",
            None,
        ),
        (".gitignore", "!k\n#a\n#b\n", "!k\n#a\nk\n#b\n", "#a\n#b\n!k\n", None),
        (
            ".gitignore",
            "cache/\n",
            "private.log\ncache/\n",
            "build/\ncache/\n!private.log\n",
            None,
        ),
        (
            ".gitignore",
            "*.log\ncache/\nprivate.log\n",
            "*.log\ncache/\n",
            "*.log\n!private.log\ncache/\nprivate.log\n",
            None,
        ),
    ],
)
@pytest.mark.parametrize("uppercase", [False, True])
def test_reviewed_merges(
    helper, tmp_path, name, old, local, remote, expected, uppercase
):
    if uppercase:
        name = name.upper()
    args = (name, old.encode(), local.encode(), remote.encode(), tmp_path)
    if expected is None:
        with pytest.raises(helper["PauseError"]):
            helper["combine"](*args)
    else:
        assert helper["combine"](*args) == expected.encode()


@pytest.mark.parametrize("local,remote", [(True, False), (False, True), (True, True)])
@pytest.mark.parametrize("name", [".vscode/settings.json", ".VSCODE/Settings.json"])
def test_bom_does_not_bypass_duplicate_setting_check(
    helper, tmp_path, local, remote, name
):
    old = b'{"a":1}'
    bad = b'{"a":1,"a":2}'
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            name,
            old,
            bad if local else old,
            b"\xef\xbb\xbf" + (bad if remote else old),
            tmp_path,
        )


def test_only_independent_settings_insertions_are_allowed(helper, tmp_path):
    template = b'{\n  "cSpell.words": [\n    "a",\n    "b",\n    "c",\n  ],\n}\n'
    local = template.replace(b'"a",', b'"x", "a",')
    remote = template.replace(b'"c",', b'"c", "y",')
    merged = helper["combine"](
        ".vscode/settings.json", template, local, remote, tmp_path
    )
    assert merged == remote.replace(b'"a",', b'"x", "a",')
    for changes in (
        ([1, 2], [2, 1], [1, 2, 3], [2, 1, 3]),
        ([1, 2], [1], [1, 2, 3], [1, 3]),
        ([1], [1, 2], [1, 3], [1, 2, 2, 3]),
        ([1], [1, 2], [1, 3], [1, 3]),
        ([1], [True, 2], [1, 3], [True, 2, 3]),
    ):
        with pytest.raises(helper["PauseError"]):
            helper["validate_fields"](*changes, settings=True)


def test_large_rule_and_document_conflicts_are_bounded(helper, tmp_path):
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            ".gitignore", b"a\n", b"a\n" + b"k\n" * 100_000, b"!keep\na\n", tmp_path
        )
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "report.md", b"x\n", b"local\n", b"other\n" * 200_000, tmp_path
        )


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
    assert b"v3.1 OK" in scheduled(local)
    assert log.read_bytes().splitlines()[-2].partition(b" ")[2] in reason


def test_the_log_has_one_line_for_a_result(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".git").mkdir()
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    for _ in range(2):  # the same result again
        module["write_log"]("v3.1 PAUSED 한글 a\u2028b\x85c\nd.md: Overlapping edits.")
    text = module["LOG"].read_text(encoding="utf-8")
    assert len(text.splitlines()) == 1
    assert text.partition(" ")[2] == (
        r"v3.1 PAUSED 한글 a\u2028b\x85c\nd.md: Overlapping edits." + "\n"
    )


@pytest.mark.parametrize(
    "initial, local_path, local_text, remote_path, remote_text, allow",
    [
        # The nested ignore file itself may be untracked and ignored.
        ("*.log\nout/\n", "out/", "!run.log\n", "", "*.log\n", False),
        ("docs/.gitignore\n", "docs/", "note.txt\n", "docs/sub/", "!note.txt\n", False),
        ("logs/\n", "a/", "cache/\n", "b/", "!cache/\n", True),
        ("logs/\n", ".venv/", "*\n", "", ".venv/\n", True),
        ("logs/\n", "out/", "!run.log\n", "", "logs/\ncache/\n", True),
        ("\\#logs/\n", "out/", "!run.log\n", "", "#logs/\n", False),
        (" #logs/\n", "out/", "!run.log\n", "", "#logs/\n", False),
        ("!logs/\n", "out/", "!run.log\n", "", "#logs/\n", False),
    ],
)
def test_sync_scopes_nested_ignore_files(
    editable_files, initial, local_path, local_text, remote_path, remote_text, allow
):
    local, upstream = editable_files
    (upstream / ".gitignore").write_bytes(initial.encode())
    git(upstream, "commit", "-qam", "Initial rules")
    git(local, "pull", "-q", "--ff-only")
    before = git(local, "rev-parse", "HEAD")
    mine, other = (
        local / local_path / ".gitignore",
        upstream / remote_path / ".gitignore",
    )
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_bytes(local_text.encode())
    other.parent.mkdir(parents=True, exist_ok=True)
    other.write_bytes(remote_text.encode())
    git(upstream, "add", "-f", remote_path + ".gitignore")
    git(upstream, "commit", "-qm", "Other rules")
    status = scheduled(local)
    assert (b"Fast-forwarded" if allow else b"Competing ignore rules.") in status
    assert git(local, "rev-parse", "HEAD") == (
        git(upstream, "rev-parse", "HEAD") if allow else before
    )
    assert mine.read_bytes() == local_text.encode()


def test_parent_ignore_comments_preserve_nested_exception(clones):
    local, upstream = clones
    (upstream / "out").mkdir()
    rules = b"*.log\n!docs/\n\\#logs/\nout/\n"
    (upstream / ".gitignore").write_bytes(b"\xef\xbb\xbf# old\n" + rules)
    (upstream / "out/.gitignore").write_bytes(b"!keep.log\n")
    git(upstream, "add", "-f", ".gitignore", "out/.gitignore")
    git(upstream, "commit", "-qm", "Set up nested exception")
    git(local, "pull", "-q", "--ff-only")
    nested = local / "out/.gitignore"
    nested.write_bytes(b"!keep.log\ncache/\n")
    (local / "out/keep.log").write_bytes(b"hidden\n")
    (upstream / ".gitignore").write_bytes(b"# new\n\n" + rules + b"  \n")
    git(upstream, "commit", "-qam", "Edit only comments and blank lines")
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert git(local, "check-ignore", "out/keep.log") == b"out/keep.log"
    assert nested.read_bytes() == b"!keep.log\ncache/\n"


def test_parent_ignore_filter_cannot_activate_nested_exception(clones):
    local, upstream = clones
    (local / ".git/info/attributes").write_bytes(b"/.gitignore filter=uncomment\n")
    git(local, "config", "filter.uncomment.smudge", "sed 's/^#//'")
    git(local, "config", "filter.uncomment.clean", "sed 's/^/#/'")
    (upstream / "out").mkdir()
    (upstream / ".gitignore").write_bytes(b"#*.log\n#out/\n")
    (upstream / "out/.gitignore").write_bytes(b"cache/\n")
    git(upstream, "add", "-f", ".gitignore", "out/.gitignore")
    git(upstream, "commit", "-qm", "Store filtered ignore rules")
    git(local, "pull", "-q", "--ff-only")
    old = git(local, "rev-parse", "HEAD")
    assert (local / ".gitignore").read_bytes() == b"*.log\nout/\n"
    assert not git(local, "diff", "--name-only")
    nested = local / "out/.gitignore"
    nested.write_bytes(b"cache/\n!keep.log\n")
    (local / "out/keep.log").write_bytes(b"hidden\n")
    assert git(local, "check-ignore", "out/keep.log") == b"out/keep.log"
    (upstream / ".gitignore").write_bytes(b"#*.log\n#cache/\n")
    git(upstream, "commit", "-qam", "Change an active checkout rule")
    assert b"PAUSED" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert git(local, "check-ignore", "out/keep.log") == b"out/keep.log"
    assert nested.read_bytes() == b"cache/\n!keep.log\n"
    assert not (local / ".git/robo-cleaner-pending.json").exists()


def test_incoming_filter_blocks_parent_ignore_comment_shortcut(editable_files):
    local, upstream = editable_files
    git(local, "config", "filter.drop.smudge", "sed '/cache/d'")
    nested = local / "cache/.gitignore"
    nested.parent.mkdir()
    nested.write_bytes(b"!keep.log\n")
    old = git(local, "rev-parse", "HEAD")
    (upstream / ".gitignore").write_bytes(b"cache/\n# updated\n")
    with (upstream / ".gitattributes").open("ab") as attrs:
        attrs.write(b"\n/.gitignore filter=drop\n")
    git(upstream, "commit", "-qam", "Change ignore filter and comments")
    assert b"Check checkout attributes for .gitignore" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert git(local, "check-ignore", "cache/keep.log") == b"cache/keep.log"
    assert not (local / ".git/robo-cleaner-pending.json").exists()


def test_oversized_nested_rules_only_checked_when_relevant(editable_files):
    local, upstream = editable_files
    nested = local / "docs/.gitignore"
    nested.parent.mkdir()
    nested.write_bytes(b"x\n" * 1_100_000)
    (upstream / "guide.md").write_bytes(b"new\n")
    git(upstream, "commit", "-qam", "Only docs")
    assert b"Fast-forwarded" in scheduled(local)
    (upstream / ".gitignore").write_bytes(b"*.tmp\n")
    git(upstream, "commit", "-qam", "Different rules")
    assert b"Oversized or unusual ignore file." in scheduled(local)
    nested.write_bytes(b"x\n" * 300_000)
    assert b"Too many ignore rules." in scheduled(local)


def test_parent_removal_cannot_activate_a_tracked_exception(editable_files):
    local, upstream = editable_files
    (upstream / "out").mkdir()
    (upstream / ".gitignore").write_bytes(b"# old\nout/\n")
    (upstream / "out/.gitignore").write_bytes(b"*.log\n")
    git(upstream, "add", "-f", ".gitignore", "out/.gitignore")
    git(upstream, "commit", "-qm", "Base rules")
    git(local, "pull", "-q", "--ff-only")
    (local / ".gitignore").write_bytes(b"# mine\nout/\n")
    (local / "out/.gitignore").write_bytes(b"*.log\n!run.log\n")
    (local / "out/run.log").write_bytes(b"hidden\n")
    (upstream / ".gitignore").write_bytes(b"# old\n")
    git(upstream, "commit", "-qam", "Remove directory rule")
    assert b"Competing ignore rules." in scheduled(local)
    assert git(local, "check-ignore", "out/run.log") == b"out/run.log"
    assert (local / ".gitignore").read_bytes() == b"# mine\nout/\n"


def interrupt_checkout(local, monkeypatch, at_merge):
    """Stop inside the real sync path, before Git moves HEAD or recovery runs."""
    monkeypatch.chdir(local)
    sync = runpy.run_path(HELPER)["sync"]
    namespace = sync.__globals__
    original_git = namespace["git"]
    old = git(local, "rev-parse", "HEAD")

    def interrupted(*args, **kwargs):
        if args[0] != "merge":
            return original_git(*args, **kwargs)
        at_merge(args[-1])
        raise InterruptedError

    namespace.update(git=interrupted, recover=lambda: None)
    with pytest.raises(InterruptedError):
        sync(False, True)
    assert git(local, "rev-parse", "HEAD") == old
    assert (local / ".git/robo-cleaner-pending.json").is_file()
    return old


@pytest.mark.parametrize("change", ["head", "journal"])
def test_recovery_checks_again_after_directory_cleanup(clones, monkeypatch, change):
    local, _ = clones
    interrupt_checkout(local, monkeypatch, lambda new: None)
    recover = runpy.run_path(HELPER)["recover"]
    namespace = recover.__globals__
    prune = namespace["prune_checkout_dirs"]
    journal = namespace["JOURNAL"]
    raw = journal.read_bytes()
    root = namespace["STORE"] / json.loads(raw)["batch"]
    other = json.dumps(json.loads(raw) | {"batch": "f" * 32}).encode()

    def change_during_cleanup(folder, manifest):
        prune(folder, manifest)
        if change == "head":
            git(local, "update-ref", "HEAD", manifest["new"])
        else:
            namespace["publish"](journal, other)

    namespace["prune_checkout_dirs"] = change_during_cleanup
    with pytest.raises(namespace["PauseError"], match="Checkout changed"):
        recover()
    assert journal.read_bytes() == (raw if change == "head" else other)
    assert not (root / "restored.json").exists()


@pytest.mark.parametrize(
    "keep", ["none", "existing", "late", "empty", "locked", "parent_file"]
)
def test_rollback_new_checkout_directories(clones, monkeypatch, keep):
    local, upstream = clones
    assets = local / "assets"
    if keep == "existing":
        assets.mkdir()
    incoming = upstream / "assets/icons/a"
    incoming.parent.mkdir(parents=True)
    incoming.write_bytes(b"icon\n")
    git(upstream, "add", "assets")
    git(upstream, "commit", "-qm", "Introduce nested path")

    def interrupted(new):
        (assets / "icons").mkdir(parents=True)
        if keep != "empty":
            (assets / "icons/a").write_bytes(incoming.read_bytes())
        if keep == "late":
            (assets / ".local").write_bytes(b"local")

    old = interrupt_checkout(local, monkeypatch, interrupted)
    if keep in ("locked", "parent_file"):
        rmdir = os.rmdir

        def locked(path, *, dir_fd=None):
            if Path(path).name == "icons":
                raise PermissionError("Sharing violation")
            return rmdir(path, dir_fd=dir_fd)

        with monkeypatch.context() as patch:
            patch.setattr(os, "rmdir", locked)
            with pytest.raises(PermissionError):
                runpy.run_path(HELPER)["recover"]()
        assert (local / ".git/robo-cleaner-pending.json").exists()
        if keep == "parent_file":
            assets.rename(local / "saved")
            assets.write_bytes(b"local file")
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    if keep == "parent_file":
        assert not (local / ".git/robo-cleaner-pending.json").exists()
        assert assets.read_bytes() == b"local file"
        assert (local / "saved/icons").is_dir()
        return
    assert not (assets / "icons/a").exists()
    if keep == "empty":
        # No incoming file was observed here. The folder may be the user's.
        assert (assets / "icons").is_dir()
        return
    assert not (assets / "icons").exists()
    if keep == "late":
        assert (assets / ".local").read_bytes() == b"local"
    elif keep == "existing":
        assert assets.is_dir()
    else:
        assert not assets.exists()
        git(upstream, "rm", "-qr", "assets")
        (upstream / "assets").write_bytes(b"file\n")
        git(upstream, "add", "assets")
        git(upstream, "commit", "-qm", "Replace folder with file")
        assert b"Fast-forwarded" in scheduled(local)
        assert assets.read_bytes() == b"file\n"


@pytest.mark.skipif(os.name != "posix", reason="Needs POSIX directory descriptors")
def test_prune_does_not_follow_a_swapped_parent(clones, monkeypatch):
    local, upstream = clones
    assets = local / "assets"
    outside = local.parent / "outside"
    (outside / "icons").mkdir(parents=True)
    (upstream / "assets/icons").mkdir(parents=True)
    (upstream / "assets/icons/a").write_bytes(b"icon")
    git(upstream, "add", "assets")
    git(upstream, "commit", "-qm", "Add nested icon")

    def checkout(new):
        (assets / "icons").mkdir(parents=True)
        (assets / "icons/a").write_bytes(b"icon")

    interrupt_checkout(local, monkeypatch, checkout)
    rmdir = os.rmdir

    def replace_after_check(path, *, dir_fd=None):
        if Path(path).name == "icons":
            assets.rename(local / "moved")
            assets.symlink_to(outside, target_is_directory=True)
        return rmdir(path, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "rmdir", replace_after_check)
        runpy.run_path(HELPER)["recover"]()
    assert assets.is_symlink() and (outside / "icons").is_dir()
    assert not (local / "moved/icons").exists()
    assert not (local / ".git/robo-cleaner-pending.json").exists()


@pytest.mark.parametrize("state", ["removed", "absent", "occupied"])
def test_retry_prunes_only_unfinished_directories(clones, monkeypatch, state):
    local, upstream = clones
    # A manual removal of icons changes its parent's timestamps. That parent
    # must be kept, so interrupt the next level up in this case alone.
    parent = "assets/images" if state == "absent" else "assets"
    incoming = upstream / parent / "icons/a"
    incoming.parent.mkdir(parents=True)
    incoming.write_bytes(b"icon\n")
    git(upstream, "add", "assets")
    git(upstream, "commit", "-qm", "Add nested icon")
    assets = local / "assets"
    icons = local / parent / "icons"

    def interrupted(new):
        icons.mkdir(parents=True)
        (icons / "a").write_bytes(incoming.read_bytes())

    interrupt_checkout(local, monkeypatch, interrupted)
    recover = runpy.run_path(HELPER)["recover"]
    prune = recover.__globals__["prune_checkout_dirs"]
    rmdir = os.rmdir

    def lock_parent(path, *, dir_fd=None):
        if Path(path).absolute() == assets:
            raise PermissionError("Sharing violation")
        return rmdir(path, dir_fd=dir_fd)

    def before_pruning(root, manifest):
        if state == "absent":
            icons.rmdir()
        if state == "occupied":
            (icons / ".local").write_bytes(b"local")
        with monkeypatch.context() as patch:
            patch.setattr(os, "rmdir", lock_parent)
            prune(root, manifest)

    recover.__globals__["prune_checkout_dirs"] = before_pruning
    with pytest.raises(PermissionError):
        recover()
    if state == "absent":
        assert icons.parent.is_dir() and not icons.exists()
    if state == "occupied":
        (icons / ".local").unlink()
    else:
        assert not icons.exists()
        icons.mkdir()
    assert b"Recovered" in scheduled(local)
    assert icons.is_dir() and not list(icons.iterdir())


@pytest.mark.parametrize(
    "depth", ["direct", "ancestor", "child", "recreated", "unchanged"]
)
def test_delayed_first_prune_keeps_replaced_directories(clones, monkeypatch, depth):
    local, upstream = clones
    parent = "assets" if depth in ("direct", "recreated") else "assets/icons"
    (upstream / parent).mkdir(parents=True)
    (upstream / parent / "a").write_bytes(b"icon")
    (upstream / "z").write_bytes(b"AB")
    git(upstream, "add", "assets", "z")
    git(upstream, "commit", "-qm", "Add assets and another file")

    def interrupted(new):
        (local / parent).mkdir(parents=True)
        (local / parent / "a").write_bytes(b"icon")
        (local / "z").write_bytes(b"A")

    interrupt_checkout(local, monkeypatch, interrupted)
    assert b"PAUSED" in scheduled(local)
    assert not (local / parent / "a").exists()
    replaced = local / (parent if depth == "child" else "assets")
    if depth == "recreated":
        replaced.rmdir()
        replaced.mkdir()
    elif depth != "unchanged":
        replaced.rename(local / "earlier")
        replaced.mkdir()
    (local / "z").unlink()
    assert b"Recovered" in scheduled(local)
    if depth == "unchanged":
        assert not (local / "assets").exists()
    else:
        assert replaced.is_dir() and not list(replaced.iterdir())
        if depth != "recreated":
            assert (local / "earlier").is_dir()


@pytest.mark.parametrize("stop", ["before", "replace", "after"])
def test_interrupted_prune_checks_directory_identity(clones, monkeypatch, stop):
    local, upstream = clones
    incoming = upstream / "assets/a"
    incoming.parent.mkdir()
    incoming.write_bytes(b"icon\n")
    git(upstream, "add", "assets")
    git(upstream, "commit", "-qm", "Introduce directory")
    assets = local / "assets"

    def checkout(new):
        assets.mkdir()
        (assets / "a").write_bytes(incoming.read_bytes())

    interrupt_checkout(local, monkeypatch, checkout)
    replacement = local / "private"
    replacement.mkdir()
    rmdir = os.rmdir

    def interrupted(path, *, dir_fd=None):
        if Path(path).absolute() == assets:
            if stop == "after":
                rmdir(path, dir_fd=dir_fd)
            raise SystemExit
        return rmdir(path, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "rmdir", interrupted)
        with pytest.raises(SystemExit):
            runpy.run_path(HELPER)["recover"]()
    if stop == "replace":
        assets.rmdir()
    if stop != "before":
        replacement.rename(assets)
    assert b"Recovered" in scheduled(local)
    if stop != "before":
        assert assets.is_dir()
        return
    assert not assets.exists()
    git(upstream, "rm", "-qr", "assets")
    (upstream / "assets").write_bytes(b"file\n")
    git(upstream, "add", "assets")
    git(upstream, "commit", "-qm", "Replace directory with file")
    assert b"Fast-forwarded" in scheduled(local)
    assert assets.read_bytes() == b"file\n"


@pytest.mark.parametrize("foreign", [False, True])
def test_interrupted_checkout_with_new_index(editable_files, monkeypatch, foreign):
    local, upstream = editable_files
    guide = local / "guide.md"
    guide.write_bytes(b"# Local\n\nContent\n\nOld footer\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Change footer")
    target = git(upstream, "rev-parse", "HEAD")

    def checked_out(new):
        assert new.encode() == target
        git(local, "update-index", "--refresh")
        git(local, "read-tree", "-u", "-m", "HEAD", new)
        assert not git(local, "diff", "--cached", "--name-only", new, "--")

    old = interrupt_checkout(local, monkeypatch, checked_out)
    pending = local / ".git/robo-cleaner-pending.json"
    if foreign:
        other = local / "other.md"
        other.write_bytes(b"staged by the user\n")
        git(local, "add", "other.md")
        other.write_bytes(b"later edit\n")
        staged = git(local, "ls-files", "--stage", "-z")
        assert b"v3.1 PAUSED" in scheduled(local)
        assert pending.is_file()
        assert git(local, "rev-parse", "HEAD") == old
        assert git(local, "ls-files", "--stage", "-z") == staged
        assert other.read_bytes() == b"later edit\n"
    else:
        scheduled(local)
        assert not pending.exists()
        assert git(local, "rev-parse", "HEAD") == target
        assert not git(local, "diff", "--cached", "--name-only")
        assert guide.read_bytes() == b"# Local\n\nContent\n\nNew footer\n"


@pytest.mark.parametrize("saved", [b"", b"A\n"])
def test_interrupted_addition_keeps_a_later_save(clones, monkeypatch, saved):
    local, upstream = clones
    (upstream / "incoming").write_bytes(b"A\nB\n")
    git(upstream, "commit", "-qam", "Add two lines")
    old = interrupt_checkout(local, monkeypatch, lambda new: None)
    # No checkout happened. Even an empty file here belongs to the user.
    path = local / "incoming"
    path.write_bytes(saved)
    backups = local / ".git/robo-cleaner-backups"
    (batch,) = backups.iterdir()
    phase = batch / "recovery-head"
    plan = batch / "checkout-paths.json"
    files = set(backups.rglob("*")) | {phase, plan}
    for _ in range(2):
        assert b"Partial checkout or new edit in incoming." in scheduled(local)
        assert phase.read_bytes() == old
        assert json.loads(plan.read_bytes()) == ["incoming"]
        (hold,) = batch.glob("*.hold")
        assert hold.read_bytes() == b"incoming"
        assert set(backups.rglob("*")) == files | {hold}
        assert path.read_bytes() == saved
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert path.read_bytes() == saved


def test_interrupted_checkout_rolls_back_exact_files(editable_files, monkeypatch):
    local, upstream = editable_files
    guide = local / "guide.md"
    mine = b"# Local\n\nContent\n\nOld footer\n"
    guide.write_bytes(mine)
    (local / ".git/info/attributes").write_bytes(b"windows.txt text eol=crlf\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    (upstream / "windows.txt").write_bytes(b"A\nB\n")
    (upstream / "added.md").write_bytes(b"Added\n")
    git(upstream, "add", "guide.md", "windows.txt", "added.md")
    git(upstream, "commit", "-qm", "Update guide and add two files")
    target = git(upstream, "rev-parse", "HEAD")
    windows = local / "windows.txt"
    added = local / "added.md"

    def incomplete(new):
        # Git updated the files but has not committed its new index yet.
        for name in ("guide.md", "windows.txt", "added.md"):
            data = subprocess.check_output(
                ["git", "cat-file", "--filters", f"--path={name}", f"{new}:{name}"],
                cwd=local,
            )
            (local / name).write_bytes(data)
        assert windows.read_bytes() == b"A\r\nB\r\n"

    old = interrupt_checkout(local, monkeypatch, incomplete)
    assert b"v3.1 PAUSED" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert guide.read_bytes() == mine
    assert not windows.exists() and not added.exists()

    assert b"v3.1 OK" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == target
    assert not git(local, "diff", "--cached", "--name-only")
    assert guide.read_bytes() == b"# Local\n\nContent\n\nNew footer\n"
    assert windows.read_bytes() == b"A\r\nB\r\n"
    assert added.read_bytes() == b"Added\n"


def test_capture_preserves_a_save_between_check_and_rename(tmp_path, monkeypatch):
    module = runpy.run_path(str(ROOT / "scripts/sync_main.py"))
    path, archive = tmp_path / "incoming", tmp_path / "original"
    path.write_bytes(b"complete")
    rename = Path.rename

    def save_before_rename(source, destination):
        if source == path:
            source.write_bytes(b"late save")
        return rename(source, destination)

    monkeypatch.setattr(Path, "rename", save_before_rename)
    with pytest.raises(module["PauseError"], match="Concurrent edit"):
        module["capture"](path, (hashlib.sha256(b"complete").digest(), False), archive)
    assert path.read_bytes() == b"late save"
    assert not archive.exists()


def test_checkout_retry_leaves_a_restored_path_alone(clones, monkeypatch):
    local, upstream = clones
    (upstream / "z-last").write_bytes(b"unfinished\n")
    git(upstream, "add", "z-last")
    git(upstream, "commit", "-qm", "One more file")
    note, extra, partial = (local / name for name in ("note.md", "incoming", "z-last"))

    def interrupted(new):
        note.write_bytes(b"new\n")
        extra.write_bytes(b"incoming\n")
        partial.write_bytes(b"un")

    old = interrupt_checkout(local, monkeypatch, interrupted)
    assert b"Partial checkout" in scheduled(local)
    assert note.read_bytes() == b"old\n" and not extra.exists()
    # The editor saves exactly the incoming content after recovery.
    note.write_bytes(b"new\n")
    extra.write_bytes(b"incoming\n")
    partial.unlink()
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert note.read_bytes() == b"new\n"
    assert extra.read_bytes() == b"incoming\n"
    assert not (local / ".git/robo-cleaner-pending.json").exists()


def test_checkout_recreates_a_removed_parent_directory(editable_files, monkeypatch):
    local, upstream = editable_files
    name = "gone/nested/only.md"
    original = b"the only file\n"
    (upstream / name).parent.mkdir(parents=True)
    (upstream / name).write_bytes(original)
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Add last file")
    git(local, "pull", "-q", "--ff-only")
    git(upstream, "rm", name)
    git(upstream, "commit", "-qm", "Remove last file")

    def interrupted(new):
        alternate = local / ".git/test-index"
        shutil.copyfile(local / ".git/index", alternate)
        with monkeypatch.context() as patch:
            patch.setenv("GIT_INDEX_FILE", str(alternate))
            git(local, "update-index", "--refresh")
            git(local, "read-tree", "-u", "-m", "HEAD", new)
        assert not (local / "gone").exists()

    old = interrupt_checkout(local, monkeypatch, interrupted)
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert (local / name).read_bytes() == original
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert b"v3.1 OK" in scheduled(local)
    assert not (local / name).exists()


def test_retry_after_worker_stops_between_capture_and_replacement(clones, monkeypatch):
    local, upstream = clones
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    # Kill only the child worker. A normal exception would run swap's finally.
    worker = """
import os
import runpy
import sys
from pathlib import Path

recover = runpy.run_path(sys.argv[1])["recover"]
capture = recover.__globals__["capture"]

def stop_after_capture(path, expected, archive):
    capture(path, expected, archive)
    if path == Path("note.md"):
        assert not path.exists() and archive.read_bytes() == b"new\\n"
        os._exit(73)

recover.__globals__["capture"] = stop_after_capture
recover()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", worker, HELPER], check=False, cwd=local
    )
    assert result.returncode == 73
    assert pending.is_file() and not note.exists()
    assert b"Recovered" in scheduled(local)
    assert note.read_bytes() == b"old\n" and not pending.exists()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert b"v3.1 OK" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert note.read_bytes() == b"new\n"


@pytest.mark.parametrize("late", [False, True])
def test_repeated_locked_checkout_does_not_accumulate_backups(
    clones, monkeypatch, late
):
    local, _ = clones
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"
    backups = local / ".git/robo-cleaner-backups"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    module = runpy.run_path(HELPER)
    options = module["argparse"].Namespace(install=False, scheduled=True)
    rename = Path.rename
    blocked = []

    def deny_rename(path, destination):
        if path.absolute() == note and (not late or destination != path):
            blocked.append(path)
            raise PermissionError("Sharing violation")
        return rename(path, destination)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", deny_rename)
        for attempt in range(2):
            module["run"](options)
            assert blocked and pending.is_file()
            assert note.read_bytes() == b"new\n"
            assert git(local, "rev-parse", "HEAD") == old
            files = set(backups.rglob("*"))
            assert not any(p.name == "base" for p in files)
            if attempt == 0:
                first = files
            else:
                assert files == first
    assert b"Recovered" in scheduled(local)
    assert note.read_bytes() == b"old\n" and not pending.exists()


def test_recover_checked_out_index_after_another_fetch(editable_files, monkeypatch):
    local, upstream = editable_files
    guide = local / "guide.md"
    guide.write_bytes(b"# Local\n\nContent\n\nOld footer\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Commit B")
    target = git(upstream, "rev-parse", "HEAD")

    def checked_out(new):
        git(local, "update-index", "--refresh")
        git(local, "read-tree", "-u", "-m", "HEAD", new)
        assert not git(local, "diff", "--cached", "--name-only", new, "--")

    old = interrupt_checkout(local, monkeypatch, checked_out)
    (upstream / "other.md").write_bytes(b"later\n")
    git(upstream, "commit", "-qam", "Commit C")
    latest = git(upstream, "rev-parse", "HEAD")
    git(local, "fetch", "origin")
    assert git(local, "rev-parse", "HEAD") == old
    assert git(local, "rev-parse", "origin/main") == latest

    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == target
    assert git(local, "rev-parse", "origin/main") == latest
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert not git(local, "diff", "--cached", "--name-only")
    assert guide.read_bytes() == b"# Local\n\nContent\n\nNew footer\n"
    assert (local / "other.md").read_bytes() == b"untouched\n"

    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == latest
    assert (local / "other.md").read_bytes() == b"later\n"
    assert guide.read_bytes() == b"# Local\n\nContent\n\nNew footer\n"


@pytest.mark.parametrize("case", ["added", "modified", "partial"])
def test_recover_large_png_checkout(editable_files, monkeypatch, case):
    local, upstream = editable_files
    name = "photo.png" if case == "modified" else "new.png"
    path = local / name
    incoming = bytes(range(256)) * (3 * 4096)  # 3 MiB, no text conversions.
    original = incoming + b"old"
    if case == "modified":
        (upstream / name).write_bytes(original)
        git(upstream, "commit", "-qam", "Large original")
        git(local, "pull", "-q", "--ff-only")
    (upstream / name).write_bytes(incoming)
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Large incoming file")
    target = git(upstream, "rev-parse", "HEAD")

    def incomplete(new):
        # Git wrote the file but has not committed the replacement index.
        path.write_bytes(incoming[:-1] if case == "partial" else incoming)

    old = interrupt_checkout(local, monkeypatch, incomplete)
    status = scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    pending = local / ".git/robo-cleaner-pending.json"
    if case == "partial":
        assert b"PAUSED" in status and pending.is_file()
        assert path.read_bytes() == incoming[:-1]
        return
    assert b"Recovered" in status and not pending.exists()
    if case == "modified":
        assert path.read_bytes() == original
    else:
        assert not path.exists()
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == target
    assert path.read_bytes() == incoming


def test_adjacent_fences_cannot_be_merged_by_line(helper, tmp_path):
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "doc.md",
            b"~~~text\n~~~~\nbody\n",
            b"~~~~text\n~~~~\nbody\n",
            b"~~~text\n~~~\nbody\n",
            tmp_path,
        )


def test_markdown_limit_includes_last_line_and_merged_output(helper, tmp_path):
    combine = helper["combine"]
    limit = b"line\n" * 50_000
    assert combine("doc.md", limit, limit, limit, tmp_path) == limit
    with pytest.raises(helper["PauseError"], match="Markdown lines"):
        combine("doc.md", limit, limit + b"tail", limit, tmp_path)
    base = b"start\n" + b"line\n" * 39_998 + b"end\n"
    local = b"local\n" * 10_000 + base
    incoming = base + b"remote\n" * 10_000
    with pytest.raises(helper["PauseError"], match="Markdown lines"):
        combine("doc.md", base, local, incoming, tmp_path)


def test_partial_addition_later_saved_as_exact_incoming(clones, monkeypatch):
    local, upstream = clones
    (upstream / "incoming").write_bytes(b"AB")
    git(upstream, "commit", "-qam", "Change incoming file")
    path = local / "incoming"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(local, monkeypatch, lambda new: None)
    path.write_bytes(b"A")
    assert b"PAUSED" in scheduled(local)
    assert pending.is_file() and path.read_bytes() == b"A"
    # Once seen as a possible edit, this file cannot become a checkout on retry.
    path.write_bytes(b"AB")
    assert b"PAUSED" in scheduled(local)
    assert path.read_bytes() == b"AB" and pending.is_file()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


def test_worker_stops_after_renaming_a_late_save_on_addition(clones, monkeypatch):
    local, _ = clones
    path = local / "incoming"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(
        local, monkeypatch, lambda new: path.write_bytes(b"incoming\n")
    )
    # Stop the child between rename and the post-rename digest check in capture.
    worker = r"""
import os
import runpy
import sys
from pathlib import Path

rename = Path.rename

def save_and_exit(source, destination):
    if source == Path("incoming") and destination != source:
        source.write_bytes(b"saved by editor\n")
        rename(source, destination)
        assert not source.exists() and destination.read_bytes() == b"saved by editor\n"
        os._exit(74)
    return rename(source, destination)

Path.rename = save_and_exit
runpy.run_path(sys.argv[1])["recover"]()
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", worker, HELPER], check=False, cwd=local
    )
    assert result.returncode == 74
    assert pending.is_file() and not path.exists()
    assert b"PAUSED" in scheduled(local)
    assert path.read_bytes() == b"saved by editor\n" and pending.is_file()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


def test_ambiguous_addition_does_not_block_other_rollbacks(clones, monkeypatch):
    local, upstream = clones
    partial, complete = local / "a.txt", local / "b.txt"
    (upstream / "a.txt").write_bytes(b"AB")
    (upstream / "b.txt").write_bytes(b"complete\n")
    git(upstream, "add", "a.txt", "b.txt")
    git(upstream, "commit", "-qm", "Add two files")

    def incomplete(new):
        partial.write_bytes(b"A")
        complete.write_bytes(b"complete\n")

    old = interrupt_checkout(local, monkeypatch, incomplete)
    assert b"PAUSED" in scheduled(local)
    assert (local / ".git/robo-cleaner-pending.json").is_file()
    assert partial.read_bytes() == b"A"
    assert not complete.exists()
    backups = local / ".git/robo-cleaner-backups"
    assert any(p.read_bytes() == b"complete\n" for p in backups.rglob("incoming"))
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


@pytest.mark.parametrize("added", [True, False])
def test_rollback_executable_checkout(editable_files, monkeypatch, added):
    local, upstream = editable_files
    name = "tool.sh"
    path = local / name

    def commit_script(data):
        (upstream / name).write_bytes(data)
        git(upstream, "add", name)
        # Force the Git mode even on a Windows filesystem without POSIX mode bits.
        git(upstream, "update-index", "--chmod=+x", name)
        git(upstream, "commit", "-qm", "Executable script")
        assert git(upstream, "ls-tree", "HEAD", "--", name).startswith(b"100755 ")

    original = b"#!/bin/sh\necho old\n"
    incoming = b"#!/bin/sh\necho replacement\n"
    if not added:
        commit_script(original)
        git(local, "pull", "-q", "--ff-only")
    commit_script(incoming)

    def interrupted(new):
        alternate = local / ".git/test-index"
        shutil.copyfile(local / ".git/index", alternate)
        with monkeypatch.context() as patch:
            patch.setenv("GIT_INDEX_FILE", str(alternate))
            git(local, "update-index", "--refresh")
            git(local, "read-tree", "-u", "-m", "HEAD", new)
        assert path.read_bytes() == incoming

    old = interrupt_checkout(local, monkeypatch, interrupted)
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "status", "--porcelain")
    if added:
        assert not path.exists()
    else:
        assert path.read_bytes() == original
        if os.name != "nt":
            assert path.stat().st_mode & 0o100
    assert b"Fast-forwarded" in scheduled(local)
    assert path.read_bytes() == incoming
    assert git(local, "ls-files", "--stage", name).startswith(b"100755 ")


@pytest.mark.parametrize("side", ["local", "remote"])
@pytest.mark.parametrize(
    "rules, name, protected",
    [
        ("docs/.gitattributes", "note.md", False),
        (".gitattributes", "note.md", True),
        ("docs/.gitattributes", "docs/nested/note.md", True),
    ],
)
def test_rollback_attribute_scope(
    editable_files, monkeypatch, side, rules, name, protected
):
    local, upstream = editable_files
    (upstream / "docs/nested").mkdir(parents=True)
    (upstream / "docs/.gitattributes").write_bytes(b"# initial\n")
    (upstream / "docs/nested/note.md").write_bytes(b"initial\n")
    git(upstream, "add", "docs")
    git(upstream, "commit", "-qm", "Base files")
    git(local, "pull", "-q", "--ff-only")
    path = local / name
    original = path.read_bytes()
    config = (local if side == "local" else upstream) / rules
    config.write_bytes(config.read_bytes() + b"*.md text eol=crlf\n")
    (upstream / name).write_bytes(b"incoming\n")
    git(upstream, "commit", "-qam", "New text")

    def interrupted(new):
        # Only the document has reached the worktree. Git still uses the old index.
        data = subprocess.check_output(
            ["git", "cat-file", "--filters", f"--path={name}", f"{new}:{name}"],
            cwd=local,
        )
        path.write_bytes(data)

    old = interrupt_checkout(local, monkeypatch, interrupted)
    incoming = path.read_bytes()
    status = scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert (local / ".git/robo-cleaner-pending.json").exists() == protected
    assert path.read_bytes() == (incoming if protected else original)
    assert (b"Attributes changed" if protected else b"Recovered") in status


def test_rollback_retries_incomplete_base_copy(clones, monkeypatch):
    local, _ = clones
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    module = runpy.run_path(HELPER)
    options = module["argparse"].Namespace(install=False, scheduled=True)
    copies = []

    def interrupted(source, destination, *args, **kwargs):
        copies.append(source.read(2))
        destination.write(copies[-1])
        raise OSError("Interrupted copy")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "copyfileobj", interrupted)
        module["run"](options)
    assert copies == [b"ol"]
    assert pending.is_file() and note.read_bytes() == b"new\n"
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not pending.exists() and note.read_bytes() == b"old\n"
    assert b"Fast-forwarded" in scheduled(local)
    assert note.read_bytes() == b"new\n"


def interrupt_overlap_swap(editable_files, monkeypatch, stop, save):
    local, upstream = editable_files
    guide = local / "guide.md"
    mine = b"# Mine\n\nContent\n\nOld footer\n"
    combined = mine.replace(b"Old footer", b"New footer")
    guide.write_bytes(mine)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Update footer")
    monkeypatch.chdir(local)
    sync = runpy.run_path(HELPER)["sync"]
    namespace = sync.__globals__
    real_swap = namespace["swap"]

    def interrupt(path, expected, proposed, archive):
        if archive.name == stop:
            if save != "none":
                path.write_bytes(b"late save")
            path.rename(archive)
            raise InterruptedError
        real_swap(path, expected, proposed, archive)

    namespace["swap"] = interrupt
    if stop == "original":
        namespace["recover"] = lambda: None
    with pytest.raises((InterruptedError, namespace["PauseError"])):
        sync(False, True)
    assert not guide.exists()
    return guide, mine, combined


@pytest.mark.parametrize("stop", ["original", "checkout"])
@pytest.mark.parametrize("save", ["none", "before", "both"])
def test_interrupted_overlap_swap(editable_files, monkeypatch, stop, save):
    local, _ = editable_files
    guide, mine, combined = interrupt_overlap_swap(
        editable_files, monkeypatch, stop, save
    )
    if save != "none":
        if save == "both":
            guide.write_bytes(b"later save")
        for _ in range(2):
            assert b"PAUSED" in scheduled(local)
            assert guide.read_bytes() == (
                b"later save" if save == "both" else b"late save"
            )
            assert (local / ".git/robo-cleaner-pending.json").is_file()
        return
    assert b"Recovered" in scheduled(local)
    assert guide.read_bytes() == (mine if stop == "original" else combined)
    assert b"v3.1 OK" in scheduled(local)
    assert guide.read_bytes() == combined


@pytest.mark.parametrize("stop", ["original", "checkout"])
def test_late_save_retries_interrupted_marker(editable_files, monkeypatch, stop):
    local, _ = editable_files
    guide, mine, combined = interrupt_overlap_swap(
        editable_files, monkeypatch, stop, "before"
    )
    pending = local / ".git/robo-cleaner-pending.json"
    batch = json.loads(pending.read_bytes())["batch"]
    slot = local / ".git/robo-cleaner-backups" / batch / "0"
    recover = runpy.run_path(HELPER)["recover"]
    create = recover.__globals__["new_file"]

    def interrupt(path, data, **kwargs):
        if path.name.partition(".")[0] == "manual-edit":
            with path.open("xb"):
                raise InterruptedError
        create(path, data, **kwargs)

    recover.__globals__["new_file"] = interrupt
    with pytest.raises(recover.__globals__["PauseError"]):
        recover()
    assert not (slot / "manual-edit").exists() and not guide.exists()
    assert (slot / stop).read_bytes() == b"late save"
    assert b"PAUSED" in scheduled(local)
    assert guide.read_bytes() == b"late save"
    guide.write_bytes(mine if stop == "original" else combined)
    assert b"Recovered" in scheduled(local)
    assert not pending.exists()


@pytest.mark.parametrize("stop", ["original", "checkout"])
@pytest.mark.parametrize("phase", ["before", "after", "newer", "during"])
def test_late_save_resume_preserves_later_edits(
    editable_files, monkeypatch, stop, phase
):
    local, upstream = editable_files
    guide, _, _ = interrupt_overlap_swap(editable_files, monkeypatch, stop, "before")
    pending = local / ".git/robo-cleaner-pending.json"
    batch = json.loads(pending.read_bytes())["batch"]
    slot = local / ".git/robo-cleaner-backups" / batch / "0"
    backup = slot / stop
    assert backup.read_bytes() == b"late save"
    if phase == "newer":
        guide.write_bytes(b"newest save")
    else:
        recover = runpy.run_path(HELPER)["recover"]
        namespace = recover.__globals__
        move = namespace["move"]

        def interrupt(source, destination):
            if source.absolute() != backup:
                return move(source, destination)
            if phase == "after":
                move(source, destination)
            elif phase == "during":
                guide.write_bytes(b"newest save")
                return move(source, destination)
            raise InterruptedError

        namespace["move"] = interrupt
        with pytest.raises(namespace["PauseError"]):
            recover()
    if phase == "before":
        assert not guide.exists()
        assert b"PAUSED" in scheduled(local)
    if phase in ("newer", "during"):
        assert b"PAUSED" in scheduled(local)
        assert guide.read_bytes() == b"newest save"
        guide.unlink()
        assert b"PAUSED" in scheduled(local)
        assert not guide.exists() and backup.read_bytes() == b"late save"
    else:
        assert guide.read_bytes() == b"late save"
        incoming = (upstream / "guide.md").read_bytes()
        guide.write_bytes(incoming)
        assert b"PAUSED" in scheduled(local)
        assert guide.read_bytes() == incoming
    assert pending.is_file()


@pytest.fixture(params=["original", "checkout"])
def interrupted_late_save(helper, tmp_path, monkeypatch, request):
    monkeypatch.chdir(tmp_path)
    slot = Path("backup")
    slot.mkdir()
    copies = {"base": b"base", "local": b"local", "incoming": b"remote"}
    for key, data in copies.items():
        (slot / key).write_bytes(data)
    hashes = {key: hashlib.sha256(data).hexdigest() for key, data in copies.items()}
    record = {"path": "guide.md", "hashes": hashes}
    (slot / "clean").write_bytes(copies["base"])
    (slot / "replacement").write_bytes(copies["local"])
    captured = slot / request.param
    captured.write_bytes(b"late save")
    restore = helper["restore_file"]
    monkeypatch.setitem(restore.__globals__, "rev", lambda ref: "old")
    args = slot, record, False, "old", False, {"guide.md": 0o666}

    def interrupt():
        raise InterruptedError

    monkeypatch.setitem(restore.__globals__, "ready", interrupt)
    with pytest.raises(InterruptedError):
        restore(*args)
    assert (slot / "manual-edit").is_file()
    monkeypatch.setitem(restore.__globals__, "ready", lambda: None)
    return restore, args, captured


@pytest.mark.parametrize("occupied", [False, True])
@pytest.mark.parametrize(
    "interrupted_late_save, other",
    [
        ("original", b"new bytes"),
        ("original", b"local"),
        ("checkout", b"new bytes"),
        ("checkout", b"base"),
        ("checkout", b"remote"),
    ],
    indirect=["interrupted_late_save"],
)
def test_late_save_never_reuses_a_displaced_intent(
    helper, interrupted_late_save, occupied, other
):
    restore, args, captured = interrupted_late_save
    guide = Path("guide.md")
    if occupied:
        guide.write_bytes(b"worktree save")
    captured.write_bytes(other)
    with pytest.raises(helper["PauseError"]):
        restore(*args)
    if occupied:
        assert guide.read_bytes() == b"worktree save"
        guide.unlink()
    else:
        assert not guide.exists()
    assert captured.read_bytes() == other
    captured.write_bytes(b"late save")
    with pytest.raises(helper["PauseError"]):
        restore(*args)
    assert not guide.exists() and captured.read_bytes() == b"late save"
    assert (captured.parent / "manual-edit").read_bytes() == b"changed"


def test_late_save_keeps_invalid_marker(helper, interrupted_late_save):
    restore, args, captured = interrupted_late_save
    marker = captured.parent / "manual-edit"
    invalid = marker.read_bytes().replace(captured.name.encode(), b"bad-name", 1)
    marker.write_bytes(invalid)
    with pytest.raises(helper["PauseError"]):
        restore(*args)
    assert marker.read_bytes() == invalid
    assert not Path("guide.md").exists() and captured.read_bytes() == b"late save"


@pytest.mark.parametrize("change", ["replace", "rewrite", "identical"])
def test_late_save_rechecks_capture_after_ready(
    helper, interrupted_late_save, monkeypatch, change
):
    restore, args, captured = interrupted_late_save
    data = b"late save" if change == "identical" else b"new bytes"

    def change_during_retry():
        if change == "rewrite":
            captured.write_bytes(data)
        else:
            other = captured.parent / "other"
            other.write_bytes(data)
            other.replace(captured)

    monkeypatch.setitem(restore.__globals__, "ready", change_during_retry)
    with pytest.raises(helper["PauseError"]):
        restore(*args)
    assert not Path("guide.md").exists()
    assert captured.read_bytes() == data
    monkeypatch.setitem(restore.__globals__, "ready", lambda: None)
    with pytest.raises(helper["PauseError"]):
        restore(*args)
    assert not Path("guide.md").exists() and captured.read_bytes() == data


@pytest.mark.parametrize("stop", ["original", "checkout"])
@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize("initial", [0o600, 0o644])
def test_late_save_checks_permissions_before_retry(
    editable_files, monkeypatch, stop, initial
):
    local, _ = editable_files
    (local / "guide.md").chmod(initial)
    guide, _, _ = interrupt_overlap_swap(editable_files, monkeypatch, stop, "before")
    pending = local / ".git/robo-cleaner-pending.json"
    batch = json.loads(pending.read_bytes())["batch"]
    slot = local / ".git/robo-cleaner-backups" / batch / "0"
    captured = slot / stop
    # The editor can save a more restrictive file than the pre-sync copy.
    captured.chmod(0o600)
    recover = runpy.run_path(HELPER)["recover"]

    def interrupt(source, destination):
        assert source.absolute() == captured
        raise InterruptedError

    recover.__globals__["move"] = interrupt
    with pytest.raises(recover.__globals__["PauseError"]):
        recover()
    assert (slot / "manual-edit").is_file() and not guide.exists()
    if initial == 0o644:
        # A digest alone cannot prove the permissions of the captured edit.
        marker = slot / "manual-edit"
        intent = marker.read_bytes()
        marker.write_bytes(intent[2:])
        assert b"PAUSED" in scheduled(local)
        assert not guide.exists() and captured.read_bytes() == b"late save"
        marker.write_bytes(intent)
    captured.chmod(0o644)
    assert b"PAUSED" in scheduled(local)
    assert not guide.exists() and pending.exists()
    assert captured.read_bytes() == b"late save"
    captured.chmod(0o600)
    assert b"PAUSED" in scheduled(local)
    assert guide.read_bytes() == b"late save"
    assert guide.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("stop", ["original", "checkout"])
def test_late_save_accepts_manual_resolution(editable_files, monkeypatch, stop):
    local, _ = editable_files
    guide, mine, combined = interrupt_overlap_swap(
        editable_files, monkeypatch, stop, "both"
    )
    pending = local / ".git/robo-cleaner-pending.json"
    batch = json.loads(pending.read_bytes())["batch"]
    backup = local / ".git/robo-cleaner-backups" / batch / "0" / stop
    guide.write_bytes(b"newest save")
    assert b"PAUSED" in scheduled(local)
    assert guide.read_bytes() == b"newest save"
    target = mine if stop == "original" else combined
    guide.write_bytes(target)
    if os.name == "posix":
        guide.chmod(0o700)
        assert b"PAUSED" in scheduled(local)
        assert guide.stat().st_mode & 0o777 == 0o700
        guide.chmod(0o600)
    before = guide.stat()
    assert b"Recovered" in scheduled(local)
    assert not pending.exists() and guide.read_bytes() == target
    assert os.path.samestat(before, guide.stat())
    assert backup.read_bytes() == b"late save"


@pytest.mark.parametrize("fence", [b"```", b"~~~"])
def test_do_not_combine_adjacent_code_inside_fences(helper, tmp_path, fence):
    src = fence + b"python\na = b = 1\nprint(a)\n" + fence + b"\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "example.md",
            src,
            src.replace(b"b = 1", b"1"),
            src.replace(b"print(a)", b"print(b)"),
            tmp_path,
        )


@pytest.mark.parametrize("reverse", [False, True])
def test_end_of_line_is_not_an_independent_paragraph(helper, tmp_path, reverse):
    shorter = b"# Updated\nMemo"
    longer = b"# Updated\nMemo\nMore\n"
    left, right = (longer, shorter) if reverse else (shorter, longer)
    assert helper["combine"]("example.md", b"# Plan\n", left, right, tmp_path) == longer


def test_refused_merge_keeps_new_untracked_and_tracked_saves(
    editable_files, monkeypatch
):
    local, upstream = editable_files
    (upstream / "b.txt").write_bytes(b"initial\n")
    git(upstream, "add", "b.txt")
    git(upstream, "commit", "-qm", "Add tracked file")
    git(local, "pull", "-q", "--ff-only")
    old = git(local, "rev-parse", "HEAD")
    guide = local / "guide.md"
    original = guide.read_bytes()
    mine = original.replace(b"# Guide", b"# Mine")
    guide.write_bytes(mine)
    (upstream / "guide.md").write_bytes(original.replace(b"Old footer", b"New footer"))
    (upstream / "a.txt").write_bytes(b"")
    (upstream / "b.txt").write_bytes(b"updated\n")
    git(upstream, "add", "a.txt", "b.txt", "guide.md")
    git(upstream, "commit", "-qm", "Add empty file and change two tracked files")
    monkeypatch.chdir(local)
    module = runpy.run_path(HELPER)
    namespace = module["sync"].__globals__
    original_git = namespace["git"]
    added, tracked = local / "a.txt", local / "b.txt"
    refused = []

    def save_before_merge(*args, **kwargs):
        if args[0] != "merge":
            return original_git(*args, **kwargs)
        # The last preflight check has passed and the overlap is backed up.
        assert guide.read_bytes() == original
        added.write_bytes(b"")
        tracked.write_bytes(b"local editor save\n")
        try:
            return original_git(*args, **kwargs)
        except subprocess.CalledProcessError as exc:
            assert guide.read_bytes() == original
            refused.append(exc.returncode)
            raise

    namespace["git"] = save_before_merge
    module["run"](module["argparse"].Namespace(install=False, scheduled=True))
    assert refused and git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert guide.read_bytes() == mine
    assert tracked.read_bytes() == b"local editor save\n"
    assert added.is_file() and added.read_bytes() == b""
    # A second scheduled run must still treat both files as user edits.
    assert b"PAUSED" in scheduled(local)
    assert added.is_file() and added.read_bytes() == b""
    assert tracked.read_bytes() == b"local editor save\n"
    assert guide.read_bytes() == mine


@pytest.mark.parametrize("ignored", [False, True])
def test_rollback_respects_untracked_attributes_after_checkout(
    editable_files, monkeypatch, ignored
):
    local, upstream = editable_files
    root = upstream / ".gitattributes"
    root.write_bytes(root.read_bytes() + b"\ndocs/*.txt text eol=crlf\n")
    git(upstream, "commit", "-qam", "Check out documents with CRLF")
    git(local, "pull", "-q", "--ff-only")
    name = "docs/a.txt"
    (upstream / "docs").mkdir()
    (upstream / name).write_bytes(b"A\n")
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Add document")
    path = local / name
    rules = local / "docs/.gitattributes"
    if ignored:
        with (local / ".git/info/exclude").open("ab") as stream:
            stream.write(b"\ndocs/.gitattributes\n")

    def interrupted(new):
        path.parent.mkdir()
        data = subprocess.check_output(
            ["git", "cat-file", "--filters", f"--path={name}", f"{new}:{name}"],
            cwd=local,
        )
        assert data == b"A\r\n"
        path.write_bytes(data)

    old = interrupt_checkout(local, monkeypatch, interrupted)
    # Changing the checkout representation must not erase a subsequent LF save.
    rules.write_bytes(b"*.txt text eol=lf\n")
    path.write_bytes(b"A\n")
    if ignored:
        assert (
            git(local, "check-ignore", "docs/.gitattributes") == b"docs/.gitattributes"
        )
    assert b"PAUSED" in scheduled(local)
    assert path.is_file() and path.read_bytes() == b"A\n"
    assert rules.read_bytes() == b"*.txt text eol=lf\n"
    assert (local / ".git/robo-cleaner-pending.json").is_file()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX execute bits")
@pytest.mark.parametrize(
    "name, data", [("incoming", b"incoming\n"), ("note.md", b"new\n")]
)
@pytest.mark.parametrize("late", [False, True])
def test_rollback_keeps_executable_bit_edit(clones, monkeypatch, name, data, late):
    local, upstream = clones
    path = local / name
    assert git(upstream, "ls-tree", "HEAD", "--", name).startswith(b"100644 ")
    old = interrupt_checkout(local, monkeypatch, lambda new: path.write_bytes(data))
    assert not path.stat().st_mode & 0o100
    module = runpy.run_path(HELPER)
    options = module["argparse"].Namespace(install=False, scheduled=True)
    rename = Path.rename

    def chmod_before_capture(source, destination):
        if source.absolute() == path and destination != source:
            source.chmod(source.stat().st_mode | 0o100)
        return rename(source, destination)

    with monkeypatch.context() as patch:
        if late:
            patch.setattr(Path, "rename", chmod_before_capture)
        else:
            path.chmod(path.stat().st_mode | 0o100)
        module["run"](options)
    pending = local / ".git/robo-cleaner-pending.json"
    assert pending.is_file() and path.read_bytes() == data
    assert path.stat().st_mode & 0o100
    assert b"PAUSED" in scheduled(local)
    assert pending.is_file() and path.read_bytes() == data
    assert path.stat().st_mode & 0o100
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


def test_rollback_with_explicitly_disabled_filter(editable_files, monkeypatch):
    local, upstream = editable_files
    path = local / "photo.png"
    original = path.read_bytes()
    incoming = b"\x89PNG\r\n\x1a\n\x00incoming"
    (local / ".git/info/attributes").write_bytes(b"*.png -filter\n")
    assert git(local, "check-attr", "filter", "--", "photo.png").endswith(b": unset")
    (upstream / "photo.png").write_bytes(incoming)
    git(upstream, "commit", "-qam", "Replace PNG")
    old = interrupt_checkout(local, monkeypatch, lambda new: path.write_bytes(incoming))
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert path.read_bytes() == original
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert b"Fast-forwarded" in scheduled(local)
    assert path.read_bytes() == incoming


def test_rollback_retries_missing_path_record(clones, monkeypatch):
    local, _ = clones
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    module = runpy.run_path(HELPER)
    options = module["argparse"].Namespace(install=False, scheduled=True)
    create = module["new_file"]
    attempts = []

    def stop_before_record(path, data):
        if path.name.startswith("path") and data == b"note.md":
            assert path.parent.is_dir() and not path.exists()
            attempts.append(path)
            raise OSError("Interrupted before writing the path")
        create(path, data)

    with monkeypatch.context() as patch:
        patch.setitem(module["run"].__globals__, "new_file", stop_before_record)
        module["run"](options)
    assert len(attempts) == 1
    assert pending.is_file() and note.read_bytes() == b"new\n"
    assert b"Recovered" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not pending.exists() and note.read_bytes() == b"old\n"
    assert b"Fast-forwarded" in scheduled(local)
    assert note.read_bytes() == b"new\n"


def test_failed_partial_checkout_does_not_claim_local_saves(clones, monkeypatch):
    local, _ = clones
    monkeypatch.chdir(local)
    module = runpy.run_path(HELPER)
    old = git(local, "rev-parse", "HEAD")
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"

    def fail(new):
        note.write_bytes(b"new\n")
        raise subprocess.CalledProcessError(1, "git merge")

    monkeypatch.setitem(module["run"].__globals__, "fast_forward", fail)
    module["run"](module["argparse"].Namespace(install=False, scheduled=True))
    assert pending.exists() and note.read_bytes() == b"new\n"
    assert b"PAUSED" in scheduled(local)
    assert pending.exists() and note.read_bytes() == b"new\n"
    assert git(local, "rev-parse", "HEAD") == old
    note.write_bytes(b"old\n")
    assert b"Recovered" in scheduled(local)
    assert not pending.exists()
    assert b"Fast-forwarded" in scheduled(local)


def test_heading_added_over_a_competing_sentence(helper, tmp_path):
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "doc.md", b"Mode A\n", b"# Mode\nMode B\n", b"# Mode\nMode C\n", tmp_path
        )


def test_settings_repeated_flag_in_distinct_gaps(helper, tmp_path):
    base = b'{\n  "args": [\n    "a",\n    "b",\n    "c",\n  ],\n}\n'
    mine = base.replace(b'"a",', b'"-p", "x", "a",')
    other = base.replace(b'"c",', b'"c", "-p", "y",')
    expected = mine.replace(b'"c",', b'"c", "-p", "y",')
    assert (
        helper["combine"](".vscode/settings.json", base, mine, other, tmp_path)
        == expected
    )
    with pytest.raises(helper["PauseError"]):
        helper["validate_fields"](
            ["a", "b"], ["x", "a", "b"], ["a", "b", "x"], ["x", "a", "b"], settings=True
        )


def test_resume_failed_merge_after_main_ref_lock(editable_files):
    local, upstream = editable_files
    guide = local / "guide.md"
    guide.write_bytes(b"# Local\n\nContent\n\nOld footer\n")
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Update footer")
    old = git(local, "rev-parse", "HEAD")
    target = git(upstream, "rev-parse", "HEAD")
    pending = local / ".git/robo-cleaner-pending.json"

    # Git writes the index before trying to update the branch ref.
    lock = local / ".git/refs/heads/main.lock"
    lock.touch(exist_ok=False)
    try:
        assert b"PAUSED" in scheduled(local)
        assert pending.is_file() and git(local, "rev-parse", "HEAD") == old
        assert git(local, "write-tree") == git(upstream, "rev-parse", "HEAD^{tree}")
        assert guide.read_bytes() == (upstream / "guide.md").read_bytes()
    finally:
        lock.unlink()

    assert b"Recovered" in scheduled(local)
    assert not pending.exists() and git(local, "rev-parse", "HEAD") == target
    assert not git(local, "diff", "--cached", "--name-only")
    assert guide.read_bytes() == b"# Local\n\nContent\n\nNew footer\n"
    assert git(local, "diff", "--name-only") == b"guide.md"


@pytest.mark.parametrize("unrelated", [False, True])
def test_many_incoming_ignore_files_without_related_local_rules(clones, unrelated):
    local, upstream = clones
    private = local / "private/.gitignore"
    if unrelated:
        private.parent.mkdir()
        private.write_bytes(b"run.log\n")
    paths = [f"tasks/{i}/.gitignore" for i in range(33)]
    for name in paths:
        path = upstream / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"*.log\n!run.log\n")
    git(upstream, "add", "tasks")
    git(upstream, "commit", "-qm", "Add independent task rules")
    status = scheduled(local)
    assert b"Fast-forwarded" in status, status
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert all((local / name).read_bytes() == b"*.log\n!run.log\n" for name in paths)
    assert not git(local, "diff", "--cached", "--name-only")
    if unrelated:
        assert private.read_bytes() == b"run.log\n"
        assert git(local, "check-ignore", "private/run.log") == b"private/run.log"


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX umask and execute bits")
@pytest.mark.parametrize(
    "mask,mode,tamper",
    [
        (0o077, 0o700, False),
        (0o022, 0o700, False),
        (0o022, 0o600, False),
        (0o022, 0o700, True),
    ],
)
def test_rollback_respects_private_executable_umask(
    editable_files, monkeypatch, mask, mode, tamper
):
    local, upstream = editable_files
    name = "private.sh"
    path = local / name
    original = b"#!/bin/sh\necho original\n"
    (upstream / name).write_bytes(original)
    (upstream / name).chmod(0o700)
    git(upstream, "add", "--chmod=+x", name)
    git(upstream, "commit", "-qm", "Private executable")
    git(local, "pull", "-q", "--ff-only")
    if mode == 0o600:
        git(local, "config", "core.fileMode", "false")
    path.chmod(mode)
    git(upstream, "rm", name)
    git(upstream, "commit", "-qm", "Remove private executable")
    old = interrupt_checkout(local, monkeypatch, lambda new: path.unlink())
    if tamper:
        module = runpy.run_path(HELPER)
        recover = module["recover"]

        def stop_before_restore(src, dst):
            if dst == Path(name):
                raise InterruptedError
            module["move"](src, dst)

        monkeypatch.setitem(recover.__globals__, "move", stop_before_restore)
        with pytest.raises(module["PauseError"]):
            recover()
        (base,) = (local / ".git/robo-cleaner-backups").glob("*/undo-*/base")
        assert base.stat().st_mode & 0o777 == mode
        base.chmod(0o600)
        assert b"PAUSED" in scheduled(local)
        assert not path.exists() and (local / ".git/robo-cleaner-pending.json").exists()
        base.chmod(mode)

    # Set the mask only on the recovery worker, never on the pytest process.
    subprocess.run(
        [sys.executable, "-I", HELPER, "--scheduled"],
        cwd=local,
        check=True,
        umask=mask,
    )
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert git(local, "rev-parse", "HEAD") == old
    assert path.read_bytes() == original
    assert path.stat().st_mode & 0o777 == mode


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
def test_pause_before_deleting_execute_only_file(clones):
    local, upstream = clones
    note = local / "note.md"
    git(upstream, "update-index", "--chmod=+x", "note.md")
    git(upstream, "commit", "-qm", "Track executable")
    git(local, "pull", "-q", "--ff-only")
    old = git(local, "rev-parse", "HEAD")
    # Git can report a clean worktree without reopening the executable.
    git(local, "config", "core.trustctime", "false")
    os.utime(note, (1, 1))
    git(local, "update-index", "--refresh")
    note.chmod(0o111)
    git(upstream, "rm", "--cached", "note.md")
    git(upstream, "commit", "-qm", "Remove executable")
    status = scheduled(local)
    assert b"PAUSED" in status and b"owner read permission" in status
    assert git(local, "rev-parse", "HEAD") == old
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert not (local / ".git/robo-cleaner-backups").exists()
    assert note.stat().st_mode & 0o777 == 0o111
    note.chmod(0o511)
    assert b"Fast-forwarded" in scheduled(local)
    assert not note.exists()


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize("deleted", [True, False])
def test_rollback_keeps_private_permissions(clones, monkeypatch, deleted):
    local, upstream = clones
    note = local / "note.md"
    note.chmod(0o600)
    if deleted:
        git(upstream, "rm", "note.md")
        git(upstream, "commit", "-qm", "Remove private document")

    def checkout(new):
        if deleted:
            note.unlink()
        else:
            # Git replaces the original inode with one using the checkout umask.
            note.write_bytes(b"new\n")
            note.chmod(0o644)

    old = interrupt_checkout(local, monkeypatch, checkout)
    subprocess.run(
        [sys.executable, "-I", HELPER, "--scheduled"],
        cwd=local,
        check=True,
        umask=0o022,
    )
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert git(local, "rev-parse", "HEAD") == old
    assert note.read_bytes() == b"old\n"
    assert note.stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize(
    "checkout_mode,expected",
    [(0o644, 0o600), (0o444, 0o400), (0o400, 0o400), (0o700, None)],
)
def test_identical_overlap_permissions(clones, monkeypatch, checkout_mode, expected):
    local, _ = clones
    note = local / "note.md"
    note.write_bytes(b"new\n")
    note.chmod(0o600)

    def checkout(new):
        assert note.read_bytes() == b"old\n"
        note.write_bytes(b"new\n")
        note.chmod(checkout_mode)

    old = interrupt_checkout(local, monkeypatch, checkout)
    result = scheduled(local)
    pending = local / ".git/robo-cleaner-pending.json"
    if expected is None:
        assert b"PAUSED" in result and pending.exists()
        assert note.stat().st_mode & 0o777 == checkout_mode
    else:
        assert b"Recovered" in result and not pending.exists()
        assert note.stat().st_mode & 0o777 == expected
    assert git(local, "rev-parse", "HEAD") == old
    assert note.read_bytes() == b"new\n"


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize("late", ["chmod", "symlink", "hardlink"])
def test_identical_overlap_permission_race(helper, tmp_path, monkeypatch, late):
    monkeypatch.chdir(tmp_path)
    note, other = Path("note.md"), Path("other.md")
    for path in (note, other):
        path.write_bytes(b"new\n")
        path.chmod(0o644)
    before = note.lstat()

    def change_file():
        if late == "chmod":
            note.chmod(0o400)
        elif late == "symlink":
            note.unlink()
            note.symlink_to(other)
        else:
            os.link(note, "second.md")

    restrict = helper["restrict_checkout"]
    monkeypatch.setitem(restrict.__globals__, "ready", change_file)
    monkeypatch.setitem(restrict.__globals__, "rev", lambda ref: "old")
    with pytest.raises(helper["PauseError"]):
        restrict(note, before, b"new\n", 0o600, "old")
    assert other.stat().st_mode & 0o777 == 0o644
    assert note.stat().st_mode & 0o777 == (0o400 if late == "chmod" else 0o644)


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
def test_identical_overlap_chmod_at_last_path_check(helper, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    note = Path("note.md")
    note.write_bytes(b"new\n")
    note.chmod(0o644)
    before = note.lstat()
    original = Path.lstat
    changed = False

    def narrow_at_lookup(path):
        nonlocal changed
        result = original(path)
        if path == note and not changed:
            note.chmod(0o600)
            changed = True
        return result

    restrict = helper["restrict_checkout"]
    monkeypatch.setitem(restrict.__globals__, "ready", lambda: None)
    monkeypatch.setitem(restrict.__globals__, "rev", lambda ref: "old")
    monkeypatch.setattr(Path, "lstat", narrow_at_lookup)
    with pytest.raises(helper["PauseError"]):
        restrict(note, before, b"new\n", 0o640, "old")
    assert changed and note.stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize("mode", [0o700, 0o610, 0o1600])
def test_overlap_pauses_before_snapshot_on_unusual_mode(clones, mode):
    local, _ = clones
    git(local, "config", "core.fileMode", "true")
    old = git(local, "rev-parse", "HEAD")
    note = local / "note.md"
    # Owner execute alone is visible to Git. Other bits require a content edit.
    if mode != 0o700:
        note.write_bytes(b"new\n")
    original = note.read_bytes()
    note.chmod(mode)
    assert b"PAUSED" in scheduled(local)
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert not (local / ".git/robo-cleaner-backups").exists()
    assert note.read_bytes() == original
    assert note.stat().st_mode & 0o7777 == mode
    assert git(local, "rev-parse", "HEAD") == old


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
@pytest.mark.parametrize(
    "stage,outcome",
    [
        ("original", "merge"),
        ("original", "identical"),
        ("original", "rollback"),
        ("checkout", "merge"),
        ("checkout", "resume"),
    ],
)
def test_overlap_keeps_same_content_private_save(
    editable_files, monkeypatch, request, stage, outcome
):
    local, upstream = editable_files
    guide = local / "guide.md"
    other = b"# Guide\n\nContent\n\nNew footer\n"
    mine = other if outcome == "identical" else b"# Mine\n\nContent\n\nOld footer\n"
    guide.write_bytes(mine)
    guide.chmod(0o644)
    (upstream / "guide.md").write_bytes(other)
    git(upstream, "commit", "-qam", "Footer update")
    monkeypatch.chdir(local)
    sync = runpy.run_path(HELPER)["sync"]
    namespace = sync.__globals__
    swap = namespace["swap"]
    changed = False

    def editor_save(path, expected, proposed, archive):
        nonlocal changed
        if archive.name == stage:
            editor = path.with_suffix(".tmp")
            editor.write_bytes(path.read_bytes())
            editor.chmod(0o600)
            editor.replace(path)
            changed = True
            if outcome == "resume":
                path.rename(archive)
                raise InterruptedError
        swap(path, expected, proposed, archive)

    def stop(new):
        raise InterruptedError

    namespace["swap"] = editor_save
    previous = os.umask(0o022)
    request.addfinalizer(lambda: os.umask(previous))
    if outcome == "rollback":
        namespace["fast_forward"] = stop
        with pytest.raises(InterruptedError):
            sync(False, True)
    elif outcome == "resume":
        with pytest.raises(namespace["PauseError"]):
            sync(False, True)
        assert not guide.exists()
        assert b"Recovered" in scheduled(local)
    else:
        sync(False, True)
    assert changed and not (local / ".git/robo-cleaner-pending.json").exists()
    assert guide.stat().st_mode & 0o777 == 0o600
    merged = mine.replace(b"Old footer", b"New footer")
    assert guide.read_bytes() == (mine if outcome == "rollback" else merged)


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX file permissions")
def test_private_overlap_permissions(editable_files, monkeypatch):
    local, upstream = editable_files
    guide = local / "guide.md"
    mine = b"# Local\n\nContent\n\nOld footer\n"
    guide.write_bytes(mine)
    guide.chmod(0o600)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Footer update")
    old = interrupt_checkout(local, monkeypatch, lambda new: None)
    assert guide.stat().st_mode & 0o777 == 0o600

    for _ in range(2):
        subprocess.run(
            [sys.executable, "-I", HELPER, "--scheduled"],
            cwd=local,
            check=True,
            umask=0o022,
        )
        assert guide.stat().st_mode & 0o777 == 0o600
        if git(local, "rev-parse", "HEAD") == old:
            assert guide.read_bytes() == mine
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert guide.read_bytes() == mine.replace(b"Old footer", b"New footer")
    for saved in (local / ".git/robo-cleaner-backups").glob("*/0/local"):
        assert saved.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize(
    "code, reason",
    [
        (32, b"Another program has note.md open."),
        (5, b"No permission to replace note.md."),
    ],
)
def test_late_rollback_rename_reports_the_cause(clones, monkeypatch, code, reason):
    local, _ = clones
    note = local / "note.md"
    pending = local / ".git/robo-cleaner-pending.json"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    module = runpy.run_path(HELPER)
    rename = Path.rename
    refused = []

    def deny_capture(path, target):
        # The self-rename preflight succeeded. Only the capture is blocked.
        if path.absolute() == note and target != path:
            refused.append(target)
            error = PermissionError()
            error.winerror = code
            raise error
        return rename(path, target)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "rename", deny_capture)
        module["run"](module["argparse"].Namespace(install=False, scheduled=True))
    log = (local / ".git/robo-cleaner-sync.log").read_bytes().splitlines()[-1]
    assert refused and b"PAUSED" in log and reason in log
    assert git(local, "rev-parse", "HEAD") == old
    assert pending.is_file() and note.read_bytes() == b"new\n"
    assert b"Recovered" in scheduled(local)
    assert not pending.exists() and note.read_bytes() == b"old\n"


@pytest.mark.parametrize("indent", [b"    ", b"\t"])
def test_indented_code_is_not_a_closing_fence(helper, tmp_path, indent):
    src = b'~~~python\ns = """\n' + indent + b'~~~\n"""\na = b = 1\nprint(a)\n~~~\n'
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "doc.md",
            src,
            src.replace(b"b = 1", b"1"),
            src.replace(b"print(a)", b"print(b)"),
            tmp_path,
        )


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX execute bits")
@pytest.mark.parametrize("execute", [0o010, 0o001])
def test_rollback_keeps_other_execute_bits(clones, monkeypatch, execute):
    local, _ = clones
    note = local / "note.md"
    old = interrupt_checkout(local, monkeypatch, lambda new: note.write_bytes(b"new\n"))
    note.chmod(note.stat().st_mode | execute)
    assert b"PAUSED" in scheduled(local)
    assert note.read_bytes() == b"new\n" and note.stat().st_mode & execute
    assert git(local, "rev-parse", "HEAD") == old


@pytest.mark.parametrize(
    "opening,closing",
    [
        (b"<pre>", b"</pre>"),
        (b'<PRE class="py"><code>', b"</code></PRE>"),
        (b"<script\n  type='text/plain'>", b"</script>"),
        (b"<textarea>", b"</textarea>"),
        # Fences inside HTML comments do not enclose the intervening code.
        (
            b"<div>\n\\<!--\n~~~\n-->\n</div>\n\n<pre>",
            b"</pre>\n\n<!--\n~~~\n-->",
        ),
        # A comment example inside indented code cannot hide a real fence.
        (b"    <!--\n~~~\n-->\n~~~\n\n<pre>", b"</pre>\n\n<!--\n~~~\n-->"),
    ],
)
def test_literal_html_stops_manual_conflict_resolution(
    helper, tmp_path, opening, closing
):
    base = b"\n".join((opening, b"import math", b"value = 2", closing, b""))
    with pytest.raises(helper["PauseError"], match="literal HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"import math", b"import statistics"),
            base.replace(b"value = 2", b"value = math.pi"),
            tmp_path,
        )


@pytest.mark.parametrize("delimiter", [b"`", b"``", b"````"])
def test_multiline_code_span_is_not_adjacent_prose(helper, tmp_path, delimiter):
    base = b"Example " + delimiter + b"lambda x, y=0:\nx" + delimiter + b"\n"
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b", y=0", b""),
            base.replace(b"\nx", b"\nx+y"),
            tmp_path,
        )


@pytest.mark.parametrize("prefix", [b"# Heading `", b"## Heading `", b"Prior `"])
def test_unmatched_tick_before_multiline_code(helper, tmp_path, prefix):
    base = prefix + b"\nExample `call\nlambda x, y=0:\nx\nend`\n"
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b", y=0", b""),
            base.replace(b"\nx\n", b"\nx+y\n"),
            tmp_path,
        )


@pytest.mark.parametrize("literal", [b'[ref](url "`")', b'<span title="`">'])
def test_link_or_html_tick_cannot_mask_a_code_span(helper, tmp_path, literal):
    base = b"See " + literal + b" `call\nlambda x, y=0:\nx\nend` " + literal + b"\n"
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b", y=0", b""),
            base.replace(b"\nx\n", b"\nx+y\n"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix",
    [b'[ref](url "`")', b'[ref](url\n"`")', b'<span title="`">'],
)
def test_literal_tick_cannot_hide_an_html_comment(helper, tmp_path, prefix):
    base = b"See " + prefix + b" <!-- `\nFirst line\nSecond line\n-->\n"
    with pytest.raises(helper["PauseError"], match="HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix,label",
    [
        (b"[Action]", b"Set"),
        (b"", b"Set"),
        (b"![Action]", b"Set"),
        (b'[ref](url "`") [go]', b"Set`"),
        (b"Text <!-- note\nend --> [go]", b"Set"),
        (b"Read [guide](url[). [go]", b"Set"),
        (b"Use <em title=[>guide</em>. [go]", b"Set"),
        (b'Use <em title="start\n[\nend">guide</em>. [go]', b"Set"),
        (b'Read [g](url "start\n[\nend"). [go]', b"Set"),
    ],
)
def test_multiline_reference_label_is_not_prose(helper, tmp_path, prefix, label):
    # Both edits resolve independently. Their combination has no definition.
    base = b"\n".join(
        (
            prefix + b"[" + label + b"\nlow\nspeed\nmode]\n",
            b"[" + label + b" low speed mode]: /original",
            b"[" + label + b" high speed mode]: /local",
            b"[" + label + b" low torque mode]: /remote",
            b"",
        )
    )
    with pytest.raises(helper["PauseError"], match="reference"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"\nlow\n", b"\nhigh\n"),
            base.replace(b"\nspeed\n", b"\ntorque\n"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "base",
    [
        b'[Set\nlow\nspeed\nmode`]: /guide "title`"\n',
        b"[Set \\]\nlow\nspeed\nmode]: /guide\n",
        b'[Set\nlow\nspeed\nmode <!--]: /guide "-->"\n',
    ],
)
def test_multiline_reference_definition_is_not_prose(helper, tmp_path, base):
    with pytest.raises(helper["PauseError"], match="reference"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"low", b"high"),
            base.replace(b"speed", b"torque"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "base",
    [
        b"$$\nf(x,y)=\nx\n$$\n",
        b"  $$\t\nf(x,y)=\nx\n  $$\t\n",
        b"<em>Formula</em>\n$$\nf(x,y)=\nx\n$$\n",
        b'<div class="sample">\n$$\n</div>\n\n$$\nf(x,y)=\nx\n$$\n',
        b"$$\n<div>\n$$\n</div>\n\nf(x,y)=\nx\n$$\n",
        b"<hr>\n<!-- note\n\nend -->\n# Formula\n$$\nf(x,y)=\nx\n$$\n",
        b"<x + y>\n$$\nf(x,y)=\nx\n$$\n",
        b"</x invalid>\n$$\nf(x,y)=\nx\n$$\n",
        b"$$\n- x\n$$\n\n$$\nf(x,y)=\nx\n$$\n",
        b"1. $$\n   y\n   $$\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Example `start\n$$\nend`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Read [guide](url), example `start\n$$\nend`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Read <em>guide</em>, example `start\n$$\nend`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Read [guide](url_(path)), example `start\n$$\nend`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Example `first\nend` and `second\n$$\nend`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Example `first\nend` and `second`\n$$\nf(x,y)=\nx\n$$\n",
        b'[go](url "`")\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b'[go](url\n"`")\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b'Use <span title="`">x</span>\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b"Read <!-- ` -->\n$$\nf`x\n\nf(x,y)=\nx\n$$\n",
        b'Read [guide](url "start\n$$\nend")\n\n$$\nf(x,y)=\nx\n$$\n',
        b'Use <em title="start\n$$\nend">guide</em>\n\n$$\nf(x,y)=\nx\n$$\n',
        b'Read [guide](url "unclosed\n$$\nf(x,y)=\nx\n$$\n',
        b"See [guide](unfinished\n$$\nx)\nf(x,y)=\nx\n$$\n",
        b"- Item\n\n  <div>example</div>\n# Formula\n$$\nf(x,y)=\nx\n$$\n",
        b"1. Item\n\n   <div>example</div>\n$$\nf(x,y)=\nx\n$$\n",
        b'[ref]:\n/guide "`"\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b'[ref]:\n/guide\n"`"\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b"# Example `\n$$\nf`x\n\nf(x,y)=\nx\n$$\n",
        b"## Example [go](url\n$$\nf`x\n\nf(x,y)=\nx\n$$\n",
        b'[one]: /first\n[two]: /next "`"\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b'[ref\nname]: /guide "`"\n$$\nf`x\n\nf(x,y)=\nx\n$$\n',
        b"[guide]: /help\n\nRead [guide]: `a\n$$\nb`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Read [guide](\n$$\n).\n\n$$\nf(x,y)=\nx\n$$\n",
        b"[guide]:\n$$\n\n$$\nf(x,y)=\nx\n$$\n",
        b"Read [guide](\n$$\nx)\nf(x,y)=\nx\n$$\n",
        b"Read [guide](\n$$\nf(x,y)=\nx\n$$\n",
        b"Read <https://example.org/it's>. Example `a\n$$\nb`\n\n$$\nf(x,y)=\nx\n$$\n",
        b"$$\n\n$$$\nf(x,y)=\nx\n$$\n",
    ],
)
def test_display_math_is_not_prose(helper, tmp_path, base):
    with pytest.raises(helper["PauseError"], match="math"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"f(x,y)", b"f(x)"),
            base.replace(b"\nx\n", b"\nx+y\n"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix",
    [
        b"[Action][Set\nmode]\n\n[Set mode]: /guide\n\n",
        b"Read [a](url) and [b](url).\n",
        b"Open \\[ for an example.\n",
        b"---\nprice: |\n  $$\n---\n",
        b"~~~\n$$\n~~~\n",
        b"<!--\n$$\n-->\n",
        b'<!DOCTYPE html PUBLIC "start\n$$\nend" "about:legacy-compat">\n\n',
        b"<![CDATA[\na > b\n$$\n]]>\n\n",
        b'<x data-id="a > b" lang=en>\n$$\n</x>\n\n',
        b"~~~\n<pre>\n~~~\n\n",
        b"<div>\n$$\n</div>\n\n",
        b"$$\nf(x)=\nx\n$$\n\n",
        b"$$\n- x\n$$\n\n",
        b"- $$\n  x\n  $$\n\n",
        b"Example `start\n$$\nend`\n\n",
        b"[guide]: /help\n\nRead [guide]: `a\n$$\nb`\n\n",
        b"Read this\n[guide]: `start\n$$\nend`\n\n",
        b"[word] and [guide]: `start\n$$\nend`\n\n",
        b"Read [guide](\n$$\n).\n\n",
        b"Read ![guide]( \n  $$ \n  ).\n\n",
        b'Read [guide](\n$$\n "a title"\n).\n\n',
        b"Read [guide](\n$$\n (a title)).\n\n",
        b"[guide]:\n$$\n\n",
        b'[guide]:\n$$\n "a title"\n\n',
        b"Read <https://example.org/it's>. Example `start\n$$\nend`\n\n",
        b"Read <https://example.org/it's>.\nExample ``start\n$$\nend``\n\n",
        b"Read <mailto:it's@example.org>. Example `start\n$$\nend`\n\n",
        b"Read [guide](url), example `start\n$$\nend`\n\n",
        b'Read [guide](url "start\n$$\nend")\n\n',
        b"Read [guide](url 'start\n$$\nend')\n\n",
        b"Read [guide](url (start\n$$\nend))\n\n",
        b'Use <em title="start\n$$\nend">guide</em>\n\n',
        b'<em title="start\n$$\nend">guide</em>\n\n',
        b'[guide]: /url "start\n$$\nend"\n\n',
        b"Read <em>guide</em>, example `start\n$$\nend`\n\n",
        b"Read [guide](url_(path)), example `start\n$$\nend`\n\n",
        b"Read [guide](url_(a(b)c)).\nExample `start\n$$\nend`\n\n",
        b'Read [guide](url\n"title ) `"), example `start\n$$\nend`\n\n',
        b'Use <em title="a > `">x</em>.\nExample `start\n$$\nend`\n\n',
        b"Read <!-- ` --> example `start\n$$\nend`\n\n",
        b"Read [guide](it's_here). Example `start\n$$\nend`\n\n",
        b'[guide]: url "`"\nRead [guide]. Example `start\n$$\nend`\n\n',
        b"Read [guide](url).\nExample ``start\n$$\nend``\n\n",
        b"Example `first\nend` and `second\n$$\nend`\n\n",
        b"Read [guide](url). ``first\nend`` and `second\n$$\nend`\n\n",
        b"Example `one\nend` and `two` then ``three\n$$\nend``\n\n",
        b"<em>Formula</em>\nWrite \\<!-- to start.\n\n",
        b"Text <!-- note\nend --> Write \\<!-- to start.\n\n",
        b"Write \\<!-- to start.\n\n",
        b"Write " + b"\\" * 3 + b"<!-- to start.\n\n",
    ],
)
def test_markdown_examples_leave_separate_prose_editable(helper, tmp_path, prefix):
    base = prefix + b"First line\nSecond line\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == prefix + b"One line\nTwo line\n"


def test_markup_and_backticks_on_separate_lines_stay_ambiguous(helper, tmp_path):
    base = (
        b'Use <em title="`">x</em>.\nExample `[`.\n'
        b"First line\nSecond line ends with ].\n"
    )
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "before,after",
    [
        (b'Use <em title="start\n[\nend">guide</em>.\n', b" ends with ].\n"),
        (b'Read [g](url "start\n[\nend").\n', b" ends with ].\n"),
        (b'[g]: url "start\n[\nend"\n', b" ends with ].\n"),
        (b'Read [g](url\n"start [\nend").\n', b" ends with ].\n"),
        (b"Use <em\ntitle=[\nlang=en>x</em>.\n", b" ends with ].\n"),
        (b"Read [guide](url[).\n", b" ends with ].\n"),
        (b"Read [guide](url_(path)[).\n", b" ends with ].\n"),
        (b'Read [guide](url[ "title").\n', b" ends with ].\n"),
        (b"Read ![guide](\nurl[).\n", b" ends with ].\n"),
        (b"Read [guide](url[\n).\n", b" ends with ].\n"),
        (b"Use <em title=[>guide</em>.\n", b" ends with ].\n"),
        (b"Use <em title=[\nlang=en>guide</em>.\n", b" ends with ].\n"),
        (b"Read <https://example.org/[>.\n", b" ends with ].\n"),
        (b"[guide]: url[\n", b" ends with ].\n"),
        (b"[guide]:\nurl[\n", b" ends with ].\n"),
        (b"Read [guide](url), type `[`.\n", b" ends with ].\n"),
        (b"Use <em>guide</em> then ``[``.\n", b" ends with ].\n"),
        (b'Read [guide](url "`"), type `[`.\n', b" ends with ].\n"),
        (b'Use <em title="`">x</em>. Example `[`.\n', b" ends with ].\n"),
        (b'Read [guide](url "type [").\n', b" ends with ].\n"),
        (b'Use <em title="[">x</em>.\n', b" ends with ].\n"),
        (b"Intro <!-- [ -->\n", b"\nEnd <!-- ] -->\n"),
        (b"Use [\n", b"\nEnd <!-- ]: -->\n"),
        (b"Read this\n[\n", b"\nEnd <!-- ]: -->\n"),
        (b"Use [\n", b"\n<div>]</div>\n"),
        (b"<div>[</div>\n", b"\n<div>]</div>\n"),
        (b"# Heading [\n", b"\n]\n"),
        (b"", b"\n\n~~~\n<pre>\n~~~\n\n<!--\n~~~\n-->\n"),
    ],
)
def test_literal_examples_outside_prose_do_not_block_edits(
    helper, tmp_path, before, after
):
    base = before + b"First line\nSecond line" + after
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == before + b"One line\nTwo line" + after


@pytest.mark.parametrize(
    "before,after",
    [
        (b"<div>\nText \\<!--", b"-->\n</div>"),
        (b"$$\n~~~txt\n$$", b"~~~"),
        (b"$$\n<!--\n$$", b"-->"),
    ],
)
def test_math_and_escapes_do_not_hide_literals(helper, tmp_path, before, after):
    base = before + b"\nFirst line\nSecond line\n" + after + b"\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize("prefix", [b"\\" * 2, b"\\" * 4, b"\\<!-- then "])
def test_unescaped_comment_opener_still_protects_edits(helper, tmp_path, prefix):
    base = b"Text " + prefix + b"<!--\nFirst line\nSecond line\n-->\n"
    with pytest.raises(helper["PauseError"], match="HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize("underline", [b"===", b"---", b"  -\t", b"   == "])
def test_multiline_setext_heading_is_not_prose(helper, tmp_path, underline):
    base = b"Allow\nvisitors\n" + underline
    with pytest.raises(helper["PauseError"], match="heading"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"Allow", b"Deny"),
            base.replace(b"visitors", b"staff"),
            tmp_path,
        )


@pytest.mark.parametrize("rule", [b"***", b" _ _ _ ", b"  - - -", b"---", b"==="])
def test_markdown_break_starts_a_new_paragraph(helper, tmp_path, rule):
    base = b"Unclosed `tick\n" + rule + b"\nFirst line\nSecond line\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result.endswith(b"\nOne line\nTwo line\n")


@pytest.mark.parametrize(
    "nested",
    [
        b"- ~~~\n  ~~~\n",
        b"1. ~~~example\n   ~~~\n",
        b"> - ~~~\n  ~~~\n",
        b"- item\n    ~~~\n  ~~~\n",
        b"- ```\n  ```\n",
    ],
)
def test_nested_fence_cannot_hide_following_block(helper, tmp_path, nested):
    fence = b"```" if b"```" in nested else b"~~~"
    base = nested + b"\n" + fence + b"\nx = 1\ny = x\n" + fence + b"\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"x = 1", b"z = 1"),
            base.replace(b"y = x", b"y = x + 1"),
            tmp_path,
        )


@pytest.mark.parametrize("comparison", [b"1 < 2", b"a <= b", b"0 < n < 5"])
def test_comparisons_do_not_start_html(helper, tmp_path, comparison):
    base = comparison + b"\nFirst `a`\nSecond `b`\n"
    assert (
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )
        == comparison + b"\nOne `a`\nTwo `b`\n"
    )


@pytest.mark.parametrize("start,end", [(b"2.", b"3."), (b"2)", b"3)"), (b"+", b"*")])
def test_non_interrupting_list_marker_inside_code(helper, tmp_path, start, end):
    first = start + (b" +" if len(start) > 1 else b"")
    last = end + (b" )" if len(end) > 1 else b"")
    base = b"Example `(\n" + first + b"\nvalue +\nint(1) +\n" + last + b"\nend`\n"
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"value +", b"value /"),
            base.replace(b"int(1)", b"int(0)"),
            tmp_path,
        )


@pytest.mark.parametrize("example", [b"`<!--`", b"``<?``", b"`<![CDATA[`"])
def test_inline_example_does_not_start_an_html_block(helper, tmp_path, example):
    prefix = b"Write " + example + b" to start.\n\n"
    base = prefix + b"First line\nSecond line\n"
    assert (
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )
        == prefix + b"One line\nTwo line\n"
    )


@pytest.mark.parametrize(
    "prefix",
    [
        b"<!-- one ` -->\n",
        b"Previous `example\n   <!-- one ` -->\n",
        b"Previous `example\n<!-- one `\nmore -->\n",
        b"Previous `example\n<?example ` ?>\n",
        b"Previous `example\n<![CDATA[`]]>\n",
    ],
)
def test_html_block_ends_the_paragraph(helper, tmp_path, prefix):
    base = prefix + b"First line\nSecond line\n"
    assert (
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )
        == prefix + b"One line\nTwo line\n"
    )


def test_inline_comment_cannot_hide_a_multiline_span(helper, tmp_path):
    base = b"Example `here <!-- text -->\nFirst line\nSecond line\nend`\n"
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "opening,closing", [(b"<!--", b"-->"), (b"<?", b"?>"), (b"<![CDATA[", b"]]>")]
)
def test_second_html_literal_on_closing_line_is_protected(
    helper, tmp_path, opening, closing
):
    base = (
        b"Text <!-- first\nend --> <!-- closed --> "
        + opening
        + b"\nFirst line\nSecond line\n"
        + closing
        + b"\n"
    )
    with pytest.raises(helper["PauseError"], match="HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


@pytest.mark.parametrize("fence", [b"```", b"~~~"])
@pytest.mark.parametrize("before", [True, False])
def test_fenced_generic_is_not_literal_html(helper, tmp_path, fence, before):
    code = fence + b"java\nList<Code> values;\n" + fence + b"\n"
    prose = b"First line\nSecond line\n"
    base = code + prose if before else prose + code
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == base.replace(b"First", b"One").replace(b"Second", b"Two")


def test_code_tags_outside_a_fence_still_pause(helper, tmp_path):
    base = b"```java\nList<Code> a;\n```\n<code>\nFirst line\nSecond line\n</code>\n"
    with pytest.raises(helper["PauseError"], match="HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"First", b"One"),
            base.replace(b"Second", b"Two"),
            tmp_path,
        )


def test_comment_fence_cannot_hide_real_code_block(helper, tmp_path):
    base = b"<!--\n~~~\n-->\n\n~~~\nrate = 1\nprint(0)\n~~~\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"rate = 1", b"speed = 1"),
            base.replace(b"print(0)", b"print(rate)"),
            tmp_path,
        )


def test_later_indented_fence_does_not_block_prose(helper, tmp_path):
    base = b"First line\nSecond line\n\n    ~~~\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == b"One line\nTwo line\n\n    ~~~\n"


@pytest.mark.parametrize("marker", [b"1.", b"1)", b"8.", b"-", b"*", b"+"])
def test_list_continuation_is_not_independent_prose(helper, tmp_path, marker):
    base = marker + b" Prepare\nUse low speed\nNear people\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"low", b"full"),
            base.replace(b"people", b"children"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "intro",
    [
        b"1. Prepare\n\n   Safety rules",
        b"- Prepare\n\n  Safety rules",
        b"1) Prepare\n\n\n\tSafety rules",
        b"1. Prepare\n   - Item\n\n   Safety rules",
        b"1. Prepare\n\n   # Heading\n\n   Safety rules",
        b"1. Prepare\n\n   <!-- note -->\n\n   Safety rules",
        b"> 1. Prepare",
        b">1) Prepare",
        b"  > > - Prepare",
        b"Intro\n> 1. Prepare\n>\n>    Safety rules",
        b"> 1. Prepare\n> Read this",
        b"> 1. Prepare\n> ===",
        b"> 1. Prepare\n>\n>     Still in the item",
        b"> Text\n>     # Still text",
        b"> #Not a heading",
        b"> # Heading\n8. Prepare",
        b"> - #Not a heading",
        b"> - ####### Not a heading",
        b"> -# Heading",
        b"> 1234567890. # Heading",
        b"> Text\n> 8. # Still text",
        b"> Text\n> 8. Text\n> 9. # Still text",
        b"> - Read\n>   8. # Still text",
        b"> - > Read\n>   > 8. # Still text",
        b"> 1. Read\n>        # Still text",
        b"> 1. Prepare\n>    8. # Still text",
        b"> Text\n>     - # Still text",
        b"> - > 2) Keep reading",
        b"> - # Heading\n8. Prepare",
    ],
)
def test_indented_second_paragraph_keeps_list_continuation(helper, tmp_path, intro):
    base = intro + b"\nUse low speed\nNear people\n"
    with pytest.raises(helper["PauseError"], match="List continuation"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"low", b"full"),
            base.replace(b"people", b"children"),
            tmp_path,
        )


@pytest.mark.parametrize("intro", [b"> 1. Prepare", b"1. Prepare", b"> - Prepare"])
@pytest.mark.parametrize("underline", [b"=", b"===", b"--"])
def test_underline_in_lazy_continuation_does_not_end_item(
    helper, tmp_path, intro, underline
):
    base = intro + b"\n" + underline + b"\nUse low speed\nNear people\n"
    with pytest.raises(helper["PauseError"], match="List continuation"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"low", b"full"),
            base.replace(b"people", b"children"),
            tmp_path,
        )


def test_numbered_list_clean_git_merge_does_not_need_fallback(helper, tmp_path):
    base = b"1. One\n2. Two\n3. Three\n4. Four\n5. Five\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"One", b"First"),
        base.replace(b"Five", b"Last"),
        tmp_path,
    )
    assert result == base.replace(b"One", b"First").replace(b"Five", b"Last")


@pytest.mark.parametrize(
    "intro",
    [b"    sample", b"\tsample", b"Part\n\n  \tsample\n    more", b"# H\n    sample"],
)
def test_numbered_list_after_indented_code(helper, tmp_path, intro):
    base = intro + b"\n8. Prepare\nUse low speed\nNear people\n"
    with pytest.raises(helper["PauseError"], match="List continuation"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"low", b"full"),
            base.replace(b"people", b"children"),
            tmp_path,
        )


@pytest.mark.parametrize("prose", [b"Previous line", b"Previous line\n    sample"])
def test_noninitial_number_cannot_interrupt_prose(helper, tmp_path, prose):
    base = prose + b"\n2. literal number\nFirst line\nSecond line\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == base.replace(b"First", b"One").replace(b"Second", b"Two")


@pytest.mark.parametrize("intro", [b"1. Prepare", b"> 1. Prepare", b"> plain quote"])
def test_list_continuation_ends_before_separate_paragraph(helper, tmp_path, intro):
    base = intro + b"\nRead the instructions\n\nFirst line\nSecond line\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == base.replace(b"First", b"One").replace(b"Second", b"Two")


@pytest.mark.parametrize(
    "intro",
    [
        b"> # Heading",
        b"> - # Heading",
        b">    +    ## Heading",
        b"> *\t### Heading",
        b"> 123456789) # Heading",
        b"Intro\n> 8. ## Heading",
        b"> Text\n> 01. # Heading",
        b"> 1. Read\n> 2. # Heading",
        b"> 7. Read\n> 8. # Heading",
        b"> - Read\n>     # Heading",
        b"> 1. Read\n>     - # Heading",
        b"> - + 2) ## Heading",
        b"  > > - > # Heading",
        b"> -     sample",
        b"> - ---",
        b"> * * *",
        b"  > >## Nested `",
        b"> Text\n> ***",
        b"> Text\n>",
        b"> <!-- note ` -->",
        b">     sample",
    ],
)
def test_complete_quoted_block_does_not_absorb_prose(helper, tmp_path, intro):
    base = intro + b"\nFirst line\nSecond line\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"First", b"One"),
        base.replace(b"Second", b"Two"),
        tmp_path,
    )
    assert result == intro + b"\nOne line\nTwo line\n"


@pytest.mark.parametrize(
    "heading",
    [
        b"Visitors\n===\n",
        b"Visitors\nand staff\n---\n",
        b"  # Visitors\n\n",
        b"# Visitors\n## Rules\n",
    ],
)
def test_bullet_must_stay_in_the_same_section(helper, tmp_path, heading):
    base = heading + b"- Ask staff\n- Wait for reply\n"
    local = base.replace(b"Ask staff", b"Grant access")
    remote = base.replace(b"Visitors", b"Strangers").replace(
        b"Wait for reply", b"Check ID"
    )
    with pytest.raises(helper["PauseError"], match="List context"):
        helper["combine"]("AGENTS.md", base, local, remote, tmp_path)


def test_bullet_allows_unchanged_setext_section(helper, tmp_path):
    base = b"Old intro\n\nVisitors\nand staff\n===\n- Ask staff\n- Wait for reply\n"
    local = base.replace(b"Ask staff", b"Grant access")
    remote = base.replace(b"Old intro", b"New intro").replace(
        b"Wait for reply", b"Check ID"
    )
    result = helper["combine"]("AGENTS.md", base, local, remote, tmp_path)
    assert result == remote.replace(b"Ask staff", b"Grant access")


def test_list_link_does_not_join_separate_inline_code_items(helper, tmp_path):
    base = b"- [Docs](guide.md)\n- Run `one`\n- Run `two`\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"`one`", b"`first`"),
        base.replace(b"`two`", b"`second`"),
        tmp_path,
    )
    assert result == b"- [Docs](guide.md)\n- Run `first`\n- Run `second`\n"


@pytest.mark.parametrize("delimiter", [b".", b")"])
@pytest.mark.parametrize("reverse", [False, True])
def test_numbered_list_link_allows_separate_code_items(
    helper, tmp_path, delimiter, reverse
):
    base = b"1. [Docs](guide.md)\n2. Run `one`\n3. Run `two`\n"
    base = base.replace(b". ", delimiter + b" ")
    local = base.replace(b"`one`", b"`first`")
    remote = base.replace(b"`two`", b"`second`")
    if reverse:
        local, remote = remote, local
    result = helper["combine"]("AGENTS.md", base, local, remote, tmp_path)
    assert result == base.replace(b"`one`", b"`first`").replace(b"`two`", b"`second`")


@pytest.mark.parametrize("marker", [b"4.", b"2)"])
def test_numbered_list_marker_changes_pause(helper, tmp_path, marker):
    base = b"1. [Docs](guide.md)\n2. Run `one`\n3. Run `two`\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"2. Run", marker + b" Read"),
            base.replace(b"`two`", b"`second`"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix",
    [b"", b"1. Heading\n\n1. Heading\n", b"1) Heading\n", b"1.     Heading\n"],
)
def test_numbered_list_needs_a_unique_anchor(helper, tmp_path, prefix):
    base = prefix + b"2. Run one\n3. Run two\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"one", b"first"),
            base.replace(b"two", b"second"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix, suffix",
    [
        (b"8. Prepare\n", b""),
        (b"1. Prepare\n", b""),
        (b"", b"8. Save\n"),
        (b"", b"4. Save\n1. Restart\n"),
        (b"", b"4) Save\n"),
        (b"", b"\n## Other\n1. Check"),
    ],
)
def test_numbered_list_requires_a_continuous_run(helper, tmp_path, prefix, suffix):
    base = prefix + b"1. Check\n2. Start\n3. Finish\n" + suffix
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"Start", b"Begin"),
            base.replace(b"Finish", b"End"),
            tmp_path,
        )


@pytest.mark.parametrize("boundary", [b"\n", b"## Steps\n"])
def test_numbered_list_checks_the_whole_local_run(helper, tmp_path, boundary):
    prefix = b"8. Prepare\n" + boundary + b"1. Check\n2. Verify\n"
    suffix = b"5. Save\n" + boundary + b"1. Restart\n"
    base = prefix + b"3. Start\n4. Finish\n" + suffix
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"Start", b"Begin"),
        base.replace(b"Finish", b"End"),
        tmp_path,
    )
    assert result == prefix + b"3. Begin\n4. End\n" + suffix


def test_unmatched_run_does_not_hide_multiline_code(helper):
    with pytest.raises(helper["PauseError"], match="code span"):
        helper["guard_code_spans"]([b"First ``", b"Example `a", b"b`"], {1, 2})


def test_ordinary_single_line_code_spans_allow_prose(helper, tmp_path):
    base = b"Using `x`\nNext ``a ` b``\n"
    result = helper["combine"](
        "AGENTS.md",
        base,
        base.replace(b"Using", b"See"),
        base.replace(b"Next", b"Read"),
        tmp_path,
    )
    assert result == b"See `x`\nRead ``a ` b``\n"


def test_literal_html_also_protects_list_items(helper, tmp_path):
    base = b"<pre>\n- first\n- second\n</pre>\n"
    with pytest.raises(helper["PauseError"], match="HTML"):
        helper["combine"](
            "AGENTS.md",
            base,
            base.replace(b"first", b"one"),
            base.replace(b"second", b"two"),
            tmp_path,
        )


def test_markdown_does_not_merge_yaml_as_plain_text(helper, tmp_path):
    base = b"---\nleft: A\nright: B\n---\n# Post\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "article.md",
            base,
            base.replace(b"left:", b"title:"),
            base.replace(b"right:", b"title:"),
            tmp_path,
        )


@pytest.mark.parametrize(
    "prefix", [b"---\n```python\n...\n", b"---\n   ~~~\n---\n", b"+++\n```\n+++\n"]
)
def test_ambiguous_header_cannot_hide_code_or_list(helper, tmp_path, prefix):
    base = prefix + b"a = b = 1\nprint(a)\n```\n"
    with pytest.raises(helper["PauseError"], match="Ambiguous Markdown header"):
        helper["combine"](
            "article.md",
            base,
            base.replace(b"b = 1", b"1"),
            base.replace(b"print(a)", b"print(b)"),
            tmp_path,
        )
    items = prefix + b"# Rules\n- first\n- last\n```\n"
    scratch = tmp_path / "items"
    scratch.mkdir()
    with pytest.raises(helper["PauseError"], match="Ambiguous Markdown header"):
        helper["combine"](
            "AGENTS.md",
            items,
            items.replace(b"first", b"one"),
            items.replace(b"last", b"two"),
            scratch,
        )


@pytest.mark.parametrize("suffix", [b"", b"\n", b" \t\n\n"])
def test_repeated_sentence_in_separate_sections(helper, tmp_path, suffix):
    base = "# A\n대기\n\n# B\n대기\n".encode()
    mine = base.replace("대기".encode(), "완료".encode(), 1)
    other = "# A\n대기\n\n# B\n취소\n".encode() + suffix
    merged = helper["combine"]("article.md", base, mine, other, tmp_path)
    assert merged == "# A\n완료\n\n# B\n취소\n".encode() + suffix


@pytest.mark.parametrize(
    "prefix",
    [
        b"```inline```\n\n",
        b"---\nexample: |\n  ```\n---\n",
        b'+++\nexample = """\n```\n"""\n+++\n',
    ],
)
def test_backticks_outside_blocks_cannot_hide_the_next_fence(helper, tmp_path, prefix):
    base = prefix + b"```\na = b = 1\nprint(a)\n```\n"
    with pytest.raises(helper["PauseError"]):
        helper["combine"](
            "article.md",
            base,
            base.replace(b"b = 1", b"1"),
            base.replace(b"print(a)", b"print(b)"),
            tmp_path,
        )


@pytest.mark.parametrize("explicit", [True, False])
def test_rollback_respects_global_attributes(clones, monkeypatch, explicit):
    local, upstream = clones
    git(local, "config", "core.autocrlf", "false")
    git(upstream, "rm", "-q", ".gitattributes")
    git(upstream, "commit", "-qm", "Use global rules")
    git(local, "pull", "-q", "--ff-only")
    if explicit:
        rules = local.parent / "my attributes"
        git(local, "config", "core.attributesFile", rules.as_posix())
    else:
        config = local.parent / "config"
        monkeypatch.setenv("XDG_CONFIG_HOME", config.as_posix())
        rules = config / "git/attributes"
        rules.parent.mkdir(parents=True)
    rules.write_bytes(b"*.txt text eol=crlf\n")
    name = "new.txt"
    (upstream / name).write_bytes(b"A\n")
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Add document")
    path = local / name

    def checkout_bytes():
        return subprocess.check_output(
            ["git", "cat-file", "--filters", f"--path={name}", f"origin/main:{name}"],
            cwd=local,
        )

    def interrupted(new):
        path.write_bytes(checkout_bytes())
        assert path.read_bytes() == b"A\r\n"

    old = interrupt_checkout(local, monkeypatch, interrupted)
    rules.write_bytes(b"*.txt text eol=lf\n")
    path.write_bytes(b"A\n")
    assert checkout_bytes() == path.read_bytes()
    assert b"Checkout settings changed" in scheduled(local)
    assert path.read_bytes() == b"A\n"
    assert (local / ".git/robo-cleaner-pending.json").is_file()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


def test_stop_before_overlapping_ident_expansion(editable_files):
    local, upstream = editable_files
    (local / ".git/info/attributes").write_bytes(b"guide.md ident\n")
    guide = local / "guide.md"
    mine = guide.read_bytes().replace(b"Content", b"Local edit")
    guide.write_bytes(mine)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\n$Id$\n")
    git(upstream, "commit", "-qam", "Add an expanded ID")
    old = git(local, "rev-parse", "HEAD")
    assert b"PAUSED" in scheduled(local)
    assert guide.read_bytes() == mine
    assert git(local, "rev-parse", "HEAD") == old
    assert not (local / ".git/robo-cleaner-pending.json").exists()


@pytest.mark.parametrize("source", ["relative", "absolute", "xdg"])
def test_stop_before_updating_tracked_global_attributes(
    editable_files, monkeypatch, source
):
    local, upstream = editable_files
    if source == "xdg":
        name = "config/git/attributes"
        monkeypatch.setenv("XDG_CONFIG_HOME", (local / "config").as_posix())
    else:
        name = "rules"
        (upstream / name).write_bytes(b"# old\n")
        git(upstream, "add", name)
        git(upstream, "commit", "-qm", "Track checkout rules")
        git(local, "pull", "-q", "--ff-only")
        path = name if source == "relative" else (local / name).as_posix()
        git(local, "config", "core.attributesFile", path)
    assert_attributes_change_pauses(local, upstream, name)


def assert_attributes_change_pauses(local, upstream, name):
    old = git(local, "rev-parse", "HEAD")
    mine = b"# Local\n\nContent\n\nOld footer\n"
    (local / "guide.md").write_bytes(mine)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    (upstream / name).parent.mkdir(parents=True, exist_ok=True)
    (upstream / name).write_bytes(b"# new\n")
    git(upstream, "add", name, "guide.md")
    git(upstream, "commit", "-qm", "Change checkout rules and guide")
    assert b"Incoming change to Git attributes" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert (local / "guide.md").read_bytes() == mine
    assert not (local / ".git/robo-cleaner-pending.json").exists()
    assert not (local / ".git/robo-cleaner-backups").exists()


@pytest.mark.parametrize(
    "configured, added",
    [
        ("RULES", "rules"),
        ("Config/Rules", "config/rules"),
        ("Config/Rules", "config"),
        ("Rules", "rules/child"),
        ("RÉSUMÉ", "re\u0301sume\u0301"),
        ("\u1fb4", "\u03b1\u0345\u0301"),
        ("absolute", "rules"),
    ],
)
def test_stop_before_adding_an_attributes_alias(editable_files, configured, added):
    local, upstream = editable_files
    if configured == "absolute":
        configured = (local.with_name(local.name.upper()) / "RULES").as_posix()
    git(local, "config", "core.attributesFile", configured)
    assert_attributes_change_pauses(local, upstream, added)


def test_similar_attributes_prefix_is_not_an_alias(clones):
    local, upstream = clones
    git(local, "config", "core.attributesFile", "RULES")
    (upstream / "rules-extra").write_bytes(b"# unrelated\n")
    git(upstream, "add", "rules-extra")
    git(upstream, "commit", "-qm", "Add an unrelated file")
    assert b"Fast-forwarded" in scheduled(local)


@pytest.mark.skipif(os.name != "posix", reason="Case-sensitive path comparison")
@pytest.mark.parametrize("alias", ["NOTE.md", "alias.md"])
def test_checkout_rejects_an_alias_of_the_attributes_file(
    clones, monkeypatch, helper, alias
):
    local, _ = clones
    monkeypatch.chdir(local)
    git(local, "fetch", "origin")
    git(local, "config", "core.attributesFile", alias)
    Path("note.md").rename(alias)
    # Include an alias that cannot be detected by folding the spelling.
    fspath = Path.__fspath__

    def lookup(path):
        return alias if path == Path("note.md") else fspath(path)

    monkeypatch.setattr(Path, "__fspath__", lookup)
    assert Path(alias).samefile(Path("note.md"))
    with pytest.raises(helper["PauseError"], match="Incoming change to Git attributes"):
        helper["snapshot"]("HEAD", "origin/main", {})
    assert not helper["STORE"].exists()
    assert not helper["JOURNAL"].exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX parent traversal")
@pytest.mark.parametrize("remove", [False, True])
@pytest.mark.parametrize("via", ["direct", "directory", "file"])
def test_checkout_preserves_attribute_path_prefix(clones, remove, via):
    local, upstream = clones
    child = upstream / "foo/child"
    if remove:
        child.parent.mkdir()
        child.write_bytes(b"keep\n")
        git(upstream, "add", "foo/child")
        git(upstream, "commit", "-qm", "Create pre-existing folder")
        git(local, "pull", "-q", "--ff-only")
        git(upstream, "rm", "-q", "foo/child")
    else:
        child.parent.mkdir()
        child.write_bytes(b"new\n")
        git(upstream, "add", "foo/child")
    git(upstream, "commit", "-qm", "Change folder existence")
    if via == "direct":
        (local / "rules").write_bytes(b"*.txt ident\n")
        rules = Path("foo/../rules")
    else:
        shared = local.parent / "cfg"
        shared.mkdir()
        (shared / "attributes").write_bytes(b"*.txt ident\n")
        current = local.parent / "current"
        current.symlink_to(local / "foo/../../cfg", target_is_directory=True)
        rules = current / "attributes"
        if via == "file":
            rules = local.parent / "user-attributes"
            rules.symlink_to("current/attributes")
    git(local, "config", "core.attributesFile", rules.as_posix())
    old = git(local, "rev-parse", "HEAD")
    expected = b": set" if remove else b": unspecified"
    assert git(local, "check-attr", "ident", "--", "a.txt").endswith(expected)
    assert b"Incoming change to Git attributes" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert (local / "foo").exists() == remove
    assert git(local, "check-attr", "ident", "--", "a.txt").endswith(expected)
    assert not (local / ".git/robo-cleaner-backups").exists()
    assert not (local / ".git/robo-cleaner-pending.json").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX parent traversal")
def test_attribute_alias_uses_git_spelling_for_deleted_children(clones):
    local, upstream = clones
    (upstream / "Docs").mkdir()
    (upstream / "Docs/child").write_bytes(b"old\n")
    git(upstream, "add", "Docs/child")
    git(upstream, "commit", "-qm", "Create a traversal directory")
    git(local, "pull", "-q", "--ff-only")
    # Make the configured spelling traversable even on a case-sensitive host.
    (local / "DOCS").mkdir(exist_ok=True)
    (local / "rules").write_bytes(b"*.txt ident\n")
    git(local, "config", "core.attributesFile", "DOCS/../rules")
    git(upstream, "rm", "-q", "Docs/child")
    git(upstream, "commit", "-qm", "Remove the last tracked child")
    assert b"Incoming change to Git attributes" in scheduled(local)
    assert (local / "Docs/child").read_bytes() == b"old\n"


@pytest.mark.skipif(os.name != "posix", reason="POSIX parent traversal")
@pytest.mark.parametrize("change", ["modify", "add", "remove"])
def test_stable_attribute_path_prefix_allows_child_edits(clones, change):
    local, upstream = clones
    child = upstream / "foo/child"
    child.parent.mkdir()
    child.write_bytes(b"old\n")
    sibling = upstream / "foo/sibling"
    if change == "remove":
        sibling.write_bytes(b"old\n")
    git(upstream, "add", "foo")
    git(upstream, "commit", "-qm", "Create attribute path prefix")
    git(local, "pull", "-q", "--ff-only")
    (local / "rules").write_bytes(b"*.txt ident\n")
    git(local, "config", "core.attributesFile", "foo/../rules")
    if change == "modify":
        child.write_bytes(b"new\n")
    elif change == "add":
        sibling.write_bytes(b"new\n")
    else:
        sibling.unlink()
    git(upstream, "add", "foo")
    git(upstream, "commit", "-qm", "Edit files inside existing prefix")
    assert git(local, "check-attr", "ident", "--", "a.txt").endswith(b": set")
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    assert git(local, "check-attr", "ident", "--", "a.txt").endswith(b": set")


@pytest.mark.skipif(os.name != "posix", reason="Needs symlink support")
@pytest.mark.parametrize("source", ["explicit", "xdg"])
def test_external_global_attributes_link_tracks_target(
    clones, monkeypatch, helper, source
):
    local, upstream = clones
    monkeypatch.chdir(local)
    shared = local.parent / "shared"
    shared.mkdir()
    first, second = shared / "first", shared / "second"
    first.write_bytes(b"*.txt ident\n")
    second.write_bytes(first.read_bytes())
    link = local.parent / "git/attributes"
    link.parent.mkdir()
    link.symlink_to("../shared/first")
    if source == "xdg":
        monkeypatch.setenv("XDG_CONFIG_HOME", local.parent.as_posix())
    else:
        git(local, "config", "core.attributesFile", link.as_posix())
    assert git(local, "check-attr", "ident", "--", "a.txt").endswith(b": set")
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")
    before = helper["checkout_config"]()
    link.unlink()
    link.symlink_to(second)
    after = helper["checkout_config"]()
    assert after != before
    second.write_bytes(b"# changed\n")
    assert helper["checkout_config"]() != after


@pytest.mark.skipif(os.name != "posix", reason="Needs symlink support")
@pytest.mark.parametrize(
    "case", ["internal", "in_repo", "missing", "chain", "traverse"]
)
def test_global_attributes_link_requires_external_file(clones, case):
    local, _ = clones
    link = (local if case == "in_repo" else local.parent) / "attributes"
    target = local.parent / "rules"
    if case == "internal":
        target = local / "other.md"
    elif case == "chain":
        shared = local.parent / "shared"
        shared.write_bytes(b"# shared\n")
        target.symlink_to(shared)
    elif case != "missing":
        target.write_bytes(b"# external\n")
        if case == "traverse":
            target = local / "scripts/../../rules"
    link.symlink_to(target)
    git(local, "config", "core.attributesFile", link.as_posix())
    old = git(local, "rev-parse", "HEAD")
    assert b"PAUSED" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert not (local / ".git/robo-cleaner-pending.json").exists()


def test_checkout_detects_empty_global_attributes(clones, monkeypatch, helper):
    local, _ = clones
    monkeypatch.chdir(local)
    rules = local.parent / "empty"
    git(local, "config", "core.attributesFile", rules.as_posix())
    missing = helper["checkout_config"]()
    rules.touch()
    assert helper["checkout_config"]() != missing
    rules.unlink()
    assert helper["checkout_config"]() == missing


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink traversal")
@pytest.mark.parametrize("source", ["explicit", "xdg", "home"])
def test_checkout_uses_configured_path_before_normalization(
    clones, monkeypatch, helper, source
):
    local, _ = clones
    monkeypatch.chdir(local)
    folder = local.parent / "actual"
    (folder / "nested").mkdir(parents=True)
    link = local.parent / "link"
    link.symlink_to(folder / "nested", target_is_directory=True)
    if source == "explicit":
        git(local, "config", "core.attributesFile", str(link / "../rules"))
        rules = folder / "rules"
    elif source == "xdg":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(link / ".."))
        rules = folder / "git/attributes"
    else:
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        monkeypatch.setenv("HOME", str(link / ".."))
        rules = folder / ".config/git/attributes"
    missing = helper["checkout_config"]()
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_bytes(b"*.txt ident\n")
    assert git(local, "check-attr", "ident", "--", "example.txt").endswith(b": set")
    assert helper["checkout_config"]() != missing


def test_unsupported_git_stops_before_creating_backups(tmp_path, monkeypatch, helper):
    monkeypatch.chdir(tmp_path)
    snapshot = helper["snapshot"]

    def old_git(*args):
        if args[0] == "var":
            raise subprocess.CalledProcessError(129, args)
        return b""

    monkeypatch.setitem(snapshot.__globals__, "git", old_git)
    Path(".git").mkdir()
    with pytest.raises(helper["PauseError"], match=r"Git 2\.42"):
        snapshot("old", "new", {})
    assert not helper["STORE"].exists()
    assert not helper["JOURNAL"].exists()


def test_rollback_respects_core_eol_change_after_checkout(editable_files, monkeypatch):
    local, upstream = editable_files
    git(local, "config", "core.autocrlf", "false")
    git(local, "config", "core.eol", "crlf")
    rules = upstream / ".gitattributes"
    rules.write_bytes(rules.read_bytes() + b"\n*.txt text !eol\n")
    git(upstream, "commit", "-qam", "Use core.eol for text files")
    git(local, "pull", "-q", "--ff-only")
    name = "docs/a.txt"
    (upstream / "docs").mkdir()
    (upstream / name).write_bytes(b"A\n")
    git(upstream, "add", name)
    git(upstream, "commit", "-qm", "Add document")
    path = local / name

    def checkout_bytes():
        return subprocess.check_output(
            ["git", "cat-file", "--filters", f"--path={name}", f"origin/main:{name}"],
            cwd=local,
        )

    def interrupted(new):
        path.parent.mkdir()
        path.write_bytes(checkout_bytes())
        assert path.read_bytes() == b"A\r\n"

    old = interrupt_checkout(local, monkeypatch, interrupted)
    # Only Git configuration changed. The editor's LF save now looks like Git output.
    git(local, "config", "core.eol", "lf")
    path.write_bytes(b"A\n")
    assert checkout_bytes() == path.read_bytes()
    assert b"PAUSED" in scheduled(local)
    assert path.is_file() and path.read_bytes() == b"A\n"
    assert (local / ".git/robo-cleaner-pending.json").is_file()
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")


@pytest.mark.parametrize("partial", [False, True])
def test_merge_terminated_by_signal_rolls_back_complete_files(
    clones, monkeypatch, partial
):
    import signal

    local, upstream = clones
    monkeypatch.chdir(local)
    module = runpy.run_path(HELPER)
    original_git = module["git"]
    old = git(local, "rev-parse", "HEAD")
    note, incoming = local / "note.md", local / "incoming"
    pending = local / ".git/robo-cleaner-pending.json"
    started = []

    def terminate_merge(*args, **kwargs):
        if args[0] != "merge":
            return original_git(*args, **kwargs)
        # Simulate a signal after checkout, before index commit.
        started.append(args[-1])
        note.write_bytes(b"new\n")
        incoming.write_bytes(b"inc" if partial else b"incoming\n")
        raise subprocess.CalledProcessError(-signal.SIGTERM, args)

    monkeypatch.setitem(module["run"].__globals__, "git", terminate_merge)
    module["run"](module["argparse"].Namespace(install=False, scheduled=True))
    assert started == [git(upstream, "rev-parse", "HEAD").decode()]
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert note.read_bytes() == b"old\n"
    if partial:
        assert pending.is_file() and incoming.read_bytes() == b"inc"
        incoming.unlink()  # The user has dealt with the incomplete file.
        assert b"Recovered" in scheduled(local)
    assert not pending.exists() and not incoming.exists()
    assert b"Fast-forwarded" in scheduled(local)
    assert note.read_bytes() == b"new\n" and incoming.read_bytes() == b"incoming\n"


def test_unsigned_merge_refusals_do_not_accumulate_backups(clones):
    local, upstream = clones
    old = git(local, "rev-parse", "HEAD")
    target = git(upstream, "rev-parse", "HEAD")
    backups = local / ".git/robo-cleaner-backups"
    git(local, "config", "merge.verifySignatures", "true")
    for attempt in range(3):
        assert b"PAUSED" in scheduled(local)
        assert git(local, "rev-parse", "HEAD") == old
        assert git(local, "rev-parse", "origin/main") == target
        assert not git(local, "status", "--porcelain")
        assert git(local, "config", "merge.verifySignatures") == b"true"
        count = sum(path.is_dir() for path in backups.glob("*"))
        if attempt == 0:
            first = count
        else:
            assert count <= first
    # Restore the disposable clone's original policy and verify the next update.
    git(local, "config", "--unset", "merge.verifySignatures")
    assert b"Fast-forwarded" in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == target


@pytest.mark.parametrize("trust", [None, "fully", "undefined"])
def test_overlap_checks_the_merge_trust_threshold(helper, monkeypatch, trust):
    # Model a valid signature from a key with undefined trust. No keyring needed.
    checked = []
    commands = helper["advance"].__globals__

    def observe(*args):
        if args[0] == "config":
            if args[-1] == "merge.verifySignatures":
                return b"true\n"
            if args[-1] == "branch.main.mergeOptions":
                return b"\n"
            assert args[-1] == "gpg.minTrustLevel"
            level = trust or args[args.index("--default") + 1]
            return level.encode() + b"\n"
        assert args[-2:] == ("verify-commit", "tip")
        checked.append(args)
        if args[:2] in (
            ("-c", "gpg.minTrustLevel=marginal"),
            ("-c", "gpg.minTrustLevel=fully"),
        ):
            raise subprocess.CalledProcessError(1, args)

    def prepare(*args):
        raise helper["PauseError"]("Reached preparation")

    monkeypatch.setitem(commands, "git", observe)
    monkeypatch.setitem(commands, "prepare", prepare)
    reason = "Reached preparation" if trust == "undefined" else "Cannot verify"
    with pytest.raises(helper["PauseError"], match=reason):
        helper["advance"]("old", "tip", {"note.md"}, True)
    assert len(checked) == 1


def test_unsigned_merge_preserves_edits_without_repeated_backup(editable_files):
    local, upstream = editable_files
    git(local, "config", "merge.verifySignatures", "true")
    edit = local / ".gitignore"
    mine = b"cache/\nprivate/\n"
    edit.write_bytes(mine)
    (upstream / ".gitignore").write_bytes(b"cache/\nother/\n")
    git(upstream, "commit", "-qam", "Change rules")
    old = git(local, "rev-parse", "HEAD")
    for _ in range(2):
        assert b"PAUSED" in scheduled(local)
        assert git(local, "rev-parse", "HEAD") == old
        assert edit.read_bytes() == mine
        assert not list((local / ".git/robo-cleaner-backups").glob("*"))
    git(local, "config", "--unset", "merge.verifySignatures")
    assert b"Fast-forwarded" in scheduled(local)
    assert edit.read_bytes() == b"cache/\nother/\nprivate/\n"


@pytest.mark.parametrize(
    "policy,options,allow",
    [
        ("true", "--no-verify-signatures", True),
        ("false", "--verify-signatures", False),
        ("false", '--no-verify-signatures "--verify-signatures"', False),
        ("true", "--verify-signatures --no-verify-signatures", True),
        ("true", "-m '--no-verify-signatures'", False),
        ("true", "--no-verify-signatures -qm '--verify-signatures'", True),
        ("false", "--verify-signatures -vnm '--no-verify-signatures'", False),
        ("true", "-qmm --no-verify-signatures", True),
        ("false", "--verify-sig", False),
        ("true", "--no-verify-s", True),
        ("true", "--no-verify-sig --mes '--verify-sig'", True),
        ("false", "--verify", True),
        ("true", "--no-verify", False),
        ("false", r'"--verify\-signatures"', False),
        ("true", r'"--no-verify\-signatures"', True),
        ("false", r'--ver"ify\-sig"', False),
        ("false", r"""-qm '--no-verify\-signatures' --verify-sig""", False),
    ],
)
def test_overlap_follows_branch_signature_options(
    editable_files, policy, options, allow
):
    local, upstream = editable_files
    git(local, "config", "merge.verifySignatures", policy)
    git(local, "config", "branch.main.mergeOptions", options)
    old = git(local, "rev-parse", "HEAD")
    mine = b"cache/\nprivate/\n"
    (local / ".gitignore").write_bytes(mine)
    (upstream / ".gitignore").write_bytes(b"cache/\nother/\n")
    git(upstream, "commit", "-qam", "Add a rule")
    if allow:
        assert b"Fast-forwarded" in scheduled(local)
        assert (local / ".gitignore").read_bytes() == b"cache/\nother/\nprivate/\n"
    else:
        assert b"PAUSED" in scheduled(local)
        assert git(local, "rev-parse", "HEAD") == old
        assert (local / ".gitignore").read_bytes() == mine
        assert not (local / ".git/robo-cleaner-backups").exists()
    assert git(local, "config", "branch.main.mergeOptions") == options.encode()


def test_named_unset_filter_pauses_before_overlapping_edit(editable_files):
    local, upstream = editable_files
    # Both "-filter" and "filter=unset" are reported as "unset" by check-attr.
    with (upstream / ".gitattributes").open("ab") as attrs:
        attrs.write(b"\nguide.md filter=unset\n")
    git(upstream, "commit", "-qam", "Set guide checkout filter")
    git(local, "pull", "--ff-only")
    git(local, "config", "--local", "filter.unset.smudge", "sed s/Content/Filtered/")
    assert git(local, "check-attr", "filter", "--", "guide.md").endswith(b": unset")
    assert b"Filtered" in git(
        local, "cat-file", "--filters", "--path=guide.md", "HEAD:guide.md"
    )

    old = git(local, "rev-parse", "HEAD")
    guide = local / "guide.md"
    mine = b"# Local\n\nContent\n\nOld footer\n"
    guide.write_bytes(mine)
    (upstream / "guide.md").write_bytes(b"# Guide\n\nContent\n\nNew footer\n")
    git(upstream, "commit", "-qam", "Update footer")

    assert b"PAUSED" in scheduled(local)
    assert guide.read_bytes() == mine
    assert git(local, "rev-parse", "HEAD") == old
    assert not git(local, "diff", "--cached", "--name-only")
    assert not (local / ".git/robo-cleaner-pending.json").exists()


def test_parent_removal_cannot_enable_an_existing_nested_exception(clones):
    local, upstream = clones
    (upstream / "out").mkdir()
    (upstream / ".gitignore").write_bytes(b"*.log\nout/\n")
    (upstream / "out/.gitignore").write_bytes(b"!run.log\n")
    git(upstream, "add", "-f", ".gitignore", "out/.gitignore")
    git(upstream, "commit", "-qm", "Ignore output directory and logs")
    git(local, "pull", "-q", "--ff-only")
    old = git(local, "rev-parse", "HEAD")
    nested = local / "out/.gitignore"
    nested.write_bytes(b"!run.log\ncache/\n")
    (local / "out/run.log").write_bytes(b"hidden\n")
    assert git(local, "check-ignore", "out/run.log") == b"out/run.log"
    (upstream / ".gitignore").write_bytes(b"*.log\n")
    git(upstream, "commit", "-qam", "Track output directory")
    assert b"Competing ignore rules." in scheduled(local)
    assert git(local, "rev-parse", "HEAD") == old
    assert git(local, "check-ignore", "out/run.log") == b"out/run.log"
    assert nested.read_bytes() == b"!run.log\ncache/\n"


def test_different_markdown_moves_do_not_duplicate_one_rule(helper, tmp_path):
    base = b"# Pending\nrule\n\n# Allow\na\nb\nc\n\n# Deny\nd\ne\nf\n"
    removed = base.replace(b"rule\n", b"")
    local = removed.replace(b"# Allow\n", b"# Allow\nrule\n")
    remote = removed.replace(b"# Deny\n", b"# Deny\nrule\n")
    with pytest.raises(helper["PauseError"], match="Duplicated Markdown line"):
        helper["combine"]("policy.md", base, local, remote, tmp_path)


@pytest.mark.parametrize("pairs", [1, 2])
def test_agents_prose_uses_the_normal_markdown_merge(helper, tmp_path, pairs):
    base = b"# Start\nfirst\nsecond\n"
    if pairs == 2:
        base += b"\n# Other\nalpha\nbeta\ngamma\ndelta\n\n# End\nthird\nfourth\n"
    local = base.replace(b"first", b"one").replace(b"third", b"three")
    remote = base.replace(b"second", b"two").replace(b"fourth", b"four")
    expected = local.replace(b"second", b"two").replace(b"fourth", b"four")
    assert helper["combine"]("AGENTS.md", base, local, remote, tmp_path) == expected
