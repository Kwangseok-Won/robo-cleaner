"""Save a finished file under a name that nobody uses yet. Whatever is there stays.

Records, notes and photographs cannot be made again, and a link may lead to them. So no
script has to find out what a file is: it asks for a new name, or for somebody to delete
the old file.
"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory


def is_taken(path):
    """Also by a link to a file that is not there any more."""
    return os.path.lexists(path)


def save(path, data):
    """Give these bytes the name, unless another file has got it meanwhile.

    They are complete before that. So nothing is left of them if the disk is full.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as own:
        ready = Path(own) / "new"
        ready.write_bytes(data)
        # Neither of them takes the place of a file that is there, as replace() does.
        give = os.rename if os.name == "nt" else os.link
        try:
            give(ready, path)
        except OSError:  # on some memory sticks and servers a file has one name only
            with path.open("xb") as stream:  # but not over another file
                stream.write(data)
