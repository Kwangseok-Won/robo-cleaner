"""Put the rows of scripts/camera_matrix.py into the workbook, or compare the two.

"write" makes a new workbook from another one, the template. It replaces every value
that comes from the pictures, and the angles of view of the phones on the first sheet.
The look stays: fonts, colours, widths, filters, frozen panes, links, input rules and
print settings. A diagnosis gets the colours of the same word on the first sheet. The
recommendations, the field records and all other sentences stay as well, because people
wrote them. Compare them with the new rows afterwards. No file is written over.

"check" says for every column how many cells are equal, and lists the differences. It
also lists the sentences of the first sheet that have another angle of view than the
pictures. It ends with 1 when something differs.

Both stop when the first sheet tells other places of the lenses or other limits than
those of the pictures. Then somebody has to correct its sentences first.

Usage (from the repository root). Needs openpyxl, which the project does not install:
    uv run --no-project --with openpyxl==3.1.5 python scripts/camera_workbook.py \
        check results/matrix.json static/camera_matrix.xlsx
    uv run --no-project --with openpyxl==3.1.5 python scripts/camera_workbook.py \
        write results/matrix.json static/camera_matrix.xlsx results/camera_matrix.xlsx
"""

import argparse
import json
import math
import os
import re
import unicodedata
from collections import Counter
from copy import copy
from pathlib import Path
from zipfile import ZipFile

import openpyxl
from openpyxl.utils import range_boundaries

FIRST = 5  # row below the heads of all tables
PHONES = ("S8+", "S7 edge", "Grand Max")
ANGLE = r"({}\s+)[\d.]+°"  # of view, behind the name of a phone or in the next line

# The workbook is for readers of Korean. These are its sheets and its words.
GUIDE, ADVICE = "시작 안내", "과제별 배치"
LIGHTS, DETAILS, CHOICE = "광량 비교", "조합 상세", "수납장 선택"
KEYS = {LIGHTS: 6, DETAILS: 4, CHOICE: 2}  # columns that say what a row is about
SELECTED = ("T", "TD", "TDR")  # the arrangements of the other columns of CHOICE
NAMES = {  # of the tasks in scripts/camera_matrix.py
    "bins_3_tower": "수납장 3개 · 탑에서 집기",
    "bins_3_desk": "수납장 3개 · 상판에서 집기",
    "bins_2_desk": "수납장 2개 · 한 곳만 비움",
    "bin_1": "수납장 1개 · 기본 집기",
    "wrist_home": "손목 회전 · 원위치 또는 수납",
    "stack": "두 상자 · 그대로 쌓기",
    "wrist_stack": "손목 회전 · 돌려 쌓기",
    "roll_start": "탁자 굴리기 · 시작",
    "roll_90": "탁자 굴리기 · 90° 직후",
    "roll_180": "탁자 굴리기 · 180° 직후",
    "top_desk": "맨 위 상자 · 원위치와 옆 이동",
    "top_bin": "맨 위 상자 · 수납장에 넣기",
    "fourth_parallel": "4층 쌓기 · 평행 배치",
    "fourth_crossed": "4층 쌓기 · 교차 배치",
    "bridge_0": "쌍둥이 탑 · 다리 0°",
    "bridge_90": "쌍둥이 탑 · 다리 90°",
    "air_90": "공중 기울이기 · 90° 유지",
    "air_180": "공중 뒤집기 · 180° 유지",
}
DIAGNOSES = {
    "ok": "충족",
    "number": "번호",
    "pose": "자세",
    "floor": "격자",
    "height": "높이",
    "seen": "보임",
    "hidden": "가림",
}
# The numbers in braces are the limits with which the pictures were judged.
OFF = "재투영 오차 {error_px:g}px 초과"
TOO_HIGH = "추정 높이 {height_mm:g}mm 초과 이탈"
TROUBLE = {  # of a view other than the main one. Only the first two came up so far.
    "pose": "자세 기준 미달",
    "target": "대상 번호 누락",
    "rays": "대상 모서리의 시선 교점 미확인",
    "behind": "대상 모서리의 시선이 렌즈 뒤에서 교차",
    "corners": f"대상 모서리 {OFF}",
    "height": TOO_HIGH,
}
VIEWS = {"s8": "상부", "s7": "정면", "grand": "측면"}  # of scripts/bin_views.py
STOPS = {  # of that script. Any other stop keeps its own words.
    r"No empty bin": "빈자리 미확인",
    r"No reachable empty bin": "닿는 빈자리 없음",
    r"Missing marker IDs: \[(.+)\]": rf"{VIEWS['s8']} \1번 누락",
    r"missing markers \[(.+)\]": r"\1번 누락",
    r"Invalid camera pose|camera pose unavailable": "카메라 자세 미확인",
    r"Point behind the camera": "카메라 자세 미확인",
    r"Inconsistent (desk markers|corner projections)": OFF,
    r"Inconsistent marker (\d+)": rf"{VIEWS['s8']} \1번 크기 불일치",
    r"Ambiguous box height|Invalid box marker scale": "상자 높이 미확인",
    r"Unresolved viewing rays": "대상 모서리의 시선 교점 미확인",
    r"Unexpected box height": TOO_HIGH,
}
CHOSEN, STOPPED = "충족", "자세"  # a selection has the colours of these words
NO_HEIGHT, WATCHED = "해당 없음", "{}번 관찰"  # of a task that holds the box in the air


