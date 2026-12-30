"""static/camera_matrix.xlsx tells what scripts/camera_matrix.py sees with the phones of
the settings. The workbook is read without another package: it is a zip of XML files."""

import json
import os
import re
import sys
from collections import Counter
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pytest

from robo_cleaner.config import ROOT, load_config

render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
WORDS = {
    "ok": "충족",
    "number": "번호",
    "pose": "자세",
    "floor": "격자",
    "height": "높이",
}


@pytest.fixture(scope="module")
def sheets():
    """All cells with a value, by the name of the sheet and then by their address."""
    tables = {}
    with ZipFile(ROOT / "static/camera_matrix.xlsx") as book:

        def read(name):
            return ElementTree.fromstring(book.read(name))

        links = read("xl/_rels/workbook.xml.rels")
        files = {link.get("Id"): link.get("Target").lstrip("/") for link in links}
        for sheet in read("xl/workbook.xml").iter(f"{MAIN}sheet"):
            file = files[sheet.get(LINK)]
            table = tables[sheet.get("name")] = {}
            path = file if file.startswith("xl/") else f"xl/{file}"
            for cell in read(path).iter(f"{MAIN}c"):
                value = cell.findtext(f"{MAIN}v")  # a number
                texts = [part.text or "" for part in cell.iter(f"{MAIN}t")]
                if value is not None or texts:
                    table[cell.get("r")] = "".join(texts) if texts else float(value)
    return tables


@pytest.fixture(scope="module")
def matrix():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import camera_matrix
    return camera_matrix


@pytest.fixture(scope="module")
def workbook():
    """The words of the workbook. They need nothing of openpyxl, which the project does
    not install."""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        patch.setitem(sys.modules, "openpyxl", SimpleNamespace())
        utils = SimpleNamespace(range_boundaries=None)
        patch.setitem(sys.modules, "openpyxl.utils", utils)
        import camera_workbook
    return camera_workbook


def details(sheets):
    """The rows of the sheet with everything: task, arrangement, light, diagnosis."""
    table = sheets["조합 상세"]
    numbers = [int(key[1:]) for key in table if re.fullmatch(r"A\d+", key)]
    return [
        [table.get(f"{column}{number}") for column in "ACDEFG"]
        for number in sorted(numbers)
        if number > 4  # below the heads
    ]


def test_the_workbook_names_the_phones_and_their_angles(sheets):
    views = load_config()["bin_views"]
    phones = {"S8+": "s8", "S7 edge": "s7", "Grand Max": "grand"}
    text = sheets["시작 안내"]["A13"]
    for phone, name in phones.items():
        assert f"{phone} {views[name]['fovy_deg']:g}°" in text
    assert not re.search("S6|Nura", " ".join(map(str, sheets["시작 안내"].values())))


def test_the_workbook_has_every_task_arrangement_and_light(sheets, matrix):
    rows = details(sheets)
    count = len(matrix.TASKS), len(matrix.ARRANGEMENTS), len(matrix.LEVELS)
    assert count == (18, 26, 8) and len(rows) == 3744
    assert len({tuple(row[:3]) for row in rows}) == 3744
    assert Counter(row[3] for row in rows).keys() == {*WORDS.values(), "가림"}


@render
@pytest.mark.parametrize(
    ("task", "name"),
    [("bin_1", "수납장 1개 · 기본 집기"), ("bridge_90", "쌍둥이 탑 · 다리 90°")],
)
def test_the_program_still_sees_what_the_workbook_says(sheets, matrix, task, name):
    """One light, but every arrangement. Another graphics driver may move an edge, so
    only the diagnosis and the missing numbers have to be the same."""
    number = [one.name for one in matrix.TASKS].index(task)
    fovy = tuple(matrix.views.SETUP[view]["fovy_deg"] for view in matrix.views.VIEWS)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(matrix, "LEVELS", (1,))
        rows, _ = matrix.study((number, fovy))
    told = {
        row[1]: (row[3], str(row[5] or ""))
        for row in details(sheets)
        if row[0] == name and row[2] == 1
    }
    seen = {
        row["places"]: (WORDS[row["diagnosis"]], " ".join(map(str, row["missing"])))
        for row in rows
    }
    assert seen == told


