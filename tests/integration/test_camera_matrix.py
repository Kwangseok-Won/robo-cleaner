"""static/camera_matrix.xlsx tells what scripts/camera_matrix.py sees with the phones of
the settings. The workbook is read without another package: it is a zip of XML files."""

import json
import os
import re
import sys
from collections import Counter
from itertools import product
from pathlib import Path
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


def cells_of(path):
    """All cells with a value, by the name of the sheet and then by their address."""
    tables = {}
    with ZipFile(path) as book:

        def read(name):
            return ElementTree.fromstring(book.read(name))

        def words(part):
            return "".join(text.text or "" for text in part.iter(f"{MAIN}t"))

        # Excel keeps every text once, and the cells have its number.
        shared = "xl/sharedStrings.xml"
        shared = list(map(words, read(shared))) if shared in book.namelist() else []
        links = read("xl/_rels/workbook.xml.rels")
        files = {link.get("Id"): link.get("Target").lstrip("/") for link in links}
        for sheet in read("xl/workbook.xml").iter(f"{MAIN}sheet"):
            file = files[sheet.get(LINK)]
            table = tables[sheet.get("name")] = {}
            path = file if file.startswith("xl/") else f"xl/{file}"
            for cell in read(path).iter(f"{MAIN}c"):
                value, kind = cell.findtext(f"{MAIN}v"), cell.get("t")
                if kind == "inlineStr":
                    table[cell.get("r")] = words(cell)
                elif value:  # a formula that nobody has worked out yet has an empty one
                    text = shared[int(value)] if kind == "s" else value
                    words_too = kind in ("s", "str", "e")  # the last is an error
                    table[cell.get("r")] = text if words_too else float(text)
    return tables


LIMITS = {"error_px": 2.0, "height_mm": 5.0}  # of the stored workbook


@pytest.fixture(scope="module")
def sheets():
    return cells_of(ROOT / "static/camera_matrix.xlsx")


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
        [table.get(f"{column}{number}") for column in "ACDEFGL"]
        for number in sorted(numbers)
        if number > 4  # below the heads
    ]


def tasks(sheets):
    """The names of all tasks from the sheet with the recommendations, in its order."""
    table, names = sheets["과제별 배치"], []
    while name := table.get(f"A{5 + len(names)}"):
        names.append(name)
    return names


def test_a_workbook_that_excel_has_saved_is_read_as_well(tmp_path):
    """Excel puts all texts into a file of their own. This is such a workbook."""
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    link = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts = {
        "xl/workbook.xml": f'<workbook {main} xmlns:r="{link}"><sheets>'
        '<sheet name="One" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.'
        'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1"'
        ' Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/sharedStrings.xml": f"<sst {main}><si><t>S8+</t></si>"
        "<si><r><t>S7 </t></r><r><t>edge</t></r></si></sst>",
        "xl/worksheets/sheet1.xml": f'<worksheet {main}><sheetData><row r="1">'
        '<c r="A1" t="s"><v>1</v></c><c r="B1"><v>53</v></c>'
        '<c r="C1" t="inlineStr"><is><t>here</t></is></c>'
        '<c r="D1" t="str"><v>7</v></c><c r="E1"/><c r="F1" t="s"><v>0</v></c>'
        "</row></sheetData></worksheet>",
    }
    with ZipFile(tmp_path / "book.xlsx", "w") as book:
        for name, text in parts.items():
            book.writestr(name, text)
    row = {"A1": "S7 edge", "B1": 53, "C1": "here", "D1": "7", "F1": "S8+"}
    assert cells_of(tmp_path / "book.xlsx") == {"One": row}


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
    names = dict.fromkeys(row[0] for row in rows)
    assert [names, len(names)] == [dict.fromkeys(tasks(sheets)), 18]
    every = product(names, matrix.ARRANGEMENTS, matrix.LEVELS)
    assert Counter(tuple(row[:3]) for row in rows) == Counter(every)
    assert Counter(row[3] for row in rows).keys() == {*WORDS.values(), "가림"}


