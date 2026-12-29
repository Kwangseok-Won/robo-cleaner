"""Draw days of operation as an SVG file: results, sharpness and the place of the fault.

Reads the tables of scripts/eval30.py and of scripts/watch_pictures.py. A JSON file next
to them names them and holds every word of the picture, so this script has no text of
its own. docs/demo/day16/figure.json is an example.

Usage (from the repository root):
    uv run --locked python scripts/draw_ops.py docs/demo/day16/figure.json \
        docs/img/ops_day16.svg
    uv run --locked python scripts/draw_ops.py docs/demo/day16/figure.json \
        results/ops/ops.svg --tables results/ops
"""

import argparse
import json
from html import escape
from math import inf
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
    NAME,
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

LEFT = MARGIN + NAME
PLOT = 130  # height of 100 percent
APART = 14  # of the names beside the lines
REST, WORST, ALARM = "#c4c4c4", "#2a78d6", "#8a8a8a"
SHADES = ("#0d366b", "#256abf", "#5598e7", "#9ec5f4", "#cde2fb", "#f4f4f4")  # low first
TILE = (46, 26)
COLUMNS = "ABCDEFGH"  # and rows 1 to 6, as in a picture of 640 x 480


def measured(row, name):
    """A share of the usual sharpness."""
    value = float(row[name] or "nan")
    if not 0 <= value < inf:
        raise ValueError(f"{name} of episode {row['episode_id']} is no share")
    return value


def share(row, tile):
    """None where the usual pictures do not all show a print."""
    return measured(row, tile) if row[tile] else None


def line(points, color, width):
    path = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return f'<path d="M{path}" fill="none" stroke="{color}" stroke-width="{width}"/>'


def rule(x1, y1, x2, y2, color, dash):
    return (
        f'<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="{color}"'
        f' stroke-dasharray="{dash}"/>'
    )


def draw_strip(name, episodes, y, step, start=0):
    """One cell for every episode, with the number of good ones. None leaves a gap."""
    parts, done = [text(MARGIN, y + CELL / 2 + 5, name)], [e for e in episodes if e]
    for number, episode in enumerate(episodes, start):
        if episode is None:
            continue
        x = LEFT + number * step
        parts.append(cell(x, y, step - GAP, CELL, state(episode), hint(episode)))
    score = f"{sum(episode['all'] == '1' for episode in done)}/{len(done)}"
    at = {"size": 17, "anchor": "end", "weight": 600}
    return [*parts, text(WIDTH - MARGIN, y + CELL / 2 + 6, score, **at)]


def draw_lines(pictures, tiles, worst, words, top, step):
    """The sharpness of every tile. The one that fell most has a colour."""
    bottom = top + PLOT * 1.1

    def height(value):
        return bottom - PLOT * min(value, 1.1)  # a print may come out sharper as well

    parts = [text(MARGIN, top + 26, words["sharpness"])]
    for value in (0, 0.5, 1):
        y = height(value)
        parts.append(field(LEFT, y, len(pictures) * step, 1, GRID))
        at = {"size": 12, "color": MUTED, "anchor": "end"}
        parts.append(text(LEFT - 8, y + 4, f"{value:.0%}", **at))
    for tile in [*(t for t in tiles if t != worst), worst]:
        points = [
            (LEFT + (n + 0.5) * step - GAP / 2, height(share(row, tile)))
            for n, row in enumerate(pictures)
        ]
        marked = tile == worst
        parts.append(line(points, WORST if marked else REST, 2 if marked else 1))
    parts += [
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{WORST}"/>' for x, y in points
    ]
    right, y = LEFT + len(pictures) * step + 6, height(words["alarm"])
    parts.append(rule(LEFT, y, right - 6, y, ALARM, "3 4"))
    rest, own = height(1), points[-1][1]
    fixed = {"rest_name": rest, "alarm_name": max(y, rest + APART)}
    beside = (at + side for at in fixed.values() for side in (-APART, APART))
    free = [  # places for the third name, which may leave its line
        place
        for place in (own, *beside)
        if all(abs(place - at) > APART - 1 for at in fixed.values())
    ]
    fixed["worst_name"] = min(free, key=lambda place: abs(place - own))
    for tag, at in fixed.items():
        parts.append(text(right, at + 4, words[tag], size=12, color=MUTED))
    return parts, bottom


