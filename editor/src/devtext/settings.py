"""Options that are remembered between sessions."""

import contextlib
import fcntl
import json
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import files


@dataclass
class Settings:
    line_numbers: bool = False
    # Long lines continue on the next screen row instead of running off the side.
    wrap: bool = True
    # The top of the sidebar lists recent files instead of the outline.
    recent_files: bool = False
    # The document saved last. DevText.app opens it when it starts.
    last_edited: str = ""


def load(path: Path) -> Settings:
    """Read the options. A missing or damaged file gives the defaults."""
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        last_edited = values.get("last_edited")
        return Settings(
            line_numbers=values.get("line_numbers") is True,
            wrap=values.get("wrap") is not False,
            recent_files=values.get("recent_files") is True,
            last_edited=last_edited if isinstance(last_edited, str) else "",
        )
    except (OSError, ValueError, AttributeError):
        return Settings()


def change(path: Path, **changes: bool | str) -> None:
    """Change some options in the saved file. Other windows wait, so that none of their changes gets lost."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            fcntl.flock(folder, fcntl.LOCK_EX)
            _save(path.resolve(), replace(load(path), **changes))
        finally:
            os.close(folder)
    except OSError as error:
        raise files.FileError(f"Can't save {path}: {error.strerror}") from error


def _save(path: Path, settings: Settings) -> None:
    """Replace the file in one step, so that nobody reads half of it."""
    new = path.with_name(f"{path.name}.new")
    try:
        new.write_text(json.dumps(asdict(settings), indent=2) + "\n", encoding="utf-8")
        new.replace(path)
    except OSError:
        with contextlib.suppress(OSError):
            new.unlink()
        raise