def test_the_three_sheets_say_the_same(sheets, workbook):
    """The sheet with everything has a row for each cell of the two others."""
    guide, table = sheets["시작 안내"], sheets["조합 상세"]
    places = {guide[f"A{number}"]: guide[f"B{number}"] for number in range(8, 12)}
    lights, choice = {}, {}
    for number in range(5, 5 + 3744):
        name, count, code, light, word, chosen = (
            table.get(f"{column}{number}") for column in "ABCDEL"
        )
        stands = [places[letter] for letter in code] + ["·"] * (3 - len(code))
        lights.setdefault((name, count, code, *stands), {})[light] = word
        if chosen:
            choice.setdefault((name, light), {})[code] = chosen
    heads = {c: workbook.level(sheets["광량 비교"][f"{c}4"]) for c in "GHIJKLMN"}
    arranged = {"C": "T", "D": "TD", "E": "TDR"}
    for title, found, keys, columns in (
        ("광량 비교", lights, "ABCDEF", heads),
        ("수납장 선택", choice, "AB", arranged),
    ):
        table, told = sheets[title], {}
        for number in range(5, 5 + len(found)):
            key = tuple(table[f"{column}{number}"] for column in keys)
            told[key] = {head: table[f"{c}{number}"] for c, head in columns.items()}
        assert told == found, title
        assert f"C{5 + len(found)}" not in table  # below it are notes, or nothing


@render
@pytest.mark.parametrize(
    ("task", "name", "lights"),
    [
        ("bin_1", "수납장 1개 · 기본 집기", (1,)),
        ("bridge_90", "쌍둥이 탑 · 다리 90°", (1,)),
        # Here the light, the floors and all three angles of view matter, and a bin is
        # selected. From 200 % on that needs the second search for small markers (D-02).
        ("bins_3_tower", "수납장 3개 · 탑에서 집기", (0.25, 2)),
    ],
)
def test_the_program_still_sees_what_the_workbook_says(
    sheets, matrix, workbook, task, name, lights
):
    """Every arrangement. Another graphics driver may move an edge, so only the
    diagnosis, the missing numbers and the selection have to be the same."""
    number = [one.name for one in matrix.TASKS].index(task)
    fovy = tuple(matrix.views.SETUP[view]["fovy_deg"] for view in matrix.views.VIEWS)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(matrix, "LEVELS", lights)
        rows, _ = matrix.study((number, fovy))
    told = {
        (row[1], row[2]): (row[3], str(row[5] or ""), row[-1])
        for row in details(sheets)
        if row[0] == name and row[2] in lights
    }
    seen = {
        (row["places"], row["light"]): (
            WORDS[row["diagnosis"]],
            " ".join(map(str, row["missing"])),
            workbook.selection(row["selected"], LIMITS) if "selected" in row else None,
        )
        for row in rows
    }
    assert seen == told and len(told) == 26 * len(lights)
    assert task != "bins_3_tower" or len({one[-1] for one in told.values()}) > 2


def test_the_field_sheet_has_the_recommended_arrangements(sheets):
    """From row 77 on every task is there once more, to be photographed as advised."""
    advice, field = sheets["과제별 배치"], sheets["현장 기록"]
    told = {advice[f"A{n}"]: advice[f"B{n}"] for n in range(5, 23)}
    rows = {field[f"A{n}"]: field[f"B{n}"] for n in range(77, 90)}
    assert len(told) == 18 and len(rows) == 13
    assert rows == {name: told[name] for name in rows}


def test_the_height_has_to_be_near_enough(matrix):
    """Two views of a box that is a little too high or too low."""
    task = SimpleNamespace(target=5, tiers=1, needed=(5,))
    tall = matrix.views.PAPER_TOP + matrix.pick.TASK["box_size_m"][2]
    limit = matrix.views.SETUP["height_tolerance_m"]
    square = [(0.1, 0.1), (0.13, 0.1), (0.13, 0.13), (0.1, 0.13)]
    for off in (0, 0.9, -0.9, 1.1, -1.1):
        points = np.array([[x, y, tall + off * limit, 1] for x, y in square])
        looks = []
        for shift in ((0, 0, 1), (30, 0, 1)):
            lens = np.column_stack((np.diag((100.0, 100, 1)), shift))
            seen = points @ lens.T
            found = {5: seen[:, :2] / seen[:, 2:]}
            looks.append(matrix.Look(found, lens, 0.5, {}))
        row = matrix.judge(task, "TD", looks)
        assert row["heights_mm"] == {"D1": pytest.approx(40 + 1000 * off * limit)}
        assert row["trouble"] == {"D1": [] if abs(off) < 1 else ["height"]}
        assert row["diagnosis"] == ("ok" if abs(off) < 1 else "height")


