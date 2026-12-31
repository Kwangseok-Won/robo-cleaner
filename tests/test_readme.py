"""docs/README.md: it installs and runs as the front page says, and tells what is left.

The tests that start the robot need a rendering backend. The others run without it.
"""

import csv
import json
import os
import re
import shlex
import subprocess
import sys
import tomllib

import pytest

from robo_cleaner.config import ROOT


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


FRONT, GUIDE = read("README.md"), read("docs/README.md")
RUN = "uv run --locked python src/run.py "
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)


def block(text, language, start):
    """The one code block in this language that begins like this."""
    found = re.findall(rf"^```{language}\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    (one,) = [code for code in found if code.startswith(start)]
    return one


def table(text, heading):
    """The rows of the table with this first heading, as lists of cells."""
    whole = rf"^\| {heading} \|.*\n\|[-:| ]+\|\n((?:\|.*\n)+)"
    (rows,) = re.findall(whole, text, re.MULTILINE)
    cells = (row.strip("|").split("|") for row in rows.splitlines())
    return [[cell.strip() for cell in row] for row in cells]


def names(cell):
    """The files that a cell names."""
    return [name for name in re.findall(r"`([^`]+)`", cell) if "." in name]


def launch(directory, *options):
    return subprocess.run(
        [sys.executable, ROOT / "src/run.py", *options],
        cwd=directory,
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )


def left_in(directory):
    files = (path for path in directory.rglob("*") if path.is_file())
    return {path.relative_to(directory).as_posix() for path in files}


def states(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return [row["state"] for row in csv.DictReader(stream)]


def test_both_pages_install_in_the_same_way():
    steps = re.findall(r"^\d+\. .*?`([^`]+)`$", GUIDE, re.MULTILINE)
    assert steps == block(FRONT, "bash", "git clone ").splitlines()


def test_both_pages_name_the_locked_versions():
    packages = tomllib.loads(read("uv.lock"))["package"]
    found = {one["name"]: one["version"] for one in packages}
    line = f"`{found['mujoco']} {found['numpy']}`"
    assert line in FRONT and line in GUIDE
    assert f"MuJoCo {found['mujoco']}, NumPy {found['numpy']}" in GUIDE


def test_both_pages_run_the_same_episode():
    for language, start in (("bash", RUN), ("json", '{"seed": ')):
        assert block(FRONT, language, start) == block(GUIDE, language, start)


@render
def test_a_run_prints_and_leaves_what_the_guide_tells(tmp_path):
    options = shlex.split(block(GUIDE, "bash", RUN).removeprefix(RUN))
    process = launch(tmp_path, *options)
    assert process.returncode == 0, process.stderr
    line = json.loads(process.stdout)
    key, line["episode_id"] = line["episode_id"], "…"
    assert line == json.loads(block(GUIDE, "json", "{"))
    trace = block(GUIDE, "csv", "t_s,state\n")
    assert (tmp_path / "logs/run_200.csv").read_text(encoding="utf-8") == trace

    told = set()
    for file, what, _ in table(GUIDE, "파일"):
        path = file.strip("`").replace("<episode_id>", key)
        told |= {path + name for name in names(what)} if path[-1] == "/" else {path}
    assert left_in(tmp_path) == told


@render
@pytest.mark.parametrize(
    ("outcome", "options"),
    [
        ("success", ["--seed", "200"]),
        ("stop", ["--seed", "103"]),  # all bins are full
        ("failure", ["--seed", "200", "--error", "soft", "0.982"]),
        ("없음", ["--seed", "200", "--error", "nothing", "1"]),
    ],
)
def test_every_end_leaves_what_the_guide_tells(tmp_path, outcome, options):
    (row,) = [cells for cells in table(GUIDE, "`outcome`") if outcome in cells[0]]
    _, code, steps, verdict, photo = row
    process = launch(tmp_path, *options, "--condition", "layout")
    assert process.returncode == int(code), process.stderr
    if outcome == "없음":
        assert not process.stdout and "Episode error" in process.stderr
        return
    line = json.loads(process.stdout)
    assert line["outcome"] == outcome

    seen = states(tmp_path / f"logs/run_{options[1]}.csv")
    lines = block(GUIDE, "csv", "t_s,").split()
    whole = [line.split(",")[1] for line in lines[1:]]
    if outcome == "success":
        assert seen == whole and "`FINISH`까지" in steps
    elif outcome == "stop":
        assert seen == ["SELECT"] and "`SELECT`만" in steps
    else:
        assert seen[-1] == "FINISH" and seen[:-1] == whole[: len(seen) - 1]
        assert len(seen) < len(whole) and "멈춘 단계와 `FINISH`" in steps
    results = tmp_path / "logs/results.csv"
    count = len(results.read_text().splitlines()) - 1 if results.exists() else 0
    assert {"한 줄": 1, "없음": 0}[verdict] == count
    folder = tmp_path / "results/runs" / line["episode_id"]
    assert {"있음": True, "없음": False}[photo] is (folder / "settled.png").exists()
