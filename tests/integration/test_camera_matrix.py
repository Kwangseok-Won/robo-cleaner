"""static/camera_matrix.xlsx tells what scripts/camera_matrix.py sees with the phones of
the settings. The workbook is read without another package: it is a zip of XML files."""

import os
import re
import sys
from collections import Counter
from xml.etree import ElementTree
from zipfile import ZipFile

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