@render
def test_only_the_phone_above_is_held_like_a_plan(matrix, monkeypatch):
    """The others are level. Otherwise the workbook would tell of pictures that stand on
    their side or upside down in the other experiment."""
    views, real, asked = matrix.views, matrix.views.axes_of, {}

    def axes_of(position, above):
        asked[tuple(position)] = above
        return real(position, above)

    monkeypatch.setattr(views, "axes_of", axes_of)
    monkeypatch.setattr(matrix, "LEVELS", (1,))
    views.capture("apriltag", True, (6,), views=3)
    places = {name: views.SETUP[name]["position_m"] for name in views.VIEWS}
    assert asked == {tuple(lens): name == "s8" for name, lens in places.items()}
    asked.clear()
    matrix.study((0, (53, 53, 50)))
    assert asked == {tuple(lens): name == "T" for name, lens in matrix.lenses().items()}


def test_other_angles_of_view_are_gone_with_the_study(matrix, monkeypatch):
    """Another experiment in the same process has those of the settings again, also when
    this one broke off."""
    setup, seen = matrix.views.SETUP, []
    before = {name: dict(setup[name]) for name in matrix.views.VIEWS}

    def look_at(task, fovy):
        seen.append([setup[name]["fovy_deg"] for name in matrix.views.VIEWS])
        raise InterruptedError

    monkeypatch.setattr(matrix, "look_at", look_at)
    with pytest.raises(InterruptedError):
        matrix.study((0, (41, 42, 43)))
    assert seen == [[41, 42, 43]]
    assert {name: setup[name] for name in matrix.views.VIEWS} == before


@pytest.mark.parametrize(("x", "y"), [(10, -3), (-3, 10), (10, 0), (10, 99), (119, 10)])
def test_a_cell_over_the_edge_of_the_picture_does_not_fit(matrix, x, y):
    """A dark picture fits the dark cells, but only where there is a picture."""
    _, bright = matrix.bins.grid()
    gray, inside = np.zeros((100, 120), np.uint8), np.tile((10.0, 20), (len(bright), 1))
    dark, all_seen = int((~bright).sum()), np.ones(len(bright), bool)
    assert matrix.count_cells(gray, inside, all_seen)[0] == dark
    outside = np.tile((float(x), y), (len(bright), 1))
    # Nobody sees it, so its brightness is not wrong.
    assert matrix.count_cells(gray, outside, all_seen) == [0, len(bright), 0]
    assert all_seen.all()  # the next picture asks for the same cells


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
    assert workbook.reasons(row, 5, LIMITS) == "D1 대상 모서리의 시선 교점 미확인"


def test_rays_that_meet_behind_the_lenses_give_no_height(matrix, workbook):
    """The corners fit both pictures there, but nobody sees what is behind a lens."""
    task = SimpleNamespace(target=5, tiers=1, needed=(5,))
    main, other = looking(matrix), looking(matrix, shift=(1, 0, 0))
    other.found[5][:, 0] -= 1
    row = matrix.judge(task, "TD", [main, other])
    assert (row["diagnosis"], row["heights_mm"]) == ("height", {"D1": None})
    said = workbook.reasons(row, 5, LIMITS)
    assert said == "D1 대상 모서리의 시선이 렌즈 뒤에서 교차"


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
        assert workbook.reasons(row, 5, LIMITS) == reason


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
    assert workbook.selection(stop, LIMITS) == words


def test_a_pose_that_failed_is_not_told_as_missing_markers(matrix, workbook):
    task = SimpleNamespace(target=5, tiers=1, needed=(1, 2, 3, 4, 5))
    for found, reason in (
        ({1, 2, 3, 4, 5}, "상판 자세 계산 실패"),
        ({1, 2, 4, 5}, "주 시점에서 3번 누락 · 상판 기준점 부족"),
    ):
        look = matrix.Look(dict.fromkeys(found), None, None, {})
        assert workbook.reasons(matrix.judge(task, "T", [look]), 5, LIMITS) == reason


ONE, OTHER = "bridge_0", "bridge_90"  # two tasks that need the same markers
PLACES = {"T": [500, 220, 650, 90], "F": [500, 750, 530, 45]}
PLACES |= {"D": [500, 750, 620, 49.5], "R": [1000, 220, 880, 60.4]}


