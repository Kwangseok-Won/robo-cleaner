"""Write where the tower and the bins stand for every seed of the stored evaluations.

The evaluation page draws them. The numbers come from Python, so JavaScript cannot
repeat them. docs/web_pages.md

Usage (from the repository root):
    uv run --locked python scripts/record_layouts.py
"""

import csv
import json
from math import degrees

import bin_layout
from eval30 import asked

from robo_cleaner.config import ROOT

TABLES = "docs/demo/day1[234]/*.csv"
OUTPUT = ROOT / "web/pages/src/eval/layouts.json"


def place(x, y, heading):
    """Metres and degrees, as fine as a person could read them."""
    return [round(x, 5), round(y, 5), round(degrees(heading), 3)]


def layouts():
    """Every seed once. The tables must have the same full bins and the same answer."""
    found = {}
    for table in sorted(ROOT.glob(TABLES)):
        with table.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            layout = bin_layout.draw(int(row["seed"]))
            full, answer = " ".join(map(str, layout.occupied)), asked(layout)
            if (row["full_bins"], row["asked"]) != (full, " ".join(map(str, answer))):
                raise RuntimeError(f"Seed {row['seed']} of {table} is another layout")
            found[row["seed"]] = {
                "tower": place(*layout.tower),
                "bins": {number: place(*at) for number, at in layout.bins.items()},
                "stored": {number: place(*at) for number, at in layout.stored.items()},
            }
    return dict(sorted(found.items()))


def main():
    # A line for every seed, so a change of one layout is a change of one line.
    lines = [
        f"{json.dumps(seed)}: {json.dumps(layout, separators=(',', ':'))}"
        for seed, layout in layouts().items()
    ]
    text = "{\n" + ",\n".join(lines) + "\n}\n"
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(len(lines), "layouts")


if __name__ == "__main__":
    main()
