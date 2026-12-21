"""Test the stable Scene path without downloading a model."""

from pathlib import Path

import pytest


@pytest.fixture
def fetch_model(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import fetch_model

    return fetch_model


def test_link_tracks_model_version(tmp_path, fetch_model):
    old = tmp_path / "robotstudio_so101-old"
    new = tmp_path / "robotstudio_so101-new"
    for folder in (old, new):
        (folder / "assets").mkdir(parents=True)
        (folder / "so101.xml").touch()

    link = fetch_model.link_model(old)
    assert link == tmp_path / "robotstudio_so101"
    assert (link / "so101.xml").samefile(old / "so101.xml")
    assert fetch_model.link_model(old) == link
    assert fetch_model.link_model(new) == link
    assert (link / "assets").samefile(new / "assets")
    assert (old / "so101.xml").is_file()


def test_link_preserves_existing_directory(tmp_path, fetch_model):
    existing = tmp_path / "robotstudio_so101"
    existing.mkdir()
    model = tmp_path / "robotstudio_so101-new"
    model.mkdir()
    with pytest.raises(FileExistsError):
        fetch_model.link_model(model)
    assert existing.resolve() == existing