@pytest.mark.parametrize(("x", "y"), [(10, -3), (-3, 10), (10, 0), (10, 99), (119, 10)])
def test_a_cell_over_the_edge_of_the_picture_does_not_fit(matrix, x, y):
    """A dark picture fits the dark cells, but only where there is a picture."""
    _, bright = matrix.bins.grid()
    gray, inside = np.zeros((100, 120), np.uint8), np.tile((10.0, 20), (len(bright), 1))
    dark, all_seen = int((~bright).sum()), np.ones(len(bright), bool)
    assert matrix.count_cells(gray, inside, all_seen)[0] == dark
    outside = np.tile((float(x), y), (len(bright), 1))
    assert matrix.count_cells(gray, outside, all_seen)[0] == 0


def looking(matrix, shift=(0, 0, 0), error=0.5):
    """A look from the origin along z, or from beside it. The target is marker 5."""
    corners = np.array([(5.0, 5), (9, 5), (9, 9), (5, 9)])
    projection = np.column_stack((np.diag((100.0, 100, 1)), shift))
    return matrix.Look({5: corners}, projection, error, {})


def test_rays_that_do_not_meet_give_no_height(matrix, workbook):
    """The same picture from two places: the corners would be endlessly far away."""
    task = SimpleNamespace(target=5, tiers=1, needed=(5,))
    looks = looking(matrix), looking(matrix, shift=(1, 0, 0))
    row = matrix.judge(task, "TD", looks)
    assert (row["diagnosis"], row["heights_mm"]) == ("height", {"D1": None})
    json.dumps(row, allow_nan=False)
    assert workbook.reasons(row, 5) == "D1 대상 모서리의 시선 교점 미확인"


def test_what_is_behind_a_lens_is_in_no_picture(matrix):
    """Divided by its depth it would get a place there all the same."""
    points = np.array([[0.0, 0, -1]])
    projection = looking(matrix).projection
    assert matrix.off_by(projection, -points, [[0, 0]]) == 0
    assert matrix.off_by(projection, points, [[0, 0]]) == np.inf


def test_the_verdict_on_the_pose_comes_before_rounding(matrix, workbook):
    task = SimpleNamespace(target=5, tiers=1, needed=(5,))
    for error, diagnosis, reason in (
        (2.000004, "pose", "주 시점 재투영 오차 2px 초과"),
        (2, "ok", "주 시점 관측 기준 충족"),
    ):
        row = matrix.judge(task, "T", [looking(matrix, error=error)])
        assert (row["diagnosis"], row["error_px"]) == (diagnosis, 2)
        assert workbook.reasons(row, 5) == reason


@pytest.mark.parametrize(
    ("stop", "words"),
    [
        (8, "8번"),
        ("No empty bin", "중단 · 빈자리 미확인"),
        ("Missing marker IDs: [7, 8]", "중단 · 상부 7, 8번 누락"),
        ("grand: missing markers [1, 5]", "중단 · 측면 1, 5번 누락"),
        ("s7: camera pose unavailable", "중단 · 정면 카메라 자세 미확인"),
        ("Unexpected box height", "중단 · 추정 높이 5mm 초과 이탈"),
        ("Inconsistent corner projections", "중단 · 재투영 오차 2px 초과"),
        ("Unresolved viewing rays", "중단 · 대상 모서리의 시선 교점 미확인"),
        ("Overlapping bins", "중단 · Overlapping bins"),  # no words of its own
    ],
)
def test_every_stop_of_a_selection_is_shown_as_a_stop(workbook, stop, words):
    assert workbook.selection(stop) == words
