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
from datetime import datetime
from itertools import groupby

import cv2
import numpy as np
import pytest

from robo_cleaner.config import ROOT

with pytest.MonkeyPatch.context() as patch:
    patch.syspath_prepend(ROOT / "scripts")
    import bin_layout


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


FRONT, GUIDE = read("README.md"), read("docs/README.md")
RUN = "uv run --locked python src/run.py "
SHOW = "import mujoco, numpy; print(mujoco.__version__, numpy.__version__)"
SAME = "--seed", "200", "--condition", "layout"
FAIL = "--error", "soft", "0.982"  # then the box turns, and the arm stops
MISS = "--error", "height", "0.02"  # then the jaws close above the box, twice
# A Wayland desktop is found in XDG_RUNTIME_DIR, even without WAYLAND_DISPLAY.
SCREENS = "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "MUJOCO_GL"
render = pytest.mark.skipif(
    sys.platform == "linux" and not (os.getenv("MUJOCO_GL") or os.getenv("DISPLAY")),
    reason="Requires a MuJoCo rendering backend",
)
linux = pytest.mark.skipif(sys.platform != "linux", reason="Others have a display")


def section(text, heading):
    """What stands below the heading that begins like this, up to the next one."""
    whole = rf"^## {heading}[^\n]*\n(.*?)^## "
    (one,) = re.findall(whole, text, re.MULTILINE | re.DOTALL)
    return one


