"""The page to print, and photographs of one's own desk before anything moves."""

import os
import re
import sys
from dataclasses import replace
from functools import cache
from importlib import import_module
from types import SimpleNamespace

import cv2
import mujoco as mj
import numpy as np
import pytest

from robo_cleaner.config import ROOT
from robo_cleaner.perception import mark

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(ROOT / "scripts")
    bin_layout, bins, plain_desk, see = map(
        import_module, ("bin_layout", "multi_bin", "plain_desk", "see_desk")
    )

needs_camera = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
NUMBER = r"-?\d+(?:\.\d+)?"
STORED = ROOT / "static/desk_mark.pdf"


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)


def call(monkeypatch, *words):
    monkeypatch.setattr(sys, "argv", ["see_desk.py", *map(str, words)])
    return see.main()


# --- The page ---


def squares():
    """The black squares on the stored page: x, y and side, in mm."""
    text = STORED.read_bytes().decode("latin-1")
    found = re.findall(rf"^({NUMBER}) ({NUMBER}) ({NUMBER}) \3 re$", text, re.MULTILINE)
    return np.array(found, dtype=float)


def test_the_stored_page_is_the_one_that_the_tool_writes(monkeypatch, tmp_path, capsys):
    new = tmp_path / "somewhere/page.pdf"
    assert call(monkeypatch, "--print", new) == 0
    assert "Wrote" in capsys.readouterr().out
    assert new.read_bytes() == STORED.read_bytes()


def test_the_page_is_a4_and_has_no_colour():
    """D03: one page, not larger than A4, for a printer with black ink only."""
    text = STORED.read_bytes().decode("latin-1")
    assert text.count("/Type /Page ") == 1
    box = [float(n) for n in re.search(r"/MediaBox \[(.*?)\]", text)[1].split()]
    assert np.allclose(box, [0, 0, 210 * 72 / 25.4, 297 * 72 / 25.4], atol=0.01)
    show = re.sub(r"\(.*?\)", "", text.split("stream\n")[1].split("endstream")[0])
    # Two operators set a colour and both set black. Words and numbers are left out
    names = set(re.findall(r"(?<=\s)[A-Za-z]+\*?(?=\s)", show))
    assert not names & {"rg", "RG", "k", "K", "sc", "SC", "scn", "SCN", "cs", "CS"}
    assert re.findall(rf"({NUMBER}) [gG]\b", show) == ["0", "0"]
    assert "/Image" not in text and "/Shading" not in text


def test_nothing_is_drawn_where_a_printer_cannot_print():
    x, y, side = squares().T
    assert x.min() > 10 and (x + side).max() < 200
    assert y.min() > 10 and (y + side).max() < 287
    paper = 1000 * mark.MARK["side_m"] * mark.MARK["paper"]
    assert paper <= see.PAPER  # the robot looks at the white around the black square
    assert see.MIDDLE[0] - see.PAPER / 2 > 10


def test_the_printed_mark_is_the_one_that_the_robot_knows():
    """In its size, and with the side that the arrow tells towards the robot."""
    scale = 10  # pixels for every mm
    page = np.full((297 * scale, 210 * scale, 3), 255, np.uint8)
    for x, y, side in squares():
        left, right = round(x * scale), round((x + side) * scale)
        low, high = round((297 - y - side) * scale), round((297 - y) * scale)
        page[low:high, left:right] = 0
    corners = (mark.find(page) + 0.5) / scale * (1, -1) + (0, 297)
    # The robot looks along x and has its left on the side of y, as the page has them
    seen = (corners - see.MIDDLE) / 1000
    assert np.allclose(seen, mark.corners_at((0, 0, 0))[:, :2], atol=1e-4)
    tip, _, _, edge = re.search(
        rf"^({NUMBER}) ({NUMBER}) m ({NUMBER}) {NUMBER} l \3 {NUMBER} l h f$",
        STORED.read_bytes().decode("latin-1"),
        re.MULTILINE,
    ).group(1, 2, 2, 3)
    assert float(tip) < float(edge) < see.MIDDLE[0] - 60


# --- The photographs ---


