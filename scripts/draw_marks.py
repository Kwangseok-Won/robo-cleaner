"""Draw the tables of scripts/compare_marks.py as one SVG file for two questions.

Above are strips of episodes, a cell each as in draw_eval.py: at every level those with
the present marks and those with fewer.
Below on the left are places of the camera from which something hides a floor pattern.
Below on the right is how far off the worst thing in a picture is for every camera.

A JSON file next to the tables names them and holds every word of the picture, so this
script has no text of its own. docs/demo/marks/figure.json is the example.

Usage (from the repository root):
    uv run --locked python scripts/draw_marks.py docs/demo/marks/figure.json \
        docs/img/fewer_marks.svg
"""

import argparse
import json
from html import escape
from pathlib import Path
from statistics import median

from draw_eval import (
    CELL,
    FONT,
    GAP,
    GRID,
    INK,
    MARGIN,
    MUTED,
    TOTAL,
    WIDTH,
    cell,
    draw_legend,
    field,
    hint,
    read,
    save,
    state,
    svg,
    text,
)

FIRST, COUNT = 326, 284  # first cell of a strip, column with the number of prints
STEP, HIGH = 42, 24  # of a field in the map of places
LINE = 30  # from one camera to the next
# More layouts with a hidden cell are darker. One hue, white for none.
SHADES = (
    (1, "#cce3fd"),
    (10, "#9dc8f7"),
    (25, "#519ced"),
    (50, "#2370cd"),
    (75, "#0e3d7e"),
)
SERIES = "#257de0", "#f47230"  # validated as a pair for all kinds of colour vision
SMALL = {"size": 12, "color": MUTED}


def draw_strips(figure, folder, top):
    """Episodes of every set of marks, with the number of prints that it needs."""
    parts, y, seeds = [], top, None
    parts.append(text(COUNT, y, figure["count"], anchor="middle", **SMALL))
    parts.append(text(FIRST, y, figure["cells"], **SMALL))
    y += 10
    for row in figure["rows"]:
        episodes = read(folder / row["table"])
        numbers = [episode["seed"] for episode in episodes]
        if seeds not in (None, numbers):
            raise ValueError(f"{row['table']} has other seeds than the line above it")
        seeds = numbers
        if "group" in row:  # the words above this line and those that follow
            parts.append(text(MARGIN, y + 16, row["group"], size=13, color=MUTED))
            y += 24
        step = (WIDTH - MARGIN - TOTAL - FIRST) / len(episodes)
        middle = y + CELL / 2 + 5
        parts.append(text(MARGIN, middle, row["name"]))
        parts.append(text(COUNT, middle, row["prints"], anchor="middle", weight=600))
        for number, episode in enumerate(episodes):
            x = FIRST + number * step
            parts.append(cell(x, y, step - GAP, CELL, state(episode), hint(episode)))
        good = sum(episode["all"] == "1" for episode in episodes)
        at = {"size": 17, "anchor": "end", "weight": 600}
        parts.append(text(WIDTH - MARGIN, middle + 1, f"{good}/{len(episodes)}", **at))
        y += CELL + 5
    return parts, y


def draw_places(figure, folder, x, top):
    """How many layouts have a hidden cell, for places ahead of the base and heights."""
    rows = [r for r in read(folder / figure["table"]) if r["wrist_deg"] == "90"]
    ahead = figure["ahead_m"]  # not every column of the table
    above = sorted({float(row["above_m"]) for row in rows}, reverse=True)
    hidden = {
        (float(r["ahead_m"]), float(r["above_m"])): int(r["hidden"]) for r in rows
    }
    left, y = x + 58, top + 46
    parts = []
    parts.append(text(left - 8, y - 8, figure["above"], anchor="end", **SMALL))
    for number, place in enumerate(ahead):
        at = left + (number + 0.5) * STEP - 1
        parts.append(text(at, y - 8, f"{1000 * place:.0f}", anchor="middle", **SMALL))
    for line, height in enumerate(above):
        row = y + line * HIGH
        words = f"{1000 * height:.0f}"
        parts.append(text(left - 8, row + 16, words, anchor="end", **SMALL))
        for number, place in enumerate(ahead):
            count = hidden[place, height]
            shade = [color for least, color in SHADES if count >= least]
            fill = shade[-1] if shade else "#ffffff"
            spot = left + number * STEP
            parts.append(
                f'<rect x="{spot}" y="{row}" width="{STEP - 2}" height="{HIGH - 2}"'
                f' rx="2" fill="{fill}" stroke="{GRID}"/>'
            )
            ink = "#ffffff" if len(shade) > 3 else INK if count else MUTED
            at = {"size": 12, "color": ink, "anchor": "middle"}
            parts.append(text(spot + STEP / 2 - 1, row + 15, count, **at))
    bottom = y + len(above) * HIGH
    parts.append(text(left, bottom + 16, figure["ahead"], **SMALL))
    for mark in figure["marks"]:
        spot = left + ahead.index(mark["ahead_m"]) * STEP
        row = y + above.index(mark["above_m"]) * HIGH
        parts.append(
            f'<rect x="{spot - 1}" y="{row - 1}" width="{STEP}" height="{HIGH}" rx="3"'
            f' fill="none" stroke="{INK}" stroke-width="2"/>'
        )
        name = {"size": 13, "anchor": "middle", "weight": 600}
        parts.append(text(spot + STEP / 2 - 1, y - 26, mark["name"], **name))
    return parts, bottom + 22


def worst_of(rows):
    """The largest error in every picture that the robot uses."""
    used = [row for row in rows if row["box_mm"] and not row["reason"]]
    return [max(map(float, (r["box_mm"], *r["bins_mm"].split()))) for r in used]


