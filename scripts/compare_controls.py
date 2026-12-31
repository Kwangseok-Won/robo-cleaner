"""Compare controllers that drove the same episodes: counts, tests and a picture.

Every table of scripts/eval30.py shows one controller under one condition. A JSON file
beside the folders of the controllers names them and holds every word of the picture, so
this script has no text of its own. docs/demo/robust/figure.json is an example.

A layout without an empty bin is left out: there the robot has to stop before it moves,
whatever drives its arm. The intervals are Wilson's for 95 %. The test is McNemar's,
exact and for both directions. It looks at what only one of two controllers kept.

Usage (from the repository root):
    uv run --locked python scripts/compare_controls.py docs/demo/robust/figure.json
    uv run --locked python scripts/compare_controls.py docs/demo/robust/figure.json \
        --out docs/img/robust_control.svg
"""

import argparse
import json
from collections import Counter
from functools import cache
from html import escape
from itertools import count
from math import comb, sqrt
from pathlib import Path
from statistics import NormalDist

import bin_errors
import multi_bin as bins
from draw_eval import FONT, GRID, MARGIN, MUTED, WIDTH, read, save, svg, text
from draw_learning import line
from eval30 import CHECKS, kind
from pick_batch import planned

Z = NormalDist().inv_cdf(0.975)
SOON = bin_errors.SETUP["soon_s"]  # seconds after a push
NAME, CONTROL, TOTAL = 196, 128, 76  # columns: condition, controller and count
TOP, ROW, APART, LEVEL = 112, 17, 14, 25  # LEVEL: percent between two lines
V10, STEADY = "#f47230", "#257de0"  # the colour of what drives the arm


def interval(kept, total):
    """Two shares. In 95 of 100 such studies the true one lies between them."""
    share, more = kept / total, Z * Z / total
    middle = share + more / 2
    half = Z * sqrt(share * (1 - share) / total + more / (4 * total))
    return (middle - half) / (1 + more), (middle + half) / (1 + more)


def chance(gained, lost):
    """How often two equally good controllers would differ at least as much as here."""
    differ = gained + lost
    tail = sum(comb(differ, k) for k in range(min(gained, lost) + 1))
    return min(1.0, 2 * tail / 2**differ)


def look(control):
    """Colour of the controller, and whether its dot is full: with a network on top."""
    words = control.split()
    steady = "steady" in words or words == ["learned"]  # which stands on that one
    return STEADY if steady else V10, "learned" in words


@cache
def moves():
    """The first plan of any layout. The stages and their times are always the same."""
    return next(job.moves for job in map(planned, count()) if job is not None)


@cache
def step_s():
    """The seconds of one step of the physics, the same in every scene."""
    return bins.pick.load_spec(bins.pick.ROOT / "scenes/top_box.xml").option.timestep


class Study:
    """The tables of all controllers under all conditions, with the same layouts."""

    def __init__(self, path):
        self.words = json.loads(path.read_text(encoding="utf-8"))
        self.controls = {c["folder"]: c for c in self.words["controls"]}
        self.conditions = {c["table"]: c for c in self.words["conditions"]}
        self.rows, layouts, codes, errors, ways = {}, None, set(), set(), set()
        for table in self.conditions:
            found = set()
            for folder, control in self.controls.items():
                where = path.parent / folder / f"{table}.csv"
                rows = read(where)
                own = {row["seed"]: (row["full_bins"], row["asked"]) for row in rows}
                if len(own) < len(rows) or (layouts and own != layouts):
                    raise ValueError(f"{where} has other layouts than the first table")
                layouts = own
                # Neither the parts of a controller nor the errors have an order.
                names = {frozenset(row.get("control", "").split()) for row in rows}
                if names != {frozenset(control["control"].split())}:
                    raise ValueError(f"{where} shows another controller")
                codes |= {row["code"] for row in rows}
                ways |= {row["condition"] for row in rows}
                for words in {row["error"] for row in rows}:
                    sizes = bin_errors.sizes(bin_errors.read(words.split()))
                    found.add(frozenset(sizes.items()))
                self.rows[table, folder] = {row["seed"]: row for row in rows}
            if len(found) > 1 or found & errors:
                raise ValueError(f"The tables {table} have other errors than one alone")
            errors |= found
        if len(codes) > 1:
            raise ValueError(f"The tables come from different code: {sorted(codes)}")
        (self.code,) = codes
        if len(ways) > 1:
            raise ValueError(f"The tables come from different --condition: {ways}")
        # The tables do not tell when a push came. That follows from this setting.
        now = bin_errors.SETUP["push_s"]
        if (then := self.words.get("push_s", now)) != now:
            raise ValueError(f"push_s was {then} for these tables and is {now} now")
        self.seeds = list(layouts)
        self.counted = [seed for seed, (_, asked) in layouts.items() if asked]
        if not self.counted:
            raise ValueError("None of these layouts has an empty bin")

    def kept(self, table, folder):
        """The layouts that count and whose episode kept every requirement."""
        rows = self.rows[table, folder]
        return {seed for seed in self.counted if rows[seed]["all"] == "1"}

    def pair(self, table, one, other):
        """What only the second kept, what only the first kept, and the chance."""
        first, second = self.kept(table, one), self.kept(table, other)
        gained, lost = len(second - first), len(first - second)
        return gained, lost, chance(gained, lost)

    def lost(self, table, folder):
        """The rows of the other layouts that count."""
        kept = self.kept(table, folder)
        rows = self.rows[table, folder]
        return [rows[seed] for seed in self.counted if seed not in kept]

    def faults(self, table, folder):
        """Stage and reason of the episodes that were lost, the most common first."""
        found = []
        for row in self.lost(table, folder):
            checks = {name: int(row[name] or 1) for name in CHECKS}
            found.append((row["stage"] or "the end", kind(row | checks)))
        return Counter(found).most_common()

    def after_push(self, table, folder):
        """The seconds from the push to the end of every lost episode that has one.

        None for an episode that broke off with an error: nobody knows when it ended.
        The push begins with a step of the physics, not at the moment that was drawn.
        """
        found, dt = [], step_s()
        for row in self.lost(table, folder):
            error = bin_errors.read(row["error"].split())
            push = bin_errors.prepare(int(row["seed"]), *error).push
            if push is not None:
                first, _ = push(moves()).steps(dt)
                end = row["elapsed_s"] and round(float(row["elapsed_s"]) / dt)
                found.append(round((end - first) * dt, 9) if end else None)
        return found

    def not_as_asked(self):
        """Episodes that are left out although the robot did not stop as it should.

        A stop for another reason is no movement, and nobody knows about an error.
        """
        out = [seed for seed in self.seeds if seed not in self.counted]
        for (table, folder), rows in self.rows.items():
            for seed in out:
                row = rows[seed]
                if row["all"] != "1":
                    what = {
                        "stop": f"STOP FOR ANOTHER REASON ({row['reason']})",
                        "error": f"ERROR ({row['reason']})",
                    }.get(row["outcome"], "NO STOP")
                    yield f"{what} in seed {seed} of {folder}/{table}.csv"