def small_book(workbook, names=(ONE,), heads=("5%", "100%")):
    """As much of a workbook as tables() reads: the places, the tasks and the lights."""

    def cell(value):
        return SimpleNamespace(value=value)

    places = [
        [*map(cell, (code, f"place {code}", u, v, h, h + 720, f"{down:g}°"))]
        for code, (u, v, h, down) in PLACES.items()
    ]
    advice = [(workbook.NAMES[n], "T", "", "", 40, "1 2 3 4 5", "") for n in names]
    keys = [None] * workbook.KEYS[workbook.LIGHTS]
    return {
        workbook.GUIDE: {"A8:G11": places, "A23": cell("2픽셀 이내, ±5mm 안")},
        workbook.ADVICE: SimpleNamespace(iter_rows=lambda **_: advice),
        workbook.LIGHTS: {workbook.FIRST - 1: list(map(cell, (*keys, *heads)))},
    }


def small_result(names=(ONE,), diagnoses=("ok", "ok")):
    """The rows of these tasks: three arrangements in two lights."""
    tasks = [
        {"name": n, "height_mm": 40, "needed": [1, 2, 3, 4, 5], "target": 5}
        for n in names
    ]
    rows = [
        {
            "task": name,
            "places": places,
            "light": light,
            "diagnosis": diagnosis,
            "main": "T0",
            "error_px": 0.1,
            "placed": True,
            "missing": [],
            "floors": {},
            "trouble": {},
            "selected": bin_id,
        }
        for name in names
        for light, bins, diagnosis in zip(
            (0.05, 1), ((6, 7, 8), (7, 7, 6)), diagnoses, strict=True
        )
        for places, bin_id in zip(("TDR", "T", "TD"), bins, strict=True)
    ]
    return {"tasks": tasks, "rows": rows, "limits": LIMITS, "places": PLACES}


def test_every_diagnosis_stands_below_its_light(workbook):
    """The head of a column tells the light. The order of the pictures does not."""
    result, title = small_result(diagnoses=("floor", "ok")), workbook.LIGHTS
    for heads, words in (
        (("5%", "100%"), ["격자", "충족"]),
        (("100%", "5%"), ["충족", "격자"]),
        ((0.05, 1), ["격자", "충족"]),  # Excel shows a number as 5% as well
        ((1, "5%"), ["충족", "격자"]),
    ):
        lines = workbook.tables(result, small_book(workbook, heads=heads))[title]
        assert [line[2] for line in lines] == ["TDR", "T", "TD"]
        assert all(line[workbook.KEYS[title] :] == words for line in lines)
    for heads in (("5%",), ("5%", "50%"), ("5%", "100%", "400%")):
        with pytest.raises(
            ValueError, match=r"TDR: diagnoses for 0\.05, 1, and not for"
        ):
            workbook.tables(result, small_book(workbook, heads=heads))
    result["rows"].append(result["rows"][0])
    with pytest.raises(ValueError, match=r"TDR: 0\.05 has two diagnoses"):
        workbook.tables(result, small_book(workbook))


def test_the_first_sheet_tells_where_the_lenses_were(workbook, matrix, sheets):
    """Somebody may lift one and calculate again. The sentences of the workbook stay."""
    guide = sheets["시작 안내"]
    told = {guide[f"A{n}"]: [guide[f"{c}{n}"] for c in "CDEG"] for n in range(8, 12)}
    assert matrix.on_the_table() == {
        code: [*place, float(down.removesuffix("°"))]
        for code, (*place, down) in told.items()
    }
    result = small_result()
    workbook.tables(result, small_book(workbook))
    for number in range(4):  # U, V, H or the angle
        moved = [value + (i == number) for i, value in enumerate(PLACES["D"])]
        result["places"] = PLACES | {"D": moved}
        with pytest.raises(ValueError, match=r"시작 안내: D is at .*, not at "):
            workbook.tables(result, small_book(workbook))


def test_the_words_have_the_limits_of_the_measurement(workbook):
    """The settings may have others by now, or the measurement may have had them."""
    result = small_result() | {"limits": {"error_px": 1.5, "height_mm": 3.0}}
    result["rows"][0] |= {
        "error_px": 1.6,
        "placed": False,
        "trouble": {"D1": ["corners", "height"]},
        "selected": "s7: Unexpected box height",
    }
    book = small_book(workbook)
    with pytest.raises(ValueError, match=r"A23 does not tell the limit 1\.5픽셀"):
        workbook.tables(result, book)  # the sentence of a person tells 2 pixels
    book[workbook.GUIDE]["A23"].value = "1.5픽셀 이내, ±3mm 안"
    lines = workbook.tables(result, book)[workbook.DETAILS]
    *_, reasons, selected = lines[0]
    assert reasons.split(" · ") == [
        "주 시점 재투영 오차 1.5px 초과",
        "D1 대상 모서리 재투영 오차 1.5px 초과",
        "D1 추정 높이 3mm 초과 이탈",
    ]
    assert selected == "중단 · 정면 추정 높이 3mm 초과 이탈"


