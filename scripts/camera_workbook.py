"""Put the rows of scripts/camera_matrix.py into the workbook, or compare the two.

The script answers for every cell that comes from the pictures or from the settings: the
tables with their heads, and all sentences that have a number of them. Their words are
in static/camera_matrix.toml.

"write" puts these cells into a copy of another workbook, the template. The look stays:
fonts, colours, widths, filters, frozen panes, links, input rules and print settings. A
diagnosis gets the colours of the same word on the first sheet. The recommendations, the
field records and the notes below the tables stay as well, because people wrote them.
Compare them with the new rows afterwards. No file is written over.

"check" lists every cell that is different. It ends with 1 when there is one.

Usage (from the repository root):
    uv run --locked python scripts/camera_workbook.py \
        check results/matrix.json static/camera_matrix.xlsx
    uv run --locked python scripts/camera_workbook.py \
        write results/matrix.json static/camera_matrix.xlsx results/camera_matrix.xlsx
"""

import argparse
import io
import json
import math
import re
import tomllib
import unicodedata
from collections import Counter
from copy import copy
from pathlib import Path
from zipfile import ZipFile

import new_file
import openpyxl
from openpyxl.utils import range_boundaries
from openpyxl.utils.cell import coordinate_to_tuple

from robo_cleaner.config import ROOT

WORDS = tomllib.loads((ROOT / "static/camera_matrix.toml").read_text("utf-8"))
SHEETS = WORDS["sheets"]
FIRST = 5  # row below the heads of all tables
PHONES = "S8+", "S7 edge", "Grand Max"
SELECTED = "T", "TD", "TDR"  # the columns with a selected bin


def say(table, key, **values):
    return WORDS[table][key].format(**values)


def reasons(row, target, limits):
    """Everything that speaks against an arrangement, the main view first."""
    if row["diagnosis"] in ("hidden", "seen"):
        return say("reasons", row["diagnosis"], target=target)
    found = []
    if row["missing"]:
        numbers = ", ".join(map(str, row["missing"]))
        found.append(say("reasons", "missing", numbers=numbers))
    if row["error_px"] is None:
        few = not {1, 2, 3, 4}.isdisjoint(row["missing"])
        found.append(say("reasons", "few" if few else "no_pose"))
    elif not row["placed"]:
        found.append(say("reasons", "off", **limits))
    for number, (_, hidden, wrong) in row["floors"].items():
        if hidden:
            found.append(say("reasons", "covered", number=number, count=hidden))
        if wrong:
            found.append(say("reasons", "dim", number=number, count=wrong))
    for view, problems in row["trouble"].items():
        told = (say("trouble", name, **limits) for name in problems)
        found += [say("reasons", "other", view=view, trouble=one) for one in told]
    if found:
        return " · ".join(found)
    return say("reasons", "all_fit" if row["trouble"] else "main_fits")


def selection(value, limits):
    """The bin that scripts/bin_views.py proposed, or why it stopped."""
    if isinstance(value, int):
        return say("cells", "bin", number=value)
    name, _, rest = value.partition(": ")
    known = name in WORDS["views"]
    view, stop = (f"{WORDS['views'][name]} ", rest) if known else ("", value)
    why = value
    for words, own in WORDS["stops"].items():
        if match := re.fullmatch(words, stop):
            why = view + match.expand(own).format(**limits)
    return say("cells", "stop", why=why)


def line_of(row, name, target, limits):
    """One line of the sheet with all details."""
    floors = [
        say("cells", "floor", number=number, fits=counts[0], all=sum(counts))
        for number, counts in row.get("floors", {}).items()
    ]
    heights = [
        say("cells", "no_height" if height is None else "height", view=view, mm=height)
        for view, height in row.get("heights_mm", {}).items()
    ]
    return [
        name,
        len(row["places"]),
        row["places"],
        row["light"],
        WORDS["diagnoses"][row["diagnosis"]],
        row["main"],
        " ".join(map(str, row.get("missing", ()))) or None,
        None if row["error_px"] is None else round(row["error_px"], 3),
        "\n".join(floors) or None,
        "\n".join(heights) or None,
        reasons(row, target, limits),
        selection(row["selected"], limits) if "selected" in row else None,
    ]


def stands(result):
    """What the tables call every place: its side, and how far down it looks."""
    return {
        code: f"{WORDS['places'][code]} {down:g}°"
        for code, (*_, down) in result["places"].items()
    }


