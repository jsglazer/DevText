"""The recent file list, shared by every DevText window and read by the Mac app's File menu.

It is a JSON list of absolute paths, newest first.
"""

import fcntl
import json
import os
from pathlib import Path

from . import files

LIMIT = 20


def load(path: Path) -> list[Path]:
    """Read the list, leaving out files that are gone. A missing or damaged list is empty."""
    return [file for file in _read(path) if file.is_file()]


def add(path: Path, file: Path) -> None:
    """Put a file at the top of the list."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Several windows can open at once. The lock stops them from losing each other's entries.
        with open(path.with_suffix(".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            kept = [file, *(other for other in _read(path) if other != file)][:LIMIT]
            # Replace the list in one step, so that nobody reads half of it.
            new = path.with_suffix(".new")
            new.write_text(json.dumps([str(entry) for entry in kept], indent=2) + "\n", encoding="utf-8")
            os.replace(new, path)
    except (OSError, UnicodeEncodeError) as error:
        raise files.FileError(f"Can't update the recent files: {error}") from error


def _read(path: Path) -> list[Path]:
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Path(value) for value in values if isinstance(value, str)] if isinstance(values, list) else []


def label(file: Path) -> str:
    """The folder a file is in, for telling apart files with the same name."""
    folder = str(file.parent)
    home = str(Path.home())
    return "~" + folder[len(home) :] if folder == home or folder.startswith(home + "/") else folder
