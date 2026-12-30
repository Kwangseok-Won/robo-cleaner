"""static/camera_matrix.xlsx tells what scripts/camera_matrix.py sees with the phones of
the settings, and scripts/camera_workbook.py puts it there."""

import json
import os
import re
import shutil
import sys
from collections import Counter
from itertools import product
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import openpyxl
import pytest
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter

from robo_cleaner.config import ROOT

BOOK = ROOT / "static/camera_matrix.xlsx"
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
LIMITS = {"error_px": 2.0, "height_mm": 5.0}  # of the stored workbook


def values(sheet):
    """All cells with a value, by their address."""
    cells = (cell for row in sheet.iter_rows() for cell in row)
    return {cell.coordinate: cell.value for cell in cells if cell.value is not None}


@pytest.fixture(scope="module")
def sheets():
    return {sheet.title: values(sheet) for sheet in openpyxl.load_workbook(BOOK)}


@pytest.fixture(scope="module")
def matrix():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
        import camera_matrix
    return camera_matrix


@pytest.fixture(scope="module")
def workbook():
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / "scripts"))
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


def test_the_workbook_has_every_task_arrangement_and_light(sheets, matrix, workbook):
    rows = details(sheets)
    count = len(matrix.TASKS), len(matrix.ARRANGEMENTS), len(matrix.LEVELS)
    assert count == (18, 26, 8) and len(rows) == 3744
    names = dict.fromkeys(row[0] for row in rows)
    assert [names, len(names)] == [dict.fromkeys(tasks(sheets)), 18]
    every = product(names, matrix.ARRANGEMENTS, matrix.LEVELS)
    assert Counter(tuple(row[:3]) for row in rows) == Counter(every)
    words = {*workbook.WORDS["diagnoses"].values()} - {"보임"}  # no phone saw it there
    assert Counter(row[3] for row in rows).keys() == words


def test_the_three_sheets_say_the_same(sheets):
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
    heads = {c: sheets["광량 비교"][f"{c}4"].removesuffix("%") for c in "GHIJKLMN"}
    heads = {column: float(share) / 100 for column, share in heads.items()}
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
        # 75 % gives the same as 50 %, and 400 % the same as 200 %. In between and in
        # the dark, some markers are at the limit, and there the driver may decide.
        ("bins_3_tower", "수납장 3개 · 탑에서 집기", (0.5, 2)),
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
            workbook.WORDS["diagnoses"][row["diagnosis"]],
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


def measured(matrix, *, fovy=(53, 53, 50), light="ok"):
    """A result of all tasks as if every picture had been fine, but in dim light."""
    tasks, rows = [], []
    for task in matrix.TASKS:
        height = task.tiers and 40 * task.tiers
        about = {"needed": task.needed, "target": task.target, "height_mm": height}
        tasks.append({"name": task.name, **about})
        for places, level in product(matrix.ARRANGEMENTS, matrix.LEVELS):
            word = light if level < 0.5 else "ok"
            row = {"task": task.name, "places": places, "light": level}
            row |= {"diagnosis": word, "main": f"{places[0]}0", "error_px": 0.1234}
            row |= {"placed": True, "missing": [], "floors": {}, "trouble": {}}
            if task.name.startswith("bins_3") and places in matrix.SELECTED:
                row["selected"] = 8 if level < 4 else "No empty bin"
            rows.append(row)
    return {**matrix.conditions(fovy), "tasks": tasks, "rows": rows}


@pytest.fixture
def book():
    return openpyxl.load_workbook(BOOK)


def test_the_stored_workbook_tells_of_the_present_settings(matrix, workbook, book):
    """The places, the phones with their angles, the limits and the tasks. The tables
    come from pictures that nobody draws again here."""
    fovy = [matrix.views.SETUP[name]["fovy_deg"] for name in matrix.views.VIEWS]
    told = workbook.answers(measured(matrix, fovy=fovy), book)
    for name, title in workbook.SHEETS.items():
        for (row, column), value in told[name].items():
            if name in ("guide", "advice") or row < workbook.FIRST:
                cell = book[title].cell(row, column)
                assert cell.value == value, f"{title}!{cell.coordinate}"
    assert len(told["guide"]) == 50 and len(told["advice"]) == 80
    assert not workbook.beside(book[workbook.SHEETS["guide"]], told["guide"])