def test_two_tasks_with_the_same_markers_do_not_change_places(workbook):
    names, words = (ONE, OTHER), [workbook.NAMES[name] for name in (ONE, OTHER)]
    for rows in (names, names[::-1]):  # of the workbook
        for order in (names, names[::-1]):  # of the pictures
            result = small_result(order)
            for row in result["rows"]:
                row["error_px"] = 0.25 if row["task"] == ONE else 0.5
            lines = workbook.tables(result, small_book(workbook, rows))
            told = {(line[0], line[7]) for line in lines[workbook.DETAILS]}
            assert told == {(words[0], 0.25), (words[1], 0.5)}
    with pytest.raises(ValueError, match="are not those of the pictures"):
        workbook.tables(small_result(names), small_book(workbook))


def test_a_cell_that_only_has_a_look_is_no_task_and_no_light(workbook):
    """Somebody may have drawn lines below the table or behind it."""
    book, result = small_book(workbook), small_result()
    whole = workbook.tables(result, book)
    advice = [*book[workbook.ADVICE].iter_rows(), (None,) * 7, (None,) * 7]
    book[workbook.ADVICE] = SimpleNamespace(iter_rows=lambda **_: advice)
    heads = book[workbook.LIGHTS][workbook.FIRST - 1]
    heads.append(SimpleNamespace(value=None))
    assert workbook.tables(result, book) == whole
    heads.append(SimpleNamespace(value="100%"))  # but this gap would move the light
    with pytest.raises(ValueError, match="None"):
        workbook.tables(result, book)


def test_a_formula_without_a_result_is_a_cell_without_a_value(tmp_path):
    """openpyxl works out none, and Excel does it only when somebody opens the file."""
    main, office = MAIN.strip("{}"), LINK.partition("}")[0].strip("{")
    cells = (
        '<c r="A1"><f>1+1</f><v></v></c><c r="A2"><f>1/0</f></c>'
        '<c r="A3" t="e"><f>1/0</f><v>#DIV/0!</v></c><c r="A4"><v>2</v></c>'
    )
    parts = {
        "xl/workbook.xml": f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets>'
        '<sheet name="one" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="r1"'
        ' Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{main}">{cells}</worksheet>',
    }
    with ZipFile(tmp_path / "book.xlsx", "w") as book:
        for name, text in parts.items():
            book.writestr(name, text)
    assert cells_of(tmp_path / "book.xlsx") == {"one": {"A3": "#DIV/0!", "A4": 2}}


@pytest.mark.parametrize(
    ("height", "told", "same"),
    [
        (40, (40, "1 2 3 4 5"), True),
        (40, (80, "1 2 3 4 5"), False),
        (40, (40, "1 2 3 4 6"), False),
        (None, ("해당 없음", "1 2 3 4 5번 관찰"), True),  # held in the air
        (None, ("해당 없음", "1 2 3 4 6번 관찰"), False),
        (None, (40, "1 2 3 4 5번 관찰"), False),
    ],
)
def test_the_workbook_tells_what_a_task_looks_for(workbook, height, told, same):
    book, result = small_book(workbook), small_result()
    result["tasks"][0]["height_mm"] = height
    advice = [(workbook.NAMES[ONE], "T", "", "", *told, "")]
    book[workbook.ADVICE] = SimpleNamespace(iter_rows=lambda **_: advice)
    if same:
        assert workbook.tables(result, book)[workbook.DETAILS]
    else:
        with pytest.raises(ValueError, match=f"is not the task {ONE}"):
            workbook.tables(result, book)


OLD = ["수납장", 4, "8번", "8번", "8번"]
NOTE = ["200%에서는 멈춥니다.", None, None, None, None]


