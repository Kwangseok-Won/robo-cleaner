"""Draw the tables of scripts/eval30.py as an SVG file: one cell per episode.

A JSON file next to the tables names them and holds every word of the picture, so this
script has no text of its own. docs/demo/day12/figure.json is an example.

Usage (from the repository root):
    uv run --locked python scripts/draw_eval.py docs/demo/day12/figure.json \
        docs/img/eval_day12.svg
"""

import argparse
import csv
import json
from html import escape
from pathlib import Path
from uuid import uuid4

WIDTH, MARGIN, NAME, TOTAL = 960, 24, 190, 74  # NAME: left column, TOTAL: right one
CELL, GAP, ROW = 26, 2, 24  # height of a cell, space around it, thickness of a bar
INK, MUTED, GRID, PLAIN = "#191919", "#666666", "#e7e7e7", "#d5d5d5"
BAR = "#4a7fb5"
# Colour, sign on it and colour of the sign. The sign keeps the meaning without colour.
LOOKS = {
    "pass": ("#0aac23", "circle", "#ffffff"),
    "right_stop": (PLAIN, "square", INK),
    "wrong_stop": ("#fbb315", "square", INK),
    "farther": ("#fbb315", "arrow", INK),
    "fail": ("#dc3c3d", "cross", "#ffffff"),
}
FONT = "'Noto Sans KR', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif"


def read(path):
    """The lines of a table. One that was cut off would show another result."""
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for number, row in enumerate(rows, 1):
        whole = None not in row and None not in row.values()
        if not whole or row.get("all", "0") not in ("0", "1"):
            raise ValueError(f"Episode {number} of {path} is damaged")
    return rows


def state(row):
    """What a cell shows. A stop is right only when no bin can be used."""
    if row["outcome"] == "stop":
        return "right_stop" if row["all"] == "1" else "wrong_stop"
    if row["outcome"] == "success" and row["chosen"] == "0":
        return "farther"
    return "pass" if row["all"] == "1" else "fail"


def hint(row):
    """The words under the mouse pointer. A success that does not count says why."""
    why = row["reason"]
    if row["outcome"] == "success" and state(row) == "fail":
        why = " ".join(name for name in row if name[:2] == "R-" and row[name] == "0")
    return f"{row['seed']}  {row['outcome']}  {why}".strip()


def text(x, y, words, *, size=14, color=INK, anchor="start", weight=400):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}"'
        f' text-anchor="{anchor}" font-weight="{weight}">{escape(str(words))}</text>'
    )


def field(x, y, width, height, fill, corner=0):
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height}"'
        f' rx="{corner}" fill="{fill}"/>'
    )


def cell(x, y, width, height, name, words):
    """A coloured field with its sign. The words appear under the mouse pointer."""
    fill, sign, ink = LOOKS[name]
    a, b, r = x + width / 2, y + height / 2, min(width, height) / 5
    d = 2 * r
    shape = {
        "circle": f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{r:.1f}"/>',
        "square": (f'<path d="M{a - r:.1f} {b - r:.1f}h{d:.1f}v{d:.1f}h-{d:.1f}z"/>'),
        "arrow": (
            f'<path d="M{a - r:.1f} {b:.1f}h{d:.1f}'
            f'm-{r:.1f} -{r:.1f}l{r:.1f} {r:.1f}l-{r:.1f} {r:.1f}"/>'
        ),
        "cross": (
            f'<path d="M{a - r:.1f} {b - r:.1f}l{d:.1f} {d:.1f}'
            f'm0 -{d:.1f}l-{d:.1f} {d:.1f}"/>'
        ),
    }[sign]
    return (
        f"<g><title>{escape(words)}</title>{field(x, y, width, height, fill, 3)}"
        f'<g fill="none" stroke="{ink}" stroke-width="2">{shape}</g></g>'
    )


