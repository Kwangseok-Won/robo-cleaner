"""Entry point of the robo-cleaner command ([project.scripts] in pyproject.toml).

The loop that runs one episode comes here on day 11 (docs/wbs.md, task 3.4). It calls
the layers in this order: io, perception, decision, control and io again
(docs/software.md).
"""


def main() -> None:
    print("Hello from robo-cleaner!")