def facts(result):
    """The numbers in the sentences, as they were for these pictures."""
    places, sides, rows = result["places"], result["table_mm"], result["rows"]
    lights = {row["light"] for row in rows}
    angles = zip(PHONES, result["fovy_deg"], strict=True)
    times = "\N{MULTIPLICATION SIGN}"
    return {
        "tasks": len(result["tasks"]),
        "arrangements": len({row["places"] for row in rows}),
        "lights": len(lights),
        "table": f" {times} ".join(f"{side:,g}" for side in sides),
        "aim": ", ".join(f"{value:g}" for value in result["aim_mm"]),
        "angles": ", ".join(f"{phone} {angle:g}°" for phone, angle in angles),
        "picture": times.join(map(str, result["picture_px"])),
        "smaller": times.join(map(str, result["selection_px"])),
        "outside": places["D"][1] - sides[1],  # beyond the far edge
        "raised": places["D"][2] - places["F"][2],
        **stands(result),
        **result["limits"],
    }


def tables(result):
    """The three tables that come from the pictures, each with its heads."""
    names, details, lights, choice = stands(result), [], {}, {}
    targets = {task["name"]: task["target"] for task in result["tasks"]}
    for row in result["rows"]:
        name = WORDS["tasks"][row["task"]]
        line = line_of(row, name, targets[row["task"]], result["limits"])
        details.append(line)
        code, light, word, chosen = line[2], line[3], line[4], line[-1]
        absent = [WORDS["cells"]["absent"]] * (len(PHONES) - len(code))
        key = name, len(code), code, *(names[place] for place in code), *absent
        lights.setdefault(key, {})[light] = word
        if chosen:
            choice.setdefault((name, light), {})[code] = chosen
    levels = sorted({row["light"] for row in result["rows"]})
    if len(details) != len(lights) * len(levels):
        raise ValueError("Not every arrangement has one diagnosis for every light")
    if any(found.keys() != set(SELECTED) for found in choice.values()):
        raise ValueError(f"Not every light has a selection for {', '.join(SELECTED)}")
    heads = WORDS["heads"]
    return {
        "lights": [
            [*heads["lights"], *(f"{light:.0%}" for light in levels)],
            *([*key, *map(found.get, levels)] for key, found in lights.items()),
        ],
        "details": [heads["details"], *details],
        "choice": [
            heads["choice"],
            *([*key, *map(found.get, SELECTED)] for key, found in choice.items()),
        ],
    }


def advised(result, sheet):
    """What the rows with the recommendations tell of their tasks and places. A person
    has chosen their order and the arrangement in the second column."""
    rows = {}
    for row in range(FIRST, sheet.max_row + 1):
        if name := sheet.cell(row, 1).value:
            rows.setdefault(name, []).append(row)
    names = [WORDS["tasks"][task["name"]] for task in result["tasks"]]
    if rows.keys() != set(names) or any(len(found) > 1 for found in rows.values()):
        raise ValueError(f"The tasks of {sheet.title} are not those of the pictures")
    places = stands(result)
    for name, task in zip(names, result["tasks"], strict=True):
        ((row,), height) = rows[name], task["height_mm"]
        numbers = " ".join(map(str, task["needed"]))
        if height is None:
            height = WORDS["cells"]["no_target"]
            numbers = say("cells", "watched", numbers=numbers)
        code = str(sheet.cell(row, 2).value)
        if code not in {row["places"] for row in result["rows"]} or len(code) > 2:
            raise ValueError(f"{sheet.title}: nobody knows the arrangement {code}")
        told = [places[place] for place in code] + [WORDS["cells"]["unused"]]
        for column, value in enumerate((*told[:2], height, numbers), start=3):
            yield (row, column), value


def answers(result, book):
    """Every cell that this script answers for, by sheet: {(row, column): value}."""
    known = facts(result)
    told = {
        sheet: {
            coordinate_to_tuple(place): text.format(**known)
            for place, text in WORDS["sentences"][sheet].items()
        }
        for sheet in SHEETS
    }
    lines = {"advice": [WORDS["heads"]["advice"]], **tables(result)}
    for sheet, table in lines.items():
        for row, line in enumerate(table, start=FIRST - 1):
            told[sheet] |= {(row, i): value for i, value in enumerate(line, start=1)}
    told["advice"] |= dict(advised(result, book[SHEETS["advice"]]))
    guide = told["guide"]
    for row, code in enumerate("TFDR", start=8):
        *place, down = result["places"][code]
        line = [code, known[code], *place, place[-1] + result["table_mm"][2]]
        for column, value in enumerate((*line, f"{down:g}°"), start=1):
            guide[row, column] = value
    for row, word in enumerate(WORDS["diagnoses"].values(), start=15):
        guide[row, 1] = word
    return told