def test_a_new_workbook_has_the_new_rows_and_the_look_of_the_old_one(
    matrix, workbook, book, capsys
):
    details, choice = (book[workbook.SHEETS[name]] for name in ("details", "choice"))
    details.auto_filter.add_filter_column(1, ["2"])  # Excel hides the others
    details.row_dimensions[5].hidden = True
    before = {sheet.title: values(sheet) for sheet in book}
    result = measured(matrix, fovy=(53, 53, 47.5), light="floor")
    result["table_mm"] = [1000, 600, 700]  # and a lower table
    result["rows"][0]["floors"] = {7: (0, 18, 18), 8: (0, 18, 18)}
    result["limits"]["error_px"] = 1.5  # these were measured with another limit
    result["rows"][2]["placed"] = False
    assert not workbook.check(result, book)
    workbook.fill(result, book)
    capsys.readouterr()
    assert workbook.check(result, book)
    lines = capsys.readouterr().out.splitlines()
    assert lines[3] == "조합 상세: 44941 cells, different: 0" and len(lines) == 5
    after = {sheet.title: values(sheet) for sheet in book}
    told = workbook.answers(result, book)
    known = {workbook.SHEETS[name]: cells for name, cells in told.items()}
    for title, old in before.items():  # what people wrote, and nothing that is new
        for address in old.keys() | after[title].keys():
            place = book[title][address]
            if (place.row, place.column) not in known.get(title, ()):
                assert after[title][address] == old[address], f"{title}!{address}"
    assert "Grand Max 47.5°로" in after["시작 안내"]["A13"]
    guide = after["시작 안내"]
    assert guide["A6"].endswith(" 700mm")
    assert [guide[f"F{row}"] for row in range(8, 12)] == [1350, 1230, 1320, 1580]
    assert after["조합 상세"]["K5"].count(" · ") == 3  # this takes three lines
    assert after["조합 상세"]["K6"] == "주 시점 관측 기준 충족"
    assert after["조합 상세"]["K7"] == "주 시점 재투영 오차 1.5px 초과"
    assert "점마다 1.5픽셀 이내" in guide["A23"]
    heights = [details.row_dimensions[row].height for row in (5, 6)]
    assert heights == [6 + 3 * 17, 39]
    assert not details.row_dimensions[5].hidden
    assert not details.auto_filter.filterColumn
    guide = book["시작 안내"]
    fine, pose, floor = (guide[f"A{row}"].fill.fgColor.rgb for row in (15, 17, 18))
    assert len({fine, pose, floor}) == 3
    for cell, value, colour in (
        (details["E5"], "격자", floor),
        (details["E12"], "충족", fine),
        (choice["C5"], "8번", fine),
        (choice["C12"], "중단 · 빈자리 미확인", pose),
    ):
        assert (cell.value, cell.fill.fgColor.rgb) == (value, colour)


