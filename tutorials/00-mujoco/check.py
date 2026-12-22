"""Check that the lessons still say what the programs print.

    uv run --locked python tutorials/00-mujoco/check.py [lesson.md ...]

Every one-line command of a lesson that runs a program of this folder and is followed by
a text block is run again. The words must match and the numbers must agree within two
units of their last printed digit. A line with "..." stands for lines left out.
Every MJCF file must compile, and the Scenes inside lab.html must equal the files.
"""

import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from itertools import pairwise
from pathlib import Path

import mujoco

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parents[1]
PREFIX = f"uv run --locked python {FOLDER.relative_to(ROOT).as_posix()}/"
SKIP = "<!-- check: skip"
FENCE = re.compile(
    r"^(?:<!-- check: skip[^\n]*-->\n)?```(\w*)\n(.*?)^```$", re.MULTILINE | re.DOTALL
)
SCENE = re.compile(
    r'<script type="application/xml"[^>]*data-file="([^"]+)"[^>]*>(.*?)</script>',
    re.DOTALL,
)
NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?")


def examples(lesson):
    """Return the (command, expected text) pairs of one lesson."""
    blocks = list(FENCE.finditer(lesson.read_text(encoding="utf-8")))
    pairs = []
    for this, following in pairwise(blocks):
        command = this[2].strip()
        runs_here = this[1] == "bash" and command.startswith(PREFIX)
        if not runs_here or "\n" in command or following[1] != "text":
            continue
        if not this[0].startswith(SKIP):
            pairs.append((command, following[2]))
    return pairs


def same_line(expected, actual):
    if NUMBER.sub("#", expected).split() != NUMBER.sub("#", actual).split():
        return False
    for want, got in zip(NUMBER.findall(expected), NUMBER.findall(actual), strict=True):
        decimals = len(want.partition(".")[2]) if "e" not in want else 0
        slack = 2 * 10**-decimals if "." in want else 0
        if "e" in want:
            slack = abs(float(want)) * 0.5
        if abs(float(want) - float(got)) > slack * 1.0001:
            return False
    return True


def difference(expected, actual):
    """Return the first line that does not match, or None."""
    actual = actual.strip().splitlines()
    position = 0
    skipping = False
    for line in expected.strip().splitlines():
        if line.strip() == "...":
            skipping = True
            continue
        while position < len(actual) and not same_line(line, actual[position]):
            if not skipping:
                return f"expected {line!r}\n    but got  {actual[position]!r}"
            position += 1
        if position == len(actual):
            return f"missing {line!r}"
        position += 1
        skipping = False
    if position < len(actual) and not skipping:
        return f"extra line {actual[position]!r}"
    return None


def run(job):
    lesson, command, expected = job
    script, *arguments = command.removeprefix("uv run --locked python ").split()
    done = subprocess.run(
        [sys.executable, script, *arguments],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    if done.returncode:
        problem = done.stderr.strip().splitlines()[-1]
    else:
        problem = difference(expected, done.stdout)
    return f"{lesson.name}: {command.removeprefix(PREFIX)}", problem


def lab_scenes():
    """Return the Scenes that lab.html took from files, as {file name: text}."""
    page = FOLDER / "lab.html"
    if not page.exists():
        return {}
    found = SCENE.findall(page.read_text(encoding="utf-8"))
    return {name: unescape(text) for name, text in found}


def main():
    names = sys.argv[1:]
    lessons = sorted(FOLDER.glob("[0-9][0-9]-*.md"))
    if names:
        lessons = [FOLDER / Path(name).name for name in names]
    jobs = [(lesson, *pair) for lesson in lessons for pair in examples(lesson)]
    (ROOT / "logs").mkdir(exist_ok=True)  # a lesson writes there, the image lacks it
    problems = 0
    with ThreadPoolExecutor(4) as pool:
        for title, problem in pool.map(run, jobs):
            print("ok  " if problem is None else "FAIL", title)
            if problem is not None:
                print("   ", problem)
                problems += 1
    if not names:
        for file in sorted(FOLDER.glob("*.xml")):
            mujoco.MjModel.from_xml_path(str(file))
            print("ok   compiles", file.name)
        for name, text in lab_scenes().items():
            if (FOLDER / name).read_text(encoding="utf-8").strip() != text.strip():
                print("FAIL lab.html has another version of", name)
                problems += 1
    if problems or not jobs:
        sys.exit(f"{problems} problem(s), {len(jobs)} command(s) checked")
    print(f"PASS {len(jobs)} command(s)")


if __name__ == "__main__":
    main()