def beside(sheet, told):
    """What a sheet has beside the cells that the script answers for, or an empty text.

    On the first sheet that is a number which nobody compares. Below a table it is a row
    of an earlier measurement. A note has one cell only.
    """
    if sheet.title == SHEETS["guide"]:
        names = "|".join(map(re.escape, PHONES))
        for cell in (cell for row in sheet.iter_rows() for cell in row):
            words = re.sub(rf"{names}|^\d\d ", "", str(cell.value))  # a sheet has one
            if (cell.row, cell.column) not in told and re.search(r"\d", words):
                return f"nobody compares the number in {cell.coordinate}: {cell.value}"
        return ""
    last, right = map(max, zip(*told, strict=True))
    for row in sheet.iter_rows(min_row=last + 1, values_only=True):
        if sum(value is not None for value in row) > 1:
            return f"there is a row below those of the pictures: {row[:4]}"
    # Some rows would stay when somebody looks for one kind of them.
    if (taken := sheet.auto_filter.ref) is None:
        return "it has no filter"
    if range_boundaries(taken) != (1, FIRST - 1, right, last):
        return f"its filter takes {taken}, not all of its {last - FIRST + 1} rows"
    return ""


def check(result, book):
    """Compare cell by cell. The value is whether all of them are equal."""
    same = True
    for name, told in answers(result, book).items():
        sheet, columns, lines = book[SHEETS[name]], Counter(), []
        if fault := beside(sheet, told):
            lines.append(fault)
        for place, value in told.items():
            cell = sheet.cell(*place)
            if cell.value != value:
                columns[cell.column_letter] += 1
                lines.append(f"{cell.coordinate}: {cell.value!r} -> {value!r}")
        count = ", ".join(f"{number} in {name}" for name, number in columns.items())
        print(f"{sheet.title}: {len(told)} cells, different: {count or 0}")
        for line in lines:
            print(f"    {line}")
        same &= not lines
    return same


def wide(text):
    """Width of a text in half-width letters."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def fill(result, book):
    """Replace all cells that this script answers for."""
    guide = book[SHEETS["guide"]]
    known = answers(result, book)
    for name, told in known.items():
        sheet = book[SHEETS[name]]
        if fault := beside(sheet, told):
            raise ValueError(f"{sheet.title}: {fault}")
        for place, value in told.items():
            sheet.cell(*place).value = value
        if name == "guide":  # its cells have the colours of the diagnoses
            look = {
                guide.cell(row, 1).value: guide.cell(row, 1) for row in range(15, 22)
            }
            continue
        for place, value in told.items():
            row, column = place
            if row < FIRST:
                continue
            word = value
            if name == "choice" and column > 2:  # the bin fits, or there is none
                fits = (
                    value.partition(" ")[0] != say("cells", "stop", why="").split()[0]
                )
                word = WORDS["diagnoses"]["ok" if fits else "pose"]
            if word in look:
                sheet.cell(*place)._style = copy(look[word]._style)
            if name == "details" and column == 11:
                # Room for the reasons, 43 half-width letters a line
                room = 6 + 17 * math.ceil(wide(value) / 43)
                sheet.row_dimensions[row].height = max(39, room)
            # Excel hid it for the old value. It does not look again by itself.
            sheet.row_dimensions[row].hidden = False
        sheet.auto_filter.filterColumn = []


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
    if args.out and new_file.is_taken(args.out):  # it may have field records by now
        parser.error(f"{args.out} is there. Give the new workbook another name")
    if args.out and (lost := drawings(args.book)):
        parser.error(f"{args.book} has {', '.join(lost)}, which would be lost")
    result = json.loads(args.result.read_text(encoding="utf-8"))
    book = openpyxl.load_workbook(args.book)
    try:
        if args.action == "check":
            return 0 if check(result, book) else 1
        fill(result, book)
    except (KeyError, ValueError) as fault:  # somebody has to correct one of the two
        parser.exit(1, f"{fault}\n")
    keep_merged(book)
    whole = io.BytesIO()
    book.save(whole)
    new_file.save(args.out, whole.getvalue())
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