@pytest.mark.parametrize(
    ("title", "address", "value"),
    [
        ("시작 안내", "A13", "세로 화각은 S8+ 53°, S7 edge 43°, Grand Max 50°로"),
        ("시작 안내", "A23", "주 시점의 재투영 오차는 점마다 12픽셀 이내여야 합니다."),
        ("시작 안내", "F10", 1600),
        ("시작 안내", "B10", "맞은편 45°"),
        ("시작 안내", "A17", "포즈"),
        ("과제별 배치", "E5", 40),
        ("과제별 배치", "C5", "맞은편 49.5°"),
        ("과제별 배치", "B4", "번호"),
        ("광량 비교", "G4", "25%"),
        ("광량 비교", "A2", None),
        ("조합 상세", "H5", 0.5),
        ("조합 상세", "E4", "광량"),
        ("수납장 선택", "D4", "3대   /   TDR"),
        ("수납장 선택", "C20", "8번"),
    ],
)
def test_one_wrong_cell_is_named(workbook, matrix, book, capsys, title, address, value):
    result = measured(matrix)
    workbook.fill(result, book)
    book[title][address].value = value
    capsys.readouterr()
    assert not workbook.check(result, book)
    (line,) = [one for one in capsys.readouterr().out.splitlines() if one[0] == " "]
    assert line.startswith(f"    {address}: {value!r} -> ")
    workbook.fill(result, book)  # and it becomes right
    assert workbook.check(result, book)


@pytest.mark.parametrize(
    ("title", "change", "fault"),
    [
        # Nobody would compare it with the pictures.
        ("시작 안내", {"H8": "650mm 위에서 봅니다."}, "compares the number in H8"),
        ("시작 안내", {"J3": 2}, "compares the number in J3"),
        ("시작 안내", {"H8": "S7 edge로 봅니다."}, ""),
        # A row of an earlier measurement, also below a note.
        (
            "수납장 선택",
            {"A23": "수납장", "B23": 4},
            "a row below those of the pictures",
        ),
        ("수납장 선택", {"A24": "수납장", "E24": "8번"}, "a row below those"),
        ("과제별 배치", {"B23": "TD", "G23": "보기"}, "a row below those"),
        ("수납장 선택", {"A24": "200%에서는 멈춥니다."}, ""),
        # Who filters the table would still see a row that is left out, or lose one.
        ("수납장 선택", "A4:E19", "its filter takes A4:E19, not all of its 16 rows"),
        ("수납장 선택", "A5:E21", "its filter takes A5:E21, not all"),
        ("조합 상세", "A4:K3748", "its filter takes A4:K3748, not all"),
        ("광량 비교", None, "it has no filter"),
    ],
)
def test_what_stands_beside_the_new_rows_is_told(
    workbook, matrix, book, capsys, title, change, fault
):
    result = measured(matrix)
    workbook.fill(result, book)
    if isinstance(change, dict):
        for address, value in change.items():
            book[title][address].value = value
    else:
        book[title].auto_filter.ref = change
    capsys.readouterr()
    assert workbook.check(result, book) == (not fault)
    assert fault in capsys.readouterr().out
    if fault:
        with pytest.raises(ValueError, match=f"{title}: .*{fault}"):
            workbook.fill(result, book)


@pytest.mark.parametrize(
    ("address", "value", "fault"),
    [
        ("A5", "수납장 9개", "are not those of the pictures"),
        ("A5", "수납장 1개 · 기본 집기", "are not those of the pictures"),
        ("A23", "수납장 1개 · 기본 집기", "are not those of the pictures"),  # twice
        ("A22", None, "are not those of the pictures"),
        ("B5", "TX", "nobody knows the arrangement TX"),
        ("B5", "TDR", "nobody knows the arrangement TDR"),  # it has no third column
        ("B5", None, "nobody knows the arrangement None"),
    ],
)
def test_a_recommendation_for_something_else_is_an_error(
    workbook, matrix, book, address, value, fault
):
    book["과제별 배치"][address].value = value
    with pytest.raises(ValueError, match=fault):
        workbook.answers(measured(matrix), book)


def test_a_diagnosis_that_is_missing_or_there_twice_is_an_error(workbook, matrix):
    for change in ("lost", "twice", "selection"):
        result = measured(matrix)
        rows = result["rows"]
        if change == "selection":
            del rows[0]["selected"]
        else:
            rows[1:2] = [] if change == "lost" else [rows[1], rows[1]]
        fault = "a selection for" if change == "selection" else "one diagnosis for"
        with pytest.raises(ValueError, match=f"Not every .* has {fault}"):
            workbook.tables(result)