def draw_map(pictures, tiles, worst, words, top):
    """Where in the picture the prints got soft. An empty tile shows no print."""
    width, height = TILE
    columns = sorted({tile[0] for tile in words["tiles"]})
    parts = [text(MARGIN, top + 20, words["map"])]
    small = {"size": 11, "color": MUTED}
    for number, column in enumerate(columns):
        x = LEFT + (number + 0.5) * width - 1
        parts.append(text(x, top - 5, column, anchor="middle", **small))
    for row in range(6):
        y = top + row * height + 17
        parts.append(text(LEFT - 8, y, row + 1, anchor="end", **small))
    for name in words["tiles"]:
        x, y = LEFT + columns.index(name[0]) * width, top + (int(name[1]) - 1) * height
        value = median(share(row, name) for row in pictures) if name in tiles else None
        shade = None
        if value is not None:  # by the printed number, so 60 % is not among 50 to 59 %
            shade = min(max(round(value * 100) // 10 - 4, 0), 5)
        fill = "#ffffff" if shade is None else SHADES[shade]
        parts.append(
            f'<rect x="{x}" y="{y}" width="{width - 2}" height="{height - 2}" rx="2"'
            f' fill="{fill}" stroke="{GRID}"/>'
        )
        if value is not None:
            ink = "#ffffff" if shade < 3 else INK
            at = {"size": 12, "color": ink, "anchor": "middle"}
            at["weight"] = 600 if name == worst else 400
            parts.append(text(x + width / 2 - 1, y + 17, f"{value:.0%}", **at))
    side = LEFT + len(columns) * width + 20
    for number, words_ in enumerate(words["reading"]):
        parts.append(text(side, top + 20 + 24 * number, words_, size=13, color=MUTED))
    return parts, top + 6 * height


def repeated(episodes, rows, earlier=()):
    """The rows in the order of the episodes, None where a layout did not run again.

    No row may be one of these or of the earlier episodes, which ran before the repair.
    """
    old = {episode["episode_id"] for episode in (*earlier, *episodes)} | {""}
    new = {row["episode_id"] for row in rows}
    if old & new or len(new) < len(rows) or any(row["error"] for row in rows):
        raise ValueError("The last table does not show new episodes without an error")
    layouts = [(episode["condition"], episode["seed"]) for episode in episodes]
    again = {(row["condition"], row["seed"]): row for row in rows}
    if len(again) < len(rows) or not again.keys() <= set(layouts):
        raise ValueError("The last table has a layout twice or one of its own")
    return [again.pop(layout, None) for layout in layouts]


def draw(path, folder=None):
    """The words of a JSON file with the tables beside it, or with those of a folder."""
    figure = json.loads(path.read_text(encoding="utf-8"))
    words, folder = figure["words"], folder or path.parent
    days, per_day = [read(folder / name) for name in figure["days"]], figure["per_day"]
    if any(len(table) % per_day for table in days):
        raise ValueError(f"A day has fewer than {per_day} episodes")
    pictures = read(folder / figure["pictures"])
    episodes = [episode for table in days for episode in table]
    if [e["episode_id"] for e in episodes] != [p["episode_id"] for p in pictures]:
        raise ValueError("The tables do not show the same episodes")
    low = [measured(row, "pair_share") < words["alarm"] for row in pictures]
    if low != [row["state"] == "BLURRED" for row in pictures]:
        limit = f"{words['alarm']:.0%}"
        raise ValueError(f"The pictures were judged by another limit than {limit}")
    change = len(days[0])
    words["tiles"] = [name for name in pictures[0] if name[1:].isdecimal()]
    if words["tiles"] != [
        f"{column}{row}" for row in range(1, 7) for column in COLUMNS
    ]:
        raise ValueError("The map has room for 8 by 6 tiles only")
    tiles = [name for name in words["tiles"] if pictures[0][name]]
    if any([t for t in words["tiles"] if row[t]] != tiles for row in pictures):
        raise ValueError("The pictures do not show the same prints")
    worst = min(tiles, key=lambda t: median(share(row, t) for row in pictures[change:]))
    words["worst_name"] = words["worst_name"].format(worst)
    step = (WIDTH - 2 * MARGIN - NAME - TOTAL) / len(episodes)
    if step < 3 * GAP:
        raise ValueError(f"There is no room for {len(episodes)} episodes")
    if [len(table) // per_day for table in days] != figure["days_each"]:
        planned = " and ".join(map(str, figure["days_each"]))
        raise ValueError(f"The words are about {planned} days, but the tables are not")

    parts = [
        text(MARGIN, 34, figure["title"], size=19, weight=600),
        text(MARGIN, 57, figure["note"], size=13, color=MUTED),
    ]
    more, y = draw_legend(figure["legend"], 88)
    parts += more
    first = y
    parts += draw_strip(words["results"], episodes, y, step)
    for day in range(len(episodes) // per_day):
        x = LEFT + (day + 0.5) * per_day * step - GAP / 2
        at = {"size": 12, "color": MUTED, "anchor": "middle"}
        parts.append(text(x, y + CELL + 16, words["day"].format(day + 1), **at))
    more, y = draw_lines(pictures, tiles, worst, words, y + CELL + 26, step)
    x = LEFT + change * step - GAP / 2
    parts += [*more, rule(x, first - 4, x, y, "#dc3c3d", "5 4")]
    more, y = draw_map(pictures[change:], tiles, worst, words, y + 36)
    parts += more
    rows = read(folder / figure["again"])
    again = repeated(episodes[change:], rows, episodes[:change])
    parts += draw_strip(words["again"], again, y + 22, step, change)
    height = round(y + 22 + CELL + 18)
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
    parser.add_argument(
        "--tables", type=Path, help="folder with the tables, else that of the JSON file"
    )
    args = parser.parse_args()
    save(args.out, draw(args.figure, args.tables))


if __name__ == "__main__":
    main()