def block(text, language, start):
    """The first code block in this language that begins like this."""
    found = re.findall(rf"^```{language}\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)
    return next(code for code in found if code.startswith(start))


def command(text, start):
    """The command that begins like this. A page may tell it more than once."""
    (one,) = set(re.findall(rf"`({start} [^`]+)`", text))
    return one


def table(text, heading):
    """The rows of the table with this first heading, as lists of cells."""
    whole = rf"^\| {heading} \|.*\n\|[-:| ]+\|\n((?:\|.*\n)+)"
    (rows,) = re.findall(whole, text, re.MULTILINE)
    cells = (row.strip("|").split("|") for row in rows.splitlines())
    return [[cell.strip() for cell in row] for row in cells]


def row_of(outcome):
    """What the guide says of this end, without its name."""
    columns = "종료 코드 | `logs/run_<시드>.csv` | `logs/results.csv` | `settled.png` |"
    assert f"| `outcome` | {columns}\n" in GUIDE
    (row,) = [r for r in table(GUIDE, "`outcome`") if r[0].startswith(f"{outcome} · ")]
    return row[1:]


def names(cell):
    """The files that a cell names."""
    return [name for name in re.findall(r"`([^`]+)`", cell) if "." in name]


def told_files(key, seed):
    """Every file that the guide names, as this episode has to call it."""
    told = set()
    for file, what, _ in table(GUIDE, "파일"):
        path = file.strip("`").replace("<episode_id>", key)
        told |= {path + name for name in names(what)} if path[-1] == "/" else {path}
    return {path.replace("run_200.csv", f"run_{seed}.csv") for path in told}


def new_terminal(**settings):
    """Nothing in it helps a machine without a display. Only these settings are made."""
    kept = {name: value for name, value in os.environ.items() if name not in SCREENS}
    return kept | settings


def launch(directory, *options, **others):
    return subprocess.run(
        [sys.executable, ROOT / "src/run.py", *options],
        cwd=directory,
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=120,
        **others,
    )


def printed(process):
    """The result is one line. Whoever reads it line by line can rely on that."""
    (line,) = process.stdout.splitlines()
    return json.loads(line)


def left_in(directory):
    """The files, with what is in them."""
    files = (path for path in directory.rglob("*") if path.is_file())
    return {path.relative_to(directory).as_posix(): path.read_bytes() for path in files}


def photographs(files, folder):
    """When each photograph of this episode was taken. All of them can be looked at."""
    listed = json.loads(files[f"{folder}episode.json"])["photos"].values()
    times = {f"results/runs/{one['path']}": one["sim_time_s"] for one in listed if one}
    assert times.keys() == {name for name in files if name.endswith(".png")}
    for name in times:
        image = cv2.imdecode(np.frombuffer(files[name], np.uint8), cv2.IMREAD_COLOR)
        assert image is not None and image.std() > 0, name
    return {name.removeprefix(folder): time for name, time in times.items()}


def rows_of(path):
    """The rows of a table that is there. Its heading and empty lines do not count."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def events_of(directory):
    lines = (directory / "logs/events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_the_repository_refuses_what_a_run_leaves():
    """The two folders, a file that would take their place, and the log of MuJoCo."""
    assert "**`logs/`와 `results/`는 Git에 올리지 않습니다.**" in GUIDE
    hook = r"- id: no-run-files\n(?: {8}.*\n)*? {8}files: '(.+)'"
    (refused,) = re.findall(hook, read(".pre-commit-config.yaml"))
    left = {file.strip("`") for file, *_ in table(GUIDE, "파일")}
    for path in {*left, "logs", "results", "Logs/run_200.csv", "mujoco_log.txt"}:
        assert re.search(refused, path), path
    for path in ("docs/demo/day11/logs/results.csv", "logs.md", "results_1.csv"):
        assert not re.search(refused, path), path


def test_both_pages_install_in_the_same_way():
    lines = section(GUIDE, "설치")
    steps = re.findall(r"^\d+\. [^`]*`([^`]+)`", lines, re.MULTILINE)
    assert steps == block(FRONT, "bash", "git clone ").splitlines()


def test_both_pages_name_the_locked_versions():
    packages = tomllib.loads(read("uv.lock"))["package"]
    found = {one["name"]: one["version"] for one in packages}
    both = found["mujoco"], found["numpy"]
    for page in (FRONT, GUIDE):
        assert "`{} {}`".format(*both) in page
    told = re.findall(
        r"^- Python (\S+), MuJoCo (\S+), NumPy (\S+?)[.,] ", GUIDE, re.MULTILINE
    )
    assert told == [(read(".python-version").strip(), *both)]
    # The last step of the installation shows them.
    *_, check = block(FRONT, "bash", "git clone ").splitlines()
    assert check == f'uv run --locked python -c "{SHOW}"'
    shown = subprocess.check_output([sys.executable, "-c", SHOW], encoding="utf-8")
    assert shown.split() == [*both]


def test_both_pages_prepare_a_machine_without_a_display_in_the_same_way():
    for start in ("sudo apt", "export"):
        assert command(FRONT, start) == command(GUIDE, start)


def test_both_pages_run_the_same_episode():
    for language, start in (("bash", RUN), ("json", '{"seed": ')):
        assert block(FRONT, language, start) == block(GUIDE, language, start)


def test_both_pages_call_a_file_as_the_table_does():
    """The table is compared with real runs. The chart and the sentences follow it."""
    told = {file.strip("`") for file, *_ in table(GUIDE, "파일")}
    chart = re.findall(r'\["(\w+\.\w+)<br/>', block(GUIDE, "mermaid", "flowchart"))
    assert {f"logs/{name}" for name in chart} == {n for n in told if n[:5] == "logs/"}
    both = section(FRONT, "Getting Started") + GUIDE
    for name in re.findall(r"""[`"]((?:logs|results)/[^`"]*)[`"]""", both):
        name = name.replace("<시드>", "200")
        inside = name[-1] == "/" and any(file.startswith(name) for file in told)
        assert name in told or inside, name


@render
def test_a_run_prints_and_leaves_what_the_guide_tells(tmp_path):
    options = shlex.split(block(GUIDE, "bash", RUN).removeprefix(RUN))
    assert options == [*SAME]
    # Without a display only the setting of the guide helps, as in a new terminal.
    setting = command(GUIDE, "export").removeprefix("export ")
    alone = sys.platform == "linux" and not os.getenv("DISPLAY")
    env = new_terminal(**dict([setting.split("=")])) if alone else None
    process = launch(tmp_path, *options, env=env)
    assert process.returncode == 0, process.stderr
    line, files = printed(process), left_in(tmp_path)
    assert line | {"episode_id": "…"} == json.loads(block(GUIDE, "json", "{"))
    # Both pages say it again in words.
    both = section(FRONT, "Getting Started") + section(GUIDE, "정상이면")
    assert set(re.findall(r"(\d+)번 수납장", both)) == {str(line["bin_id"])}
    assert set(re.findall(r"([\d.]+)초", both)) == {str(line["elapsed_s"])}
    trace = block(GUIDE, "csv", "t_s,state\n").splitlines()
    assert files["logs/run_200.csv"].decode().splitlines() == trace
    assert f"시드 200의 단계 {len(trace) - 1}개" in GUIDE
    # The guide says that nobody has to read this file, because only this is in it.
    (known,) = set(re.findall(r"`WARNING: ([^`…]+)", GUIDE + FRONT))
    warnings = files["MUJOCO_LOG.TXT"].decode().splitlines()
    assert [text for text in warnings if text.strip() and known not in text] == []


@render
def test_a_second_run_keeps_or_replaces_what_the_guide_tells(tmp_path):
    """The same seed, but another end. So the new record differs from the old one."""
    first = printed(launch(tmp_path, *SAME))
    old = first["episode_id"]
    before = left_in(tmp_path)
    new = printed(launch(tmp_path, *SAME, *FAIL))["episode_id"]
    now = left_in(tmp_path)
    own = {name for name in now if name.startswith(f"results/runs/{new}/")}
    last = {
        "logs/run_200.csv": "run_200.csv",
        "results/runs/latest.json": "episode.json",
    }
    for file, _, again in table(GUIDE, "파일"):
        path = file.strip("`").replace("<episode_id>", old)
        if again == "뒤에 이어 적음":
            assert now[path].startswith(before[path]) and now[path] != before[path]
        elif again.endswith("새 결과로 바뀜"):
            assert now[path] == now[f"results/runs/{new}/{last[path]}"] != before[path]
        else:
            assert again == "폴더가 새로 생김" and own and not own & set(before)
            kept = {name for name in before if name.startswith(path)}
            assert kept and all(now[name] == before[name] for name in kept)
    judged = rows_of(tmp_path / "logs/results.csv")
    assert [row["episode_id"] for row in judged] == [old, new]
    # The very same command: the same layout and result, but an episode of its own.
    again = printed(launch(tmp_path, *SAME))
    third = again.pop("episode_id")
    assert third not in (old, new) and again.items() < first.items()
    later = left_in(tmp_path)
    both = tuple(f"results/runs/{key}/" for key in (old, new))
    assert all(later[name] == now[name] for name in now if name.startswith(both))
    one, other = (later[f"results/runs/{key}/top.png"] for key in (old, third))
    assert one == other


@render
@pytest.mark.parametrize(
    ("outcome", "options"),
    [
        ("success", SAME),
        ("stop", ("--seed", "103", "--condition", "layout")),  # all bins are full
        ("failure", (*SAME, *FAIL)),
    ],
)
def test_every_end_leaves_what_the_guide_tells(tmp_path, outcome, options):
    code, steps, verdict, photo = row_of(f"`{outcome}`")
    process = launch(tmp_path, *options)
    assert process.returncode == int(code), process.stderr
    line = printed(process)
    assert line["outcome"] == outcome
    key = line["episode_id"]

    # Every stage begins when the guide says so, up to the one that failed.
    written = (tmp_path / f"logs/run_{options[1]}.csv").read_text().split()
    whole, end = block(GUIDE, "csv", "t_s,").split(), f"{line['elapsed_s']},FINISH"
    if outcome == "success":
        assert written == whole and steps == "`FINISH`까지"
    elif outcome == "stop":
        assert written == whole[:2] and steps == "`SELECT`만"
    else:
        assert written == [*whole[: len(written) - 1], end]
        assert 4 < len(written) < len(whole)
        assert steps == "멈춘 단계까지, 끝에 `FINISH`"
    seen = [row.split(",")[1] for row in written[1:]]

    # What the row does not tell is there after every end.
    folder = f"results/runs/{key}/"
    cells = {"logs/results.csv": verdict, f"{folder}settled.png": photo}
    absent = {path for path, cell in cells.items() if cell == "없음"}
    files = left_in(tmp_path)
    assert set(files) == told_files(key, options[1]) - absent
    trace = f"run_{options[1]}.csv"
    assert files[folder + trace] == files[f"logs/{trace}"]
    # Windows ends the line in the file as well with two characters.
    kept = files[f"{folder}summary.json"].decode().splitlines()
    assert kept == process.stdout.splitlines()
    record = json.loads(files[f"{folder}episode.json"])
    begun, ended = (record[name] for name in ("started_at", "finished_at"))
    assert datetime.fromisoformat(begun) < datetime.fromisoformat(ended)
    assert record["episode_id"] == key
    assert files["results/runs/latest.json"] == files[f"{folder}episode.json"]
    # Before the grasp, and when the box stands still in the bin.
    taken = photographs(files, folder)
    assert taken.pop("top.png") == 0
    last = {"settled.png": line["elapsed_s"]}
    assert taken == pytest.approx(last if photo == "있음" else {})
    rows = rows_of(tmp_path / "logs/results.csv")
    assert len(rows) == {"한 줄": 1, "없음": 0}[verdict]
    for row in rows:
        assert row == {name: str(line[name]) for name in row}
        assert {"episode_id", "outcome", "reason"} <= row.keys()
    assert photo in ("있음", "없음")

    # What the table says of the events: the places, the bin, the stages and the reason.
    first, *_ = events = events_of(tmp_path)
    assert first["bin_id"] == line["bin_id"]
    if outcome != "stop":  # the places from the photograph lie where the bins stand
        layout = bin_layout.draw(int(options[1]), options[3]).bins
        assert first["bins"].keys() == {str(number) for number in layout}
        for number, (x, y, _) in layout.items():
            assert first["bins"][str(number)] == pytest.approx((x, y), abs=0.003)
    assert [stage for stage, _ in groupby(event["stage"] for event in events)] == seen
    assert {event["episode_id"] for event in events} == {key}
    assert line["reason"] in {event["reason"] for event in events}
    assert bool(line["reason"]) is (outcome != "success")


@render
def test_every_missed_grasp_leaves_the_photograph_that_the_guide_names(tmp_path):
    line = printed(launch(tmp_path, *SAME, *MISS))
    assert line["reason"] == "empty_grasp"
    taken = photographs(left_in(tmp_path), f"results/runs/{line['episode_id']}/")
    told = re.findall(r"`(rescan[^`]*)`", GUIDE)
    assert sorted(taken, key=taken.get) == ["top.png", *told]
    assert len({*taken.values()}) == 3


@render
@linux
def test_an_error_leaves_what_the_guide_tells(tmp_path):
    """The first run is good. Then somebody opens a new terminal without a display."""
    code, *cells = row_of("없음")
    assert cells == ["지난번 결과가 그대로 있을 수 있음", "대개 없음", "대개 없음"]
    old = printed(launch(tmp_path, *SAME))["episode_id"]
    before = left_in(tmp_path)
    process = launch(tmp_path, *SAME, env=new_terminal())
    assert process.returncode == int(code) and not process.stdout
    assert "Episode error: " in process.stderr
    now = left_in(tmp_path)
    for name in ("logs/run_200.csv", "logs/results.csv"):
        assert now[name] == before[name]
    (own,) = {path.parent.name for path in tmp_path.glob("results/runs/*/*")} - {old}
    assert not (tmp_path / "results/runs" / own / "settled.png").exists()
    assert now["results/runs/latest.json"] == now[f"results/runs/{own}/episode.json"]