def test_the_order_of_the_pictures_changes_nothing(workbook, matrix):
    """Every diagnosis stands below its light, and every selection below its places."""
    result = measured(matrix, light="floor")
    lines = workbook.tables(result)
    for table in (lines["lights"], lines["choice"]):
        assert len(table[0]) == len(table[1])
    assert lines["lights"][0][6:] == ["5%", "25%", "50%", "75%", "100%", "150%", "200%",
                                     "400%"]  # fmt: skip
    assert lines["lights"][1][6:] == ["격자", "격자", *["충족"] * 6]
    result["rows"].reverse()
    other = workbook.tables(result)
    for name, (head, *rows) in lines.items():
        assert other[name][0] == head
        assert sorted(map(str, other[name][1:])) == sorted(map(str, rows))


def test_the_words_have_the_limits_of_the_measurement(workbook):
    """The settings may have others by now, or the measurement may have had them."""
    limits = {"error_px": 1.5, "height_mm": 3.0}
    row = {"diagnosis": "pose", "missing": [], "error_px": 1.6, "placed": False}
    row |= {"floors": {7: (30, 4, 2)}, "trouble": {"D1": ["corners", "height"]}}
    assert workbook.reasons(row, 5, limits).split(" · ") == [
        "주 시점 재투영 오차 1.5px 초과",
        "7번 바닥 4칸 가림",
        "7번 보이는 2칸 밝기 이탈",
        "D1 대상 모서리 재투영 오차 1.5px 초과",
        "D1 추정 높이 3mm 초과 이탈",
    ]
    told = workbook.selection("s7: Unexpected box height", limits)
    assert told == "중단 · 정면 추정 높이 3mm 초과 이탈"


@pytest.fixture
def write(workbook, matrix, monkeypatch, tmp_path):
    """Run "write" in an empty folder, with a copy of the stored workbook."""
    monkeypatch.chdir(tmp_path)
    shutil.copy(BOOK, "template.xlsx")
    text = json.dumps(measured(matrix, fovy=(53, 53, 47.5)))
    (tmp_path / "matrix.json").write_text(text, encoding="utf-8")

    def start(*out, action="write"):
        words = ["camera_workbook.py", action, "matrix.json", "template.xlsx", *out]
        monkeypatch.setattr(sys, "argv", words)
        return workbook.main()

    return start


def test_the_command_writes_a_new_workbook(write, workbook, tmp_path):
    before = (tmp_path / "template.xlsx").read_bytes()
    assert write("results/new.xlsx") == 0 and write(action="check") == 1
    assert (tmp_path / "template.xlsx").read_bytes() == before
    new, old = map(openpyxl.load_workbook, ("results/new.xlsx", "template.xlsx"))
    assert "Grand Max 47.5°로" in new["시작 안내"]["A13"].value
    assert values(new["현장 기록"]) == values(old["현장 기록"])
    with ZipFile("results/new.xlsx") as parts:  # openpyxl does not read their look
        first = parts.read("xl/worksheets/sheet1.xml").decode()
    looks = dict(re.findall(r'<c r="([A-Z]+\d+)" s="(\d+)"', first))
    for area in old["시작 안내"].merged_cells.ranges:  # it is the same in all of them
        places = (f"{get_column_letter(column)}{row}" for row, column in area.cells)
        assert len({looks.get(place) for place in places}) == 1, area.coord
    shutil.copy("results/new.xlsx", "template.xlsx")
    assert write(action="check") == 0