def reasons(row, target, limits):
    """Everything that speaks against an arrangement, the main view first."""
    if row["diagnosis"] == "hidden":
        return f"모든 카메라에서 {target}번 미검출"
    if row["diagnosis"] == "seen":
        return f"한 시점 이상에서 {target}번 검출"
    found = []
    if row["missing"]:
        found.append(f"주 시점에서 {', '.join(map(str, row['missing']))}번 누락")
    if row["error_px"] is None:
        few = not {1, 2, 3, 4}.isdisjoint(row["missing"])
        found.append("상판 기준점 부족" if few else "상판 자세 계산 실패")
    elif not row["placed"]:
        found.append(f"주 시점 {OFF.format(**limits)}")
    for number, (_, hidden, wrong) in row["floors"].items():
        if hidden:
            found.append(f"{number}번 바닥 {hidden}칸 가림")
        if wrong:
            found.append(f"{number}번 보이는 {wrong}칸 밝기 이탈")
    for view, problems in row["trouble"].items():
        found += [f"{view} {TROUBLE[name].format(**limits)}" for name in problems]
    if found:
        return " · ".join(found)
    if row["trouble"]:
        return "주 시점과 모든 높이 비교 충족"
    return "주 시점 관측 기준 충족"


def selection(value, limits):
    """The bin that scripts/bin_views.py proposed, or why it stopped."""
    if isinstance(value, int):
        return f"{value}번"
    name, _, rest = value.partition(": ")
    view, stop = (f"{VIEWS[name]} ", rest) if name in VIEWS else ("", value)
    for words, korean in STOPS.items():
        if match := re.fullmatch(words, stop):
            return f"중단 · {view}{match.expand(korean).format(**limits)}"
    return f"중단 · {value}"


def cells(row, name, target, limits):
    """One line of the sheet with all details."""
    floors = [f"{n}번 {c[0]}/{sum(c)}" for n, c in row.get("floors", {}).items()]
    heights = [
        f"{view} 입력 부족" if height is None else f"{view} {height}mm"
        for view, height in row.get("heights_mm", {}).items()
    ]
    return [
        name,
        len(row["places"]),
        row["places"],
        row["light"],
        DIAGNOSES[row["diagnosis"]],
        row["main"],
        " ".join(map(str, row.get("missing", ()))) or None,
        None if row["error_px"] is None else round(row["error_px"], 3),
        "\n".join(floors) or None,
        "\n".join(heights) or None,
        reasons(row, target, limits),
        selection(row["selected"], limits) if "selected" in row else None,
    ]


def level(head):
    """The light that a head names: 5% as words, or 0.05 that Excel shows as 5%."""
    share = str(head).removesuffix("%")
    return float(share) if share == str(head) else float(share) / 100


def told_places(result, guide):
    """What the first sheet calls every place, if the lenses were there."""
    names, told = {}, {}
    for row in guide["A8:G11"]:
        code, name, u, v, h, _, down = (cell.value for cell in row)
        names[code], told[code] = name, [u, v, h, float(str(down).removesuffix("°"))]
    for code, place in result["places"].items():
        if told.get(code) != place:
            raise ValueError(f"{GUIDE}: {code} is at {told.get(code)}, not at {place}")
    limits, sentence = result["limits"], str(guide["A23"].value)
    for words in (f"{limits['error_px']:g}픽셀", f"±{limits['height_mm']:g}mm"):
        if words not in sentence:
            raise ValueError(f"{GUIDE}!A23 does not tell the limit {words}")
    return names