@cache
def scene(seed, arm):
    """A tower and three bins, drawn as the phone of the settings sees them."""
    layout = bin_layout.draw(seed)
    layout = replace(layout, stored={6: layout.bins[6]})
    desk = plain_desk.PlainDesk()
    model = bins.build("apriltag", bins.BIN_IDS, True, False, (6,), plain=desk)
    plain_desk.hang_phone(model)
    bin_layout.arrange(model, layout)
    if arm:
        plain_desk.by_eye(model, layout, seed)
    else:
        model.geom_rgba[
            model.body_rootid[model.geom_bodyid] == model.body("base").id, 3
        ] = 0
    data = bins.start(model)
    with mj.Renderer(model, *desk.size) as renderer:
        renderer.update_scene(data, camera="top")
        return plain_desk.as_photo(renderer.render()), layout


def save(path, photo, quality=92):
    path.parent.mkdir(parents=True, exist_ok=True)
    how = [cv2.IMWRITE_JPEG_QUALITY, quality]
    data = cv2.imencode(".jpg", cv2.cvtColor(photo, cv2.COLOR_RGB2BGR), how)[1]
    path.write_bytes(data.tobytes())
    return path


def rows(text):
    """The lines of the box and of the bins: x and y in mm, and the state of a bin."""
    found = re.findall(
        r"^  (box|bin \d) +x +(\S+)  y +(\S+)  turned +\S+(.*)$", text, re.MULTILINE
    )
    return {name: (float(x), float(y), state.strip()) for name, x, y, state in found}


def compare(text, layout):
    """The numbers of the tool with the true places. The bins come from the left."""
    told = rows(text)
    assert list(told) == ["box", "bin 1", "bin 2", "bin 3"]
    true = [layout.tower, *(layout.bins[number] for number in (7, 8, 6))]
    for one, place in zip(told.values(), true, strict=True):
        assert np.hypot(*(np.array(one[:2]) - np.multiply(place[:2], 1000))) < 3
    states = [state for _, _, state in told.values()]
    assert states[1:3] == ["empty", "empty"]
    assert states[3].startswith("not used: ")


@needs_camera
def test_a_photograph_with_the_arm_tells_every_place(monkeypatch, tmp_path, capsys):
    """Nobody has measured where the phone hangs and where the sheet lies."""
    photo, layout = scene(1100, True)
    path = save(tmp_path / "내 책상/사진 1.jpg", photo)
    assert call(monkeypatch, path, "--arm", "--boxes", 2) == 0
    text = capsys.readouterr().out
    compare(text, layout)
    assert "told, not measured" not in text
    drawn = cv2.imdecode(
        np.fromfile(tmp_path / "results/see_desk/사진 1.png", np.uint8),
        cv2.IMREAD_COLOR,
    )
    assert drawn.shape == photo.shape
    pink = (cv2.cvtColor(drawn, cv2.COLOR_BGR2RGB) == see.PINK).all(axis=2)
    assert pink.sum() > 1000


@needs_camera
def test_before_there_is_a_robot_the_sheet_is_the_measure(
    monkeypatch, tmp_path, capsys
):
    photo, layout = scene(1100, False)
    assert call(monkeypatch, save(tmp_path / "a.jpg", photo), "--boxes", 2) == 0
    text = capsys.readouterr().out
    assert "x  365  y    0  turned    0  (told, not measured)" in text
    compare(text, layout)


@needs_camera
def test_a_photograph_that_does_not_tell_enough_does_not_end_the_others(
    monkeypatch, tmp_path, capsys
):
    photo, layout = scene(1100, False)
    no_mark = save(tmp_path / "1.jpg", np.full_like(photo, 128))
    no_photo = tmp_path / "2.jpg"
    no_photo.write_text("not a photograph", encoding="utf-8")
    empty = tmp_path / "3.jpg"
    empty.touch()
    fine = save(tmp_path / "4.jpg", photo)
    paths = no_mark, no_photo, empty, tmp_path / "5.jpg", fine
    assert call(monkeypatch, *paths, "--boxes", 2) == 1
    out = capsys.readouterr().out
    parts = out.split(str(no_photo))
    assert "STOP   No printed mark" in parts[0]
    assert out.count("STOP   ") == 4
    assert out.count("STOP   OpenCV cannot read this file") == 2
    compare(out.split(str(fine))[1], layout)
    assert [p.name for p in (tmp_path / "results/see_desk").iterdir()] == ["4.png"]


@needs_camera
def test_the_wrong_number_of_boxes_is_told(monkeypatch, tmp_path, capsys):
    """The outline of an upper box is larger than that of one on the desk."""
    photo, _ = scene(1100, False)
    assert call(monkeypatch, save(tmp_path / "a.jpg", photo), "--boxes", 1) == 1
    assert "STOP   " in capsys.readouterr().out