def lost(rows, figure):
    """With how many pictures the robot stops, those with an unread mark before the
    others. Or else in how many of all empty bins the floor was seen, if some are
    missing."""
    stops = [row for row in rows if row["reason"] or not row["box_mm"]]
    unread = [bool(row["unread"]) for row in stops]
    counts = {"unread": unread.count(True), "stopped": unread.count(False)}
    told = [figure[name].format(n, len(rows)) for name, n in counts.items() if n]
    found, empty = (sum(int(r[name]) for r in rows) for name in ("found", "empty_bins"))
    return told or [figure["found"].format(found, empty)] * (found < empty)


def draw_cameras(figure, folder, x, top):
    """Median and largest error for every camera. A line leads from one to the other."""
    ticks, (first, last) = figure["ticks_mm"], figure["seeds"]
    rows = [
        row
        for row in read(folder / figure["table"])
        if first <= int(row["seed"]) <= last
        and (row["condition"], row["phones"]) == ("camera", "1")
        and row["level"] == str(figure["level"])
    ]
    left, right = x + figure["name_px"], WIDTH - MARGIN - figure["unread_px"]
    scale = (right - left) / ticks[-1]
    parts, y, at = [], top + 46, left
    for number, series in enumerate(figure["series"]):
        parts.append(dot(at + 5, top + 6, 5, SERIES[number]))
        parts.append(text(at + 15, top + 10, series["name"], size=13, color=MUTED))
        at += 34 + 13 * len(series["name"])
    bottom = y + len(figure["rows"]) * LINE
    for value in ticks:
        spot = left + value * scale
        parts.append(field(spot, y - 4, 1, bottom - y + 4, GRID))
        parts.append(text(spot, y - 10, f"{value:g}", anchor="middle", **SMALL))
    for line, camera in enumerate(figure["rows"]):
        middle = y + (line + 0.5) * LINE
        parts.append(text(x, middle + 4, camera["name"], size=13))
        notes = []
        for number, series in enumerate(figure["series"]):
            pair = series["marks"], camera["camera"], series["table"]
            names = "marks", "camera", "table"
            own = [row for row in rows if tuple(map(row.get, names)) == pair]
            seeds = sorted(int(row["seed"]) for row in own)
            if own and seeds != [*range(first, last + 1)]:  # every layout, and once
                raise ValueError(f"{pair} has pictures of the seeds {seeds}")
            color, errors = SERIES[number], worst_of(own)
            level = middle + (number - (len(figure["series"]) - 1) / 2) * 8
            notes += [(color, words) for words in lost(own, figure)]
            if not errors:
                continue
            low, high = (left + scale * f(errors) for f in (median, max))
            if low > right:
                raise ValueError(f"{camera['camera']}: {median(errors):.2f} mm")
            title = f"{median(errors):.2f} / {max(errors):.2f} mm"
            end = dot(high, level, 4, color)
            if high > right:  # farther than the scale goes
                high, end = right, f'<path d="M{right} {level - 4}l6 4l-6 4z"/>'
                end = end.replace("/>", f' fill="{color}"/>')
            parts.append(
                f"<g><title>{title}</title>"
                f'<path d="M{low:.1f} {level}H{high:.1f}" stroke="{color}"'
                f' stroke-width="2" stroke-linecap="round"/>{end}</g>'
            )
        for place, (color, words) in enumerate(notes):  # there is room for two
            level = middle + 14 * (place - (len(notes) - 1) / 2)
            parts.append(dot(right + 12, level, 3, color))
            parts.append(text(right + 19, level + 4, words, **SMALL))
    for line, words in enumerate(figure["axis"], 1):
        parts.append(text(x, bottom + 16 * line, words, **SMALL))
    return parts, bottom + 16 * len(figure["axis"]) + 6


def dot(x, y, radius, color):
    return f'<circle cx="{x:.1f}" cy="{y}" r="{radius}" fill="{color}"/>'


def draw(path):
    figure, folder = json.loads(path.read_text(encoding="utf-8")), path.parent
    parts = [
        text(MARGIN, 34, figure["title"], size=19, weight=600),
        text(MARGIN, 57, figure["note"], size=13, color=MUTED),
    ]
    heading, note = {"size": 15, "weight": 600}, {"size": 13, "color": MUTED}
    more, y = draw_legend(figure["legend"], 84)
    parts += more
    for strips in figure["strips"]:
        parts.append(text(MARGIN, y + 22, strips["title"], **heading))
        parts.append(text(MARGIN, y + 41, strips["note"], **note))
        more, y = draw_strips(strips, folder, y + 62)
        parts += more
        y += 14
    y += 22
    ends = []
    for x, name, function in (
        (MARGIN, "places", draw_places),
        (figure["cameras"]["left_px"], "cameras", draw_cameras),
    ):
        own = figure[name]
        parts.append(text(x, y, own["title"], **heading))
        for line, words in enumerate(own["notes"], 1):
            parts.append(text(x, y + 19 * line, words, **note))
        more, end = function(own, folder, x, y + 19 * len(own["notes"]) + 22)
        parts += more
        ends.append(end)
    height = round(max(ends) + 12)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}"'
        f' width="{WIDTH}" height="{height}" font-family="{FONT}" role="img">\n'
        f"<title>{escape(figure['title'])}</title>\n"
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>\n'
        + "\n".join(parts)
        + "\n</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("figure", type=Path, help="JSON file with the words")
    parser.add_argument("out", type=svg, help="SVG file to write")
    args = parser.parse_args()
    save(args.out, draw(args.figure))


if __name__ == "__main__":
    main()