@pytest.mark.parametrize(
    ("below", "taken", "fault"),
    [
        ([], "A4:E6", ""),
        ([NOTE, NOTE], "A4:E6", ""),
        ([OLD], "A4:E6", "3 rows instead of 2"),  # of an earlier measurement
        ([NOTE, OLD], "A4:E6", "3 rows instead of 2"),
        ([OLD], "A4:E7", "3 rows instead of 2"),
        # Who filters the table would still see a row that is left out, or lose one.
        ([], "A4:E5", "its filter takes A4:E5, not all of its 2 rows"),
        ([], "A5:E7", "its filter takes A5:E7, not all of its 2 rows"),
        ([], "A4:D6", "its filter takes A4:D6, not all of its 2 rows"),
        ([], None, "its filter takes None, not all of its 2 rows"),
    ],
)
def test_no_row_of_an_earlier_measurement_stays(
    workbook, monkeypatch, capsys, below, taken, fault
):
    """Not even below the filter of the table, where a note may stand."""
    title, lines = workbook.CHOICE, [["수납장", light, *"abc"] for light in (1, 2)]
    rows = [*map(list, lines), *below]
    sheet = SimpleNamespace(
        title=title,
        auto_filter=SimpleNamespace(ref=taken),
        iter_rows=lambda min_row, max_col, values_only: [r[:max_col] for r in rows],
        cell=lambda row, column: SimpleNamespace(
            value=rows[row - 5][column - 1] if row > 4 else "", coordinate=""
        ),
    )

    def bounds(ref):  # of openpyxl, which is not installed here
        (left, top), (right, bottom) = ((one[0], one[1:]) for one in ref.split(":"))
        return ord(left) - 64, int(top), ord(right) - 64, int(bottom)

    monkeypatch.setattr(workbook, "range_boundaries", bounds)
    monkeypatch.setattr(workbook, "tables", lambda *_: {title: lines})
    monkeypatch.setattr(workbook, "other_angles", lambda *_: [])
    monkeypatch.setattr(workbook, "untold", lambda _: [])
    book = {title: sheet, workbook.GUIDE: {"A15:A21": []}}
    assert workbook.check({"fovy_deg": ()}, book) == (not fault)
    if fault:
        assert f"{title}: {fault}\n" in capsys.readouterr().out
        with pytest.raises(ValueError, match=f"{title}: {fault}"):
            workbook.fill({}, book)


def test_the_workbook_calls_every_task_of_the_program(workbook, matrix, sheets):
    assert [workbook.NAMES[task.name] for task in matrix.TASKS] == [*tasks(sheets)]


def test_every_selection_stands_below_its_arrangement(workbook):
    """And one that is missing or there twice is an error, not another column."""
    book, result = small_book(workbook), small_result()
    rows, name = result["rows"], workbook.NAMES[ONE]
    assert workbook.tables(result, book)[workbook.CHOICE] == [
        [name, 0.05, "7번", "8번", "6번"],
        [name, 1, "7번", "6번", "7번"],
    ]
    del rows[1]["selected"]
    with pytest.raises(
        ValueError, match=r"0\.05: selections for TDR, TD, and not for T,"
    ):
        workbook.tables(result, book)


def test_every_row_is_seen_after_new_values(workbook, monkeypatch):
    """Excel has hidden the rows that did not fit its filter. It does not look again."""
    title, line = workbook.CHOICE, ["수납장", 1, "7번", "7번", "7번"]
    cells = {(5, i): SimpleNamespace(value=v, _style=0) for i, v in enumerate(line, 1)}
    hidden = {5: SimpleNamespace(hidden=True)}
    table = SimpleNamespace(ref=(1, 4, 5, 5), filterColumn=["only the ones that fit"])

    class Sheet(SimpleNamespace):
        def __getitem__(self, number):
            return [cells[number, column] for column in range(1, 6)]

    sheet = Sheet(
        title=title,
        auto_filter=table,
        row_dimensions=hidden,
        iter_rows=lambda min_row, max_col, values_only: [line[:max_col]],
        cell=lambda row, column: cells[row, column],
    )
    look = [(SimpleNamespace(value=word, _style=1),) for word in ("충족", "자세")]
    monkeypatch.setattr(workbook, "range_boundaries", lambda ref: ref)
    new = [*line[:2], "8번", "8번", "중단"]
    monkeypatch.setattr(workbook, "tables", lambda *_: {title: [new]})
    workbook.fill({}, {title: sheet, workbook.GUIDE: {"A15:A21": look}})
    assert [cells[5, column].value for column in range(1, 6)] == new
    assert not hidden[5].hidden and not table.filterColumn