def tables(result, book):
    """All lines of the three sheets that come from the pictures."""
    places = told_places(result, book[GUIDE])
    # The rows may stand in any order, and two tasks may need the same markers. So the
    # names tell which row belongs to which task. Compare what else it says.
    advice = book[ADVICE].iter_rows(min_row=FIRST, values_only=True)
    advice = [row for row in advice if any(value is not None for value in row)]
    names = [NAMES[task["name"]] for task in result["tasks"]]
    if sorted(names) != sorted(str(row[0]) for row in advice):
        raise ValueError(f"The tasks of {ADVICE} are not those of the pictures")
    told = {row[0]: row[4:6] for row in advice}  # height and markers
    for name, task in zip(names, result["tasks"], strict=True):
        numbers = " ".join(map(str, task["needed"]))
        known = task["height_mm"], numbers
        if task["height_mm"] is None:
            known = NO_HEIGHT, WATCHED.format(numbers)
        if told[name] != known:
            raise ValueError(f"{name} is not the task {task['name']}")
    # The light of every column. The head tells it, and not the order.
    heads = [cell.value for cell in book[LIGHTS][FIRST - 1]][KEYS[LIGHTS] :]
    while heads and heads[-1] is None:  # a cell behind them may only have a look
        heads.pop()
    levels = list(map(level, heads))
    details, lights, choice = [], {}, {}
    targets = {task["name"]: task["target"] for task in result["tasks"]}
    for row in result["rows"]:
        name = NAMES[row["task"]]
        line = cells(row, name, targets[row["task"]], result["limits"])
        details.append(line)
        code, light, word, chosen = line[2], line[3], line[4], line[-1]
        stands = [places[letter] for letter in code] + ["·"] * (3 - len(code))
        key = name, len(code), code, *stands
        found = lights.setdefault(key, {})
        if light in found:
            raise ValueError(f"{name}, {code}: {light:g} has two diagnoses")
        found[light] = word
        if chosen:
            choice.setdefault((name, light), {})[code] = chosen
    for key, found in lights.items():
        if sorted(found) != sorted(levels):
            text = f"{key[0]}, {key[2]}: diagnoses for {', '.join(map(str, found))}"
            raise ValueError(f"{text}, and not for {', '.join(map(str, heads))}")
    for (name, light), found in choice.items():
        if found.keys() != set(SELECTED):
            text = f"{name}, {light}: selections for {', '.join(found)}"
            raise ValueError(f"{text}, and not for {', '.join(SELECTED)}")
    return {
        LIGHTS: [[*key, *map(found.get, levels)] for key, found in lights.items()],
        DETAILS: details,
        CHOICE: [[*key, *map(found.get, SELECTED)] for key, found in choice.items()],
    }


def check(result, book):
    """Compare cell by cell, and the angles of view in the sentences. The value is
    whether all of them are equal."""
    same = True
    for cell, text in other_angles(result["fovy_deg"], book):
        print(f"{GUIDE}!{cell.coordinate}: {cell.value!r} -> {text!r}")
        same = False
    for phone in untold(book):
        print(f"No angle of view behind the name {phone}")
        same = False
    for title, lines in tables(result, book).items():
        sheet, equal, different = book[title], Counter(), []
        if fault := beside(sheet, lines):
            print(f"{title}: {fault}")
            same = False
        for number, line in enumerate(lines, start=FIRST):
            for column, value in enumerate(line, start=1):
                cell = sheet.cell(number, column)
                if cell.value == value:
                    equal[column] += 1
                else:
                    different.append((cell.coordinate, cell.value, value))
        print(f"{title}: {len(lines)} rows, {len(different)} different cells")
        for column in range(1, len(lines[0]) + 1):
            head = " ".join(str(sheet.cell(FIRST - 1, column).value).split())
            share = f"{equal[column]} of {len(lines)} equal"
            print(f"  {share:22} {equal[column] / len(lines):8.2%}  {head}")
        for coordinate, old, new in different:
            print(f"    {coordinate}: {old!r} -> {new!r}")
        same &= not different
    return same


def rows_of(sheet):
    """How many rows say what they are about. A note below them has one cell only."""
    keys = {"max_col": KEYS[sheet.title], "values_only": True}
    return sum(None not in row for row in sheet.iter_rows(min_row=FIRST, **keys))


def beside(sheet, lines):
    """What a table has beside these lines, or an empty text.

    Its filter has to begin with the heads and to take all columns and rows. A row that
    it leaves out would stay when somebody looks for one kind of them.
    """
    if rows_of(sheet) != len(lines):
        return f"{rows_of(sheet)} rows instead of {len(lines)}"
    head, taken = FIRST - 1, sheet.auto_filter.ref
    whole = 1, head, len(lines[0]), head + len(lines)
    if taken is None or range_boundaries(taken) != whole:
        return f"its filter takes {taken}, not all of its {len(lines)} rows"
    return ""