def test_a_note_about_the_direction_is_not_followed(tmp_path):
    """The lens belongs to the picture of the sensor, however the phone was held."""
    photo = np.zeros((60, 80, 3), np.uint8)
    photo[:, :40] = 255
    plain = save(tmp_path / "a.jpg", photo, 100).read_bytes()
    # The part of a JPEG that says: turn it by 90 degrees to look at it
    entry = b"\x01\x12\x00\x03\x00\x00\x00\x01\x00\x06\x00\x00"
    note = b"Exif\x00\x00MM\x00*\x00\x00\x00\x08\x00\x01" + entry + bytes(4)
    head = b"\xff\xe1" + (len(note) + 2).to_bytes(2) + note
    turned = tmp_path / "b.jpg"
    turned.write_bytes(plain[:2] + head + plain[2:])
    as_seen = cv2.imdecode(np.fromfile(turned, np.uint8), cv2.IMREAD_COLOR)
    assert as_seen.shape == (80, 60, 3)  # so the note is there and is understood
    assert np.array_equal(see.read(turned), see.read(tmp_path / "a.jpg"))


@pytest.mark.parametrize("size", [(4032, 3024), (3024, 4032)])
def test_the_angle_of_view_belongs_to_the_shorter_side(size):
    lens = see.lens_of(np.empty((size[1], size[0], 3), np.uint8), 53)
    assert (lens.width, lens.height) == size
    assert np.isclose(2 * np.rad2deg(np.arctan(1512 / lens.focal)), 53)


@needs_camera
def test_a_bent_photograph_is_made_straight(monkeypatch, tmp_path, capsys):
    """scripts/check_camera.py has measured the lens in photographs of half the size."""
    photo, layout = scene(1100, False)
    height, width = photo.shape[:2]
    small = np.diag([0.5, 0.5, 1]) @ plain_desk.LENS.matrix
    small[:2, 2] = (width / 2 - 1) / 2 + 3, (height / 2 - 1) / 2 - 2
    bend = np.array([0.12, -0.2, 0.0, 0.0])
    # As the lens would have taken it: where every pixel of it lies in the straight one
    large = np.diag([2, 2, 1]) @ small
    large[:2, 2] = 2 * small[:2, 2] + 0.5
    spots = np.stack(np.meshgrid(np.arange(width), np.arange(height)), 2)
    flat = cv2.undistortPoints(spots.reshape(-1, 1, 2).astype(float), large, bend)
    flat = flat.reshape(height, width, 2) * plain_desk.LENS.focal
    maps = (flat + np.divide([width - 1, height - 1], 2)).astype(np.float32)
    bent = cv2.remap(photo, maps, None, cv2.INTER_LINEAR, borderValue=(200, 200, 200))
    path = save(tmp_path / "bent.jpg", bent)

    measured = SimpleNamespace(size=(width // 2, height // 2), matrix=small, bend=bend)
    monkeypatch.setattr(see, "read_photos", lambda folder: folder)
    monkeypatch.setattr(see, "measure_lens", lambda folder: measured)
    assert call(monkeypatch, path, "--boxes", 2, "--lens", tmp_path) == 0
    compare(capsys.readouterr().out, layout)
    # The bend is large enough to matter
    straight, _ = see.straightened(photo, measured)
    assert np.abs(straight.astype(int) - photo).mean() > 5

    measured.size = (width // 2, height // 2 + 40)
    assert call(monkeypatch, path, "--boxes", 2, "--lens", tmp_path) == 1
    assert "chessboard have another shape" in capsys.readouterr().out


@pytest.mark.parametrize(
    "words, told",
    [
        ([], "give a photograph, or --print"),
        (["a.jpg", "--fov", "10"], "--fov is not from 20 to 100 degrees"),
        (["a.jpg", "--fov", "120"], "--fov is not from 20 to 100 degrees"),
        (["a.jpg", "--boxes", "3"], "invalid choice"),
        (["a.jpg", "--lens", "nowhere"], "--lens: "),
    ],
)
def test_what_the_tool_cannot_do_is_refused(monkeypatch, capsys, words, told):
    with pytest.raises(SystemExit) as end:
        call(monkeypatch, *words)
    assert end.value.code == 2
    assert told in capsys.readouterr().err
