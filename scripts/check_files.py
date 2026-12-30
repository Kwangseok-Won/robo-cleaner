"""Find names and JSON that work here, but not on Windows or in a browser.

Looks at every file that Git tracks or is about to. .pre-commit-config.yaml runs it.
"""

import json
import ntpath
import os
import subprocess
from collections import defaultdict
from pathlib import Path, PurePosixPath


def tracked():
    # Without -z Git would write a Korean name as "\354\247\221..."
    command = ["git", "ls-files", "-z"]
    done = subprocess.run(command, check=True, stdout=subprocess.PIPE)
    return os.fsdecode(done.stdout).split("\0")[:-1]


def _upper(name):
    """Compare names like NTFS, where no character becomes two."""
    return "".join(c.upper() if len(c.upper()) == 1 else c for c in name)


def name_problems(names):
    same = defaultdict(set)
    for name in names:
        # The dot keeps "a:b.md" from being b.md on a drive.
        if ntpath.isreserved(f"./{name}") or "\\" in name:
            yield f"{name!r}: Windows cannot keep this name"
        for part in (name, *map(str, PurePosixPath(name).parents)):
            same[_upper(part)].add(part)
    for group in same.values():
        if len(group) > 1:
            yield f"{' and '.join(map(repr, sorted(group)))}: one name for Windows"


def _refuse(number):
    raise ValueError(f"{number} is not a number for a browser")


def _once(pairs):
    if len(dict(pairs)) < len(pairs):
        raise ValueError("A key is there twice")
    return dict(pairs)


def json_problems(names):
    for name in names:
        # VS Code allows comments in its own settings.
        kind = PurePosixPath(name).suffix.lower()
        if name.startswith(".vscode/") or kind not in (".json", ".jsonl"):
            continue
        if Path(name).is_symlink():
            yield f"{name}: Windows may keep a link as a text"
            continue
        if not Path(name).is_file():  # deleted, but not yet for Git
            continue
        text = Path(name).read_text(encoding="utf-8", newline="")
        lines = [text]
        if kind == ".jsonl":
            lines = text.removesuffix("\n").split("\n")
        for number, line in enumerate(lines, 1):
            try:
                json.loads(line, parse_constant=_refuse, object_pairs_hook=_once)
            except ValueError as error:
                place = f"{name}:{number}" if kind == ".jsonl" else name
                yield f"{place}: {error}"


def main():
    names = tracked()
    problems = [*name_problems(names), *json_problems(names)]
    for problem in problems:
        print(problem)
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