@pytest.fixture
def writing(workbook, monkeypatch, tmp_path):
    """Run "write" in an empty folder, with a workbook that is only played. more: parts
    of its file beside the usual ones."""
    result, book = tmp_path / "matrix.json", tmp_path / "template.xlsx"
    result.write_text('{"fovy_deg": []}', encoding="utf-8")
    played = SimpleNamespace(save=lambda stream: stream.write(b"new"))
    monkeypatch.setattr(workbook.openpyxl, "load_workbook", lambda _: played, False)
    for name in ("fill", "tell_angles", "keep_merged"):
        monkeypatch.setattr(workbook, name, lambda *_: None)

    def write(out, more=()):
        with ZipFile(book, "w") as parts:
            for name in ("xl/workbook.xml", "xl/drawings/vmlDrawing1.vml", *more):
                parts.writestr(name, "")
        words = ["camera_workbook.py", "write", str(result), str(book), str(out)]
        monkeypatch.setattr(sys, "argv", words)
        return workbook.main()

    write.book, write.folder = played, tmp_path
    return write


@pytest.mark.parametrize("name", ["matrix.json", "template.xlsx", "mine.xlsx", "link"])
def test_no_file_is_written_over_by_the_new_workbook(writing, capsys, name):
    """It may have field records that nobody can make again. A link leads to one."""
    own = writing.folder / "mine.xlsx"
    own.write_bytes(b"field records")
    out = writing.folder / name
    if name == "link":
        out = out.with_suffix(".xlsx")
        try:
            out.symlink_to("not there yet.xlsx")
        except OSError as refused:  # Windows allows it only to a developer
            if getattr(refused, "winerror", None) != 1314:
                raise
            pytest.skip("Requires the right to make symbolic links")
    before = {path.name for path in writing.folder.iterdir()} | {"template.xlsx"}
    with pytest.raises(SystemExit) as stop:
        writing(out)
    words = "has to end in .xlsx" if name == "matrix.json" else "another name"
    assert stop.value.code == 2 and words in capsys.readouterr().err
    assert {path.name for path in writing.folder.iterdir()} == before
    assert own.read_bytes() == b"field records"


@pytest.mark.parametrize(
    "part", ["media/image1.png", "charts/chart1.xml", "drawings/drawing1.xml"]
)
def test_a_template_with_a_picture_is_refused(writing, capsys, part):
    """openpyxl would leave a photograph beside a record out, without a word."""
    with pytest.raises(SystemExit) as stop:
        writing("new.xlsx", [f"xl/{part}"])
    assert stop.value.code == 2 and f"has xl/{part}" in capsys.readouterr().err


def test_a_new_workbook_is_written_whole_or_not_at_all(writing, workbook, monkeypatch):
    out = writing.folder / "results/new.xlsx"
    assert writing(out) == 0 and out.read_bytes() == b"new"  # with its folder

    def fill(stream):
        stream.write(b"half")
        raise OSError("no space left")

    writing.book.save = fill
    with pytest.raises(OSError, match="no space left"):
        writing(out.with_name("another.xlsx"))
    writing.book.save = lambda stream: stream.write(b"new")
    monkeypatch.setattr(os.path, "lexists", lambda path: False)
    with pytest.raises(FileExistsError):  # it came a moment ago
        writing(out)
    assert [path.name for path in out.parent.iterdir()] == ["new.xlsx"]
    assert out.read_bytes() == b"new"


def test_a_template_that_tells_something_else_is_named(
    writing, workbook, monkeypatch, capsys
):
    """A person has to correct its sentences. That needs no traceback."""

    def fill(*_):
        raise ValueError("A23 does not tell the limit")

    monkeypatch.setattr(workbook, "fill", fill)
    with pytest.raises(SystemExit) as stop:
        writing("new.xlsx")
    assert stop.value.code == 1
    assert capsys.readouterr().err == "A23 does not tell the limit\n"