def wide(text):
    """Width of a text in half-width letters."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def fill(result, book):
    """Replace all values that come from the pictures."""
    look = {row[0].value: row[0]._style for row in book[GUIDE]["A15:A21"]}
    for title, lines in tables(result, book).items():
        sheet = book[title]
        # The rest would keep the values of the template.
        if fault := beside(sheet, lines):
            raise ValueError(f"{title}: {fault}")
        for number, line in enumerate(lines, start=FIRST):
            old = [cell.value for cell in sheet[number][: KEYS[title]]]
            if old != line[: KEYS[title]]:
                raise ValueError(f"{title}, row {number} is about something else")
            for column, value in enumerate(line, start=1):
                cell = sheet.cell(number, column)
                cell.value = value
                if title == CHOICE and column > KEYS[title]:
                    word = STOPPED if value.startswith("중단") else CHOSEN
                    cell._style = copy(look[word])
                elif value in look:
                    cell._style = copy(look[value])
            if title == DETAILS:  # room for the reasons, 43 half-width letters a line
                room = 6 + 17 * math.ceil(wide(line[10]) / 43)
                sheet.row_dimensions[number].height = max(39, room)
            # Excel hid it for the old value. It does not look again by itself.
            sheet.row_dimensions[number].hidden = False
        sheet.auto_filter.filterColumn = []


def with_angles(text, fovy):
    """A sentence with the angles of view of these phones behind their names."""
    for phone, angle in zip(PHONES, fovy, strict=True):
        text = re.sub(ANGLE.format(re.escape(phone)), rf"\g<1>{angle:g}°", text)
    return text


def untold(book):
    """The phones without an angle of view behind their name. It cannot be compared."""
    cells = (cell for row in book[GUIDE].iter_rows() for cell in row)
    text = "|".join(str(cell.value) for cell in cells)
    return [
        phone for phone in PHONES if not re.search(ANGLE.format(re.escape(phone)), text)
    ]


def other_angles(fovy, book):
    """Every sentence with another angle of view, and how it should be. Only the first
    sheet tells the assumed ones. A field record may have a measured one."""
    for cell in (cell for row in book[GUIDE].iter_rows() for cell in row):
        if isinstance(cell.value, str):
            text = with_angles(cell.value, fovy)
            if text != cell.value:
                yield cell, text


def tell_angles(fovy, book):
    """Change the angles of view in the sentences about the phones. Print them."""
    if lost := untold(book):
        raise ValueError(f"No angle of view behind the name {', '.join(lost)}")
    for cell, text in list(other_angles(fovy, book)):
        print(f"{GUIDE}!{cell.coordinate}: {cell.value!r} -> {text!r}")
        cell.value = text


def keep_merged(book):
    """openpyxl drops the look of all merged cells but the first. Give it back."""
    for sheet in book:
        for area in sheet.merged_cells.ranges:
            first, *others = (cell for row in sheet[area.coord] for cell in row)
            for cell in others:
                cell._style = copy(first._style)


def drawings(path):
    """The parts of a workbook that openpyxl would drop: pictures, charts and shapes."""
    kinds = "xl/media/", "xl/charts/", "xl/drawings/drawing"
    with ZipFile(path) as parts:
        return [name for name in parts.namelist() if name.startswith(kinds)]


def save(book, out):
    """Write a new file. Whatever is there stays, also when it came a moment ago."""
    stream = out.open("xb")
    try:
        with stream:
            book.save(stream)
    except BaseException:  # the disk is full, for example
        out.unlink()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("check", "write"))
    parser.add_argument("result", type=Path, help="JSON of scripts/camera_matrix.py")
    parser.add_argument("book", type=Path, help="workbook to compare or to fill in")
    parser.add_argument("out", type=Path, nargs="?", help="the new workbook")
    args = parser.parse_args()
    if (args.action == "write") != (args.out is not None):
        parser.error("write needs a path for the new workbook, check does not")
    if args.out and args.out.suffix.lower() != ".xlsx":
        parser.error("The new workbook has to end in .xlsx")
    if args.out and os.path.lexists(args.out):  # it may have field records by now
        parser.error(f"{args.out} is there. Give the new workbook another name")
    if args.out and (lost := drawings(args.book)):
        parser.error(f"{args.book} has {', '.join(lost)}, which would be lost")
    result = json.loads(args.result.read_text(encoding="utf-8"))
    book = openpyxl.load_workbook(args.book)
    try:
        if args.action == "check":
            return 0 if check(result, book) else 1
        fill(result, book)
        tell_angles(result["fovy_deg"], book)
    except ValueError as fault:  # one of the two has to be corrected by somebody
        parser.exit(1, f"{fault}\n")
    keep_merged(book)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save(book, args.out)
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