@pytest.mark.parametrize("name", ["matrix.json", "template.xlsx", "mine.xlsx", "link"])
def test_no_file_is_written_over_by_the_new_workbook(write, tmp_path, capsys, name):
    """It may have field records that nobody can make again. A link leads to one."""
    own = tmp_path / "mine.xlsx"
    own.write_bytes(b"field records")
    out = tmp_path / name
    if name == "link":
        out = out.with_suffix(".xlsx")
        try:
            out.symlink_to("not there yet.xlsx")
        except OSError as refused:  # Windows allows it only to a developer
            if getattr(refused, "winerror", None) != 1314:
                raise
            pytest.skip("Requires the right to make symbolic links")
    before = sorted(tmp_path.iterdir())
    with pytest.raises(SystemExit) as stop:
        write(str(out))
    words = "has to end in .xlsx" if name == "matrix.json" else "another name"
    assert stop.value.code == 2 and words in capsys.readouterr().err
    assert sorted(tmp_path.iterdir()) == before
    assert own.read_bytes() == b"field records"


@pytest.mark.parametrize(
    "part", ["media/image1.png", "charts/chart1.xml", "drawings/drawing1.xml"]
)
def test_a_template_with_a_picture_is_refused(write, capsys, part):
    """openpyxl would leave a photograph beside a record out, without a word."""
    with ZipFile("template.xlsx", "a") as parts:
        parts.writestr(f"xl/{part}", "")
    with pytest.raises(SystemExit) as stop:
        write("new.xlsx")
    assert stop.value.code == 2 and f"has xl/{part}" in capsys.readouterr().err


def test_a_template_with_a_comment_is_taken(write):
    """Its yellow box is a drawing as well, but openpyxl keeps it."""
    book = openpyxl.load_workbook("template.xlsx")
    book["현장 기록"]["M5"].comment = Comment("no sun", "me")
    book.save("template.xlsx")
    assert "xl/drawings/" in " ".join(ZipFile("template.xlsx").namelist())
    assert write("new.xlsx") == 0
    new = openpyxl.load_workbook("new.xlsx")
    assert new["현장 기록"]["M5"].comment.text == "no sun"


def test_a_template_that_tells_something_else_is_named(write, tmp_path, capsys):
    """A person has to correct it. That needs no traceback."""
    book = openpyxl.load_workbook("template.xlsx")
    book["과제별 배치"]["A5"].value = "수납장 9개"
    book.save("template.xlsx")
    for words in (["new.xlsx"], []):
        with pytest.raises(SystemExit) as stop:
            write(*words, action="write" if words else "check")
        assert stop.value.code == 1
        told = capsys.readouterr().err
        assert told == "The tasks of 과제별 배치 are not those of the pictures\n"
    assert not (tmp_path / "new.xlsx").exists()
    del book["과제별 배치"]
    book.save("template.xlsx")
    with pytest.raises(SystemExit) as stop:
        write("new.xlsx")
    assert stop.value.code == 1 and "과제별 배치" in capsys.readouterr().err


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


def test_the_result_has_the_conditions_of_its_pictures(matrix, monkeypatch, tmp_path):
    """And the heights with all their decimals, because the pictures are judged with
    them."""
    known = matrix.conditions([53, 53, 50])
    assert known["table_mm"] == [1000, 600, 720] and known["aim_mm"] == [500, 220, 0]
    monkeypatch.setattr(matrix, "conditions", lambda fovy: {**known, "fovy_deg": fovy})
    size = [*matrix.pick.TASK["box_size_m"][:2], 0.0404]
    monkeypatch.setitem(matrix.pick.TASK, "box_size_m", size)
    out = tmp_path / "new/matrix.json"
    matrix.save(out, [53, 53, 50], [{"task": "bin_1"}], [])
    text = out.read_text(encoding="utf-8")
    result = json.loads(text)
    assert {name: result[name] for name in known} == known
    assert result["rows"] == [{"task": "bin_1"}] and '\n{"task": "bin_1"}\n' in text
    tiers = {task.name: task.tiers for task in matrix.TASKS}
    for task in result["tasks"]:
        tall = tiers[task["name"]]
        assert task["height_mm"] == (tall and pytest.approx(40.4 * tall, abs=1e-9))
    with pytest.raises(FileExistsError):  # it came while the pictures were drawn
        matrix.save(out, (53, 53, 50), [], [])
    assert out.read_text(encoding="utf-8") == text
