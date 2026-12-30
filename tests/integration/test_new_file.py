"""Files that are never replaced: scripts/new_file.py."""

import os
from pathlib import Path

import pytest

from robo_cleaner.config import ROOT


@pytest.fixture
def new_file(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import new_file

    return new_file


def test_a_new_file_is_complete_and_brings_nothing_else(new_file, tmp_path):
    path = tmp_path / "a/b/record.json"
    assert not new_file.is_taken(path)
    new_file.save(path, b"whole")
    assert new_file.is_taken(path) and path.read_bytes() == b"whole"
    assert list(path.parent.iterdir()) == [path]


def test_whatever_is_there_stays(new_file, tmp_path):
    """A folder and a link are there as well, also one to a file that is gone."""
    (tmp_path / "folder").mkdir()
    (tmp_path / "notes").write_bytes(b"mine")
    names = ["folder", "notes"]
    try:
        (tmp_path / "link").symlink_to(tmp_path / "gone")
        names.append("link")
    except OSError as refused:  # Windows allows it only to a developer
        if getattr(refused, "winerror", None) != 1314:
            raise
    before = sorted(tmp_path.iterdir())
    for name in names:
        assert new_file.is_taken(tmp_path / name)
        with pytest.raises(OSError, match=name):
            new_file.save(tmp_path / name, b"new")
    assert sorted(tmp_path.iterdir()) == before
    assert (tmp_path / "notes").read_bytes() == b"mine"


def test_a_file_that_comes_in_the_last_moment_stays(new_file, tmp_path, monkeypatch):
    path = tmp_path / "record.json"
    name = "rename" if os.name == "nt" else "link"
    give = getattr(os, name)

    def late(ready, place):
        Path(place).write_bytes(b"mine")
        give(ready, place)

    monkeypatch.setattr(os, name, late)
    with pytest.raises(FileExistsError):
        new_file.save(path, b"new")
    assert path.read_bytes() == b"mine" and list(tmp_path.iterdir()) == [path]


def test_a_disk_without_second_names_is_no_problem(new_file, tmp_path, monkeypatch):
    """Some memory sticks and servers have none. A calculation of 20 minutes must not
    be lost there."""

    def refuse(*_):
        raise PermissionError("Operation not permitted")

    monkeypatch.setattr(os, "rename" if os.name == "nt" else "link", refuse)
    path = tmp_path / "record.json"
    new_file.save(path, b"whole")
    assert path.read_bytes() == b"whole" and list(tmp_path.iterdir()) == [path]
    with pytest.raises(FileExistsError):
        new_file.save(path, b"another")
    assert path.read_bytes() == b"whole"


def test_nothing_is_left_when_the_disk_is_full(new_file, tmp_path, monkeypatch):
    write = Path.write_bytes

    def fill(path, data):
        write(path, data[:1])
        raise OSError("no space left")

    monkeypatch.setattr(Path, "write_bytes", fill)
    with pytest.raises(OSError, match="no space left"):
        new_file.save(tmp_path / "record.json", b"new")
    assert not list(tmp_path.iterdir())
