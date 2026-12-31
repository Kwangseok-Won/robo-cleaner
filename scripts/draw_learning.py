"""Draw the learning curves of scripts/learn_correction.py as an SVG file.

One field for every controller that the network stands on, one line for every run: how
many more of the same arms it keeps than that controller alone, while it learns. A JSON
file next to the tables names them and holds every word of the picture, so this script
has no text of its own.

Usage (from the repository root):
    uv run --locked python scripts/draw_learning.py models/correction/figure.json \
        docs/img/learning.svg
"""

import argparse
import csv
import json
from html import escape
from pathlib import Path

from draw_eval import FONT, GRID, INK, MARGIN, MUTED, WIDTH, save, svg, text

LEFT, APART = 44, 36  # for the numbers beside the axis, and between two fields
TOP, HEIGHT = 98, 230
CHOSEN, OTHER = "#257de0", "#ababab"


def read(path):
    """Turn, millions of steps and how many more were kept, for every exam of a run."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["exam"]]
    if not rows:
        raise ValueError(f"{path} has no exam")
    return [
        (
            int(row["turn"]),
            int(row["steps"]) / 1e6,
            int(row["gained"]) - int(row["lost"]),
        )
        for row in rows
    ]


def line(points, color, width, more=""):
    path = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    return (
        f'<path d="M{path}" fill="none" stroke="{color}" stroke-width="{width}"'
        f' stroke-linejoin="round" stroke-linecap="round"{more}/>'
    )


def draw_field(field, runs, words, box, ends):
    """The curves of one controller. ends: most steps, lowest and highest number."""
    (left, width), (last, low, high) = box, ends
    bottom, scale = TOP + HEIGHT, HEIGHT / (high - low)

    def place(steps, more):
        return left + width * steps / last, bottom - scale * (more - low)

    parts = [text(left, TOP - 16, field["name"], size=15, weight=600)]
    quiet = {"size": 12, "color": MUTED}
    for more in range(low, high + 1, words["step"]):
        x, y = place(0, more)
        if more:
            parts.append(line([(x, y), (left + width, y)], GRID, 1))
        sign = "+" if more > 0 else "\N{MINUS SIGN}" if more < 0 else ""
        parts.append(text(x - 8, y + 4, f"{sign}{abs(more)}", anchor="end", **quiet))
    for steps in range(int(last) + 1):
        x, _ = place(steps, low)
        parts.append(text(x, bottom + 18, steps, anchor="middle", **quiet))
    x, y = place(0, 0)
    parts.append(
        line([(x, y), (left + width, y)], MUTED, 1.5, ' stroke-dasharray="6 4"')
    )
    parts.append(text(left + width, y + 17, field["alone"], anchor="end", **quiet))
    for name in sorted(runs, key=lambda name: name == field["chosen"]):
        own = name == field["chosen"]
        points = [place(0, 0), *(place(steps, more) for _, steps, more in runs[name])]
        hint = f"{Path(name).stem}: {runs[name][-1][2]:+}"
        parts.append(f"<g><title>{escape(hint)}</title>")
        parts.append(line(points, CHOSEN if own else OTHER, 2) + "</g>")
        if own:
            ((_, steps, more),) = (p for p in runs[name] if p[0] == field["turn"])
            x, y = place(steps, more)
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{CHOSEN}"'
                ' stroke="#ffffff" stroke-width="2"/>'
            )
            at = {"size": 13, "weight": 600, "anchor": "middle"}
            parts.append(text(x, y - 12, f"{more:+}", **at))
    return parts


def draw(path):
    figure = json.loads(path.read_text(encoding="utf-8"))
    fields, words = figure["fields"], figure["words"]
    runs = [{name: read(path.parent / name) for name in f["runs"]} for f in fields]
    last = max(points[-1][1] for field in runs for points in field.values())
    ends = last, *figure["range"]
    width = (WIDTH - 2 * MARGIN - (len(fields) - 1) * APART) / len(fields)
    parts = [
        text(MARGIN, 34, figure["title"], size=19, weight=600),
        text(MARGIN, 57, figure["note"], size=13, color=MUTED),
    ]
    for number, (field, curves) in enumerate(zip(fields, runs, strict=True)):
        box = MARGIN + LEFT + number * (width + APART), width - LEFT
        parts += draw_field(field, curves, words, box, ends)
    y = TOP + HEIGHT + 44
    parts.append(text(MARGIN + LEFT, y, words["steps"], size=13, color=MUTED))
    x = MARGIN + LEFT + (WIDTH - 2 * MARGIN + APART) / 2  # from the middle on
    for color, name in ((CHOSEN, words["chosen"]), (OTHER, words["others"])):
        parts.append(line([(x, y - 4), (x + 22, y - 4)], color, 2))
        parts.append(text(x + 30, y, name, size=13, color=INK))
        x += 60 + sum(13 if ord(letter) > 0x1100 else 7 for letter in name)
    height = y + 20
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