@pytest.mark.parametrize(
    "options", [["new.json", "--jobs", "0"], ["."], ["new.xlsx"], ["old.json"]]
)
def test_what_cannot_work_is_told_before_the_first_picture(
    matrix, monkeypatch, tmp_path, options
):
    """The pictures take many minutes, and no other file may be lost behind them."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "old.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(matrix, "study", None)
    monkeypatch.setattr(sys, "argv", ["camera_matrix.py", *options])
    with pytest.raises(SystemExit) as stop:
        matrix.main()
    assert stop.value.code == 2
    assert [path.name for path in tmp_path.iterdir()] == ["old.json"]


def test_the_result_is_written_whole_or_not_at_all(matrix, monkeypatch, tmp_path):
    old = tmp_path / "old.json"
    old.write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError):  # it came while the pictures were drawn
        matrix.save(old, (53, 53, 50), [], [])
    assert old.read_text(encoding="utf-8") == "{}"
    new = tmp_path / "new.json"
    look = Path.open

    class Full:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.stream.close()

        def write(self, text):
            self.stream.write(text[:9])
            raise OSError("no space left")

    monkeypatch.setattr(Path, "open", lambda *a, **k: Full(look(*a, **k)))
    with pytest.raises(OSError, match="no space left"):
        matrix.save(new, (53, 53, 50), [], [])
    assert list(tmp_path.iterdir()) == [old]


def test_the_height_of_a_box_keeps_its_decimals(
    matrix, workbook, monkeypatch, tmp_path
):
    """The pictures are judged with all of them, so the table must not have fewer."""
    size = [*matrix.pick.TASK["box_size_m"][:2], 0.0404]
    monkeypatch.setitem(matrix.pick.TASK, "box_size_m", size)
    matrix.save(tmp_path / "matrix.json", (53, 53, 50), [], [])
    tasks = json.loads((tmp_path / "matrix.json").read_text("utf-8"))["tasks"]
    tiers = {task.name: task.tiers for task in matrix.TASKS}
    for task in tasks:
        tall = tiers[task["name"]]
        assert task["height_mm"] == (tall and pytest.approx(40.4 * tall, abs=1e-9))
    result = small_result()
    result["tasks"][0]["height_mm"] = tasks[0]["height_mm"]
    with pytest.raises(ValueError, match="is not the task"):  # it says 40
        workbook.tables(result, small_book(workbook))


def book_with(workbook, *values):
    """A workbook with these cells in a row of its first sheet. Another sheet has a
    field record, with an angle that somebody has measured."""

    def sheet(values):
        cells = [SimpleNamespace(value=value, coordinate="A1") for value in values]
        return SimpleNamespace(iter_rows=lambda: [cells], cells=cells)

    measured = "S8+ 51.8°, S7 edge 45°로 낮춤"
    return {workbook.GUIDE: sheet(values), "현장 기록": sheet([measured])}


@pytest.mark.parametrize("gap", [" ", "\n", "  \n "])
def test_another_angle_of_view_in_a_sentence_is_found(workbook, gap, capsys):
    """Also when a line ends before it."""
    told = f"S8+ 53°, S7 edge{gap}43°, Grand Max{gap}50° · 960 x 720"
    right = f"S8+ 53°, S7 edge{gap}53°, Grand Max{gap}47.5° · 960 x 720"
    assert workbook.with_angles(told, (53, 53, 47.5)) == right
    book = book_with(workbook, told, right, 43, None)
    ((cell, text),) = workbook.other_angles((53, 53, 47.5), book)
    assert (cell.value, text) == (told, right)
    workbook.tell_angles((53, 53, 47.5), book)
    assert cell.value == right
    assert book["현장 기록"].cells[0].value == "S8+ 51.8°, S7 edge 45°로 낮춤"
    assert capsys.readouterr().out == f"{workbook.GUIDE}!A1: {told!r} -> {right!r}\n"


def test_an_angle_of_view_that_nobody_can_compare_is_told(
    workbook, monkeypatch, capsys
):
    """The old one would stay beside the new pictures."""
    monkeypatch.setattr(workbook, "tables", lambda *_: {})
    told = {phone: f"{phone} 53°" for phone in workbook.PHONES}
    angles = {"fovy_deg": (53, 53, 53)}
    assert workbook.check(angles, book_with(workbook, *told.values()))
    told |= {"S7 edge": "S7 edge(43°)", "Grand Max": "Grand Max 약 50°"}
    # Those are two cells. The angle in the field record is another one.
    book = book_with(workbook, *told.values(), "S7 edge", "53°")
    assert not workbook.check(angles, book)
    lines = capsys.readouterr().out.splitlines()
    assert lines == [f"No angle of view behind the name {phone}" for phone in told][1:]
    with pytest.raises(ValueError, match="behind the name S7 edge, Grand Max"):
        workbook.tell_angles((53, 53, 53), book)