def report(study):
    """Every number of the comparison as lines of text."""
    total, out = len(study.counted), len(study.seeds) - len(study.counted)
    yield (
        f"Seeds {study.seeds[0]}-{study.seeds[-1]}: {total} episodes count,"
        f" {out} more have no empty bin"
    )
    if study.code == "unknown" or study.code.endswith("+"):
        yield f"Code {study.code} is no commit. It may differ between the tables"
    yield from study.not_as_asked()
    for table, condition in study.conditions.items():
        yield f"\n{condition['name']} · {table}"
        for folder in study.controls:
            kept = len(study.kept(table, folder))
            low, high = (round(100 * share) for share in interval(kept, total))
            why = "; ".join(
                f"{count} x {reason} in {stage}"
                for (stage, reason), count in study.faults(table, folder)
            )
            yield f"  {folder:16} {kept:3}  {low:3}-{high:3} %  {why}".rstrip()
            if found := study.after_push(table, folder):
                times = [time for time in found if time is not None]
                soon = sum(0 <= time <= SOON for time in times)
                more = f", {len(found) - len(times)} more at an unknown time"
                yield (
                    f"{soon:26} of {len(times)} lost within {SOON} s after the push"
                    f"{more if len(times) < len(found) else ''}"
                )
        for one, other in study.words["pairs"]:
            gained, lost, p = study.pair(table, one, other)
            yield f"  {one} -> {other}: +{gained} -{lost}, p = {p:.2g}"


def mark(x, y, color, filled):
    """A full dot with a white ring around it, or a hollow one that is as large."""
    inside, edge, radius = (color, "#ffffff", 6) if filled else ("#ffffff", color, 4)
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" fill="{inside}"'
        f' stroke="{edge}" stroke-width="2"/>'
    )


def draw(path):
    """Four dots with their intervals for every condition, one below the other."""
    study = Study(path)
    words, total = study.words, len(study.counted)
    left, right = MARGIN + NAME + CONTROL, WIDTH - MARGIN - TOTAL
    scale = (right - left) / 100
    parts, y = [], TOP
    for table, condition in study.conditions.items():
        if "above" in condition:  # a heading over the conditions that follow
            y += 16
            parts.append(text(MARGIN, y, condition["above"], size=13, color=MUTED))
            y += 20
        strong = 600 if condition.get("decides") else 400
        parts.append(text(MARGIN, y + 5, condition["name"], weight=strong))
        if "more" in condition:
            parts.append(text(MARGIN, y + 22, condition["more"], size=12, color=MUTED))
        for folder, control in study.controls.items():
            color, full = look(control["control"])
            kept = len(study.kept(table, folder))
            low, high = (100 * share for share in interval(kept, total))
            at = left + scale * 100 * kept / total
            hint = f"{condition['name']} · {control['name']}: {kept}/{total}"
            parts += [
                f"<g><title>{escape(f'{hint}, {low:.0f}-{high:.0f} %')}</title>",
                line([(left + scale * low, y), (left + scale * high, y)], color, 2),
                mark(at, y, color, full) + "</g>",
                text(left - 14, y + 4, control["name"], size=12, anchor="end"),
                text(WIDTH - MARGIN, y + 5, f"{kept}/{total}", anchor="end"),
            ]
            y += ROW
        y += APART
    bottom = y - APART - 2
    axis = []
    for percent in range(0, 101, LEVEL):
        x = left + scale * percent
        axis.append(line([(x, TOP - 14), (x, bottom)], GRID, 1))
        for height in (TOP - 20, bottom + 16):
            label = f"{percent}%"
            axis.append(text(x, height, label, size=12, color=MUTED, anchor="middle"))
    head = [
        text(MARGIN, 34, words["title"], size=19, weight=600),
        text(MARGIN, 57, words["note"], size=13, color=MUTED),
    ]
    height = round(bottom + 32)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}"'
        f' width="{WIDTH}" height="{height}" font-family="{FONT}" role="img">\n'
        f"<title>{escape(words['title'])}</title>\n"
        f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>\n'
        + "\n".join([*head, *axis, *parts])
        + "\n</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("figure", type=Path, help="JSON file with the words")
    parser.add_argument("--out", type=svg, help="SVG file to write as well")
    args = parser.parse_args()
    for words in report(Study(args.figure)):
        print(words)
    if args.out:
        save(args.out, draw(args.figure))


if __name__ == "__main__":
    main()