def draw_cells(rows, top):
    """One line of cells for every table, with the number of good episodes."""
    parts, y = [], top
    seeds = [[episode["seed"] for episode in row["episodes"]] for row in rows]
    numbered = [line for line, row in enumerate(rows) if row.get("seeds")]
    for line, row in enumerate(rows):
        # A reader looks for the numbers below the cells, or else for the last ones.
        near = next((n for n in numbered if n >= line), [line, *numbered][-1])
        if seeds[line] != seeds[near]:
            raise ValueError(f"{row['table']} has other seeds than the figure shows")
        episodes = row["episodes"]
        if row.get("space"):
            y += 14
        step = (WIDTH - 2 * MARGIN - NAME - TOTAL) / len(episodes)
        parts.append(text(MARGIN, y + CELL / 2 + 5, row["name"]))
        for number, episode in enumerate(episodes):
            x = MARGIN + NAME + number * step
            parts.append(cell(x, y, step - GAP, CELL, state(episode), hint(episode)))
        good = sum(episode["all"] == "1" for episode in episodes)
        right = WIDTH - MARGIN
        score = f"{good}/{len(episodes)}"
        parts.append(
            text(right, y + CELL / 2 + 6, score, size=17, anchor="end", weight=600)
        )
        if row.get("seeds"):  # the numbers below this line of cells
            for number in range(0, len(episodes), 5):
                x = MARGIN + NAME + (number + 0.5) * step - GAP / 2
                seed = episodes[number]["seed"]
                parts.append(
                    text(x, y + CELL + 15, seed, size=12, color=MUTED, anchor="middle")
                )
            y += 16
        y += CELL + 5
    return parts, y


def draw_legend(words, y):
    parts, x = [], MARGIN + NAME
    for name, meaning in words.items():
        parts.append(cell(x, y - 13, 16, 16, name, meaning))
        parts.append(text(x + 22, y, meaning, size=13, color=MUTED))
        x += 40 + sum(13 if ord(letter) > 0x1100 else 7 for letter in meaning)
    return parts, y + 14


def draw_bars(episodes, items, top):
    """Episodes that keep each requirement. A blank in the table is not counted."""
    parts, y = [], top
    room = WIDTH - 2 * MARGIN - NAME - TOTAL
    for column, name in items:
        counted = [episode[column] == "1" for episode in episodes if episode[column]]
        length = room * sum(counted) / len(counted)
        left, right = MARGIN + NAME, WIDTH - MARGIN
        score = f"{sum(counted)}/{len(counted)}"
        parts += [
            text(MARGIN, y + 16, name),
            field(left, y, room, ROW, GRID),
            field(left, y, length, ROW, BAR),
            text(right, y + 17, score, size=15, anchor="end", weight=600),
        ]
        y += ROW + 6
    return parts, y


def draw(path):
    figure = json.loads(path.read_text(encoding="utf-8"))
    rows = [
        {**row, "episodes": read(path.parent / row["table"])} for row in figure["rows"]
    ]
    parts = [
        text(MARGIN, 34, figure["title"], size=19, weight=600),
        text(MARGIN, 57, figure["note"], size=13, color=MUTED),
    ]
    more, y = draw_legend(figure["legend"], 88)
    parts += more
    more, y = draw_cells(rows, y)
    parts += more
    if "bars" in figure:
        bars = figure["bars"]
        parts.append(text(MARGIN, y + 34, bars["title"], size=15, weight=600))
        more, y = draw_bars(read(path.parent / bars["table"]), bars["items"], y + 48)
        parts += more
    height = round(y + 14)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}"'
        f' width="{WIDTH}" height="{height}" font-family="{FONT}" role="img">\n'
        f"<title>{escape(figure['title'])}</title>\n"
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>\n'
        + "\n".join(parts)
        + "\n</svg>\n"
    )


def svg(name):
    """The name of a drawing. It never replaces a table or the words of a figure."""
    path = Path(name)
    if path.suffix.lower() != ".svg":
        raise argparse.ArgumentTypeError(f"{name} does not end in .svg")
    return path


def save(path, drawing):
    """Put a new file in the place of the old one, which stays when the disk is full.

    When the name was a link, the file behind it stays as it is.
    """
    new = path.with_name(f"{path.name}.{uuid4()}")
    try:
        with new.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(drawing)
        new.replace(path)
    finally:
        new.unlink(missing_ok=True)
    print(f"Wrote {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("figure", type=Path, help="JSON file with the words")
    parser.add_argument("out", type=svg, help="SVG file to write")
    args = parser.parse_args()
    save(args.out, draw(args.figure))


if __name__ == "__main__":
    main()
