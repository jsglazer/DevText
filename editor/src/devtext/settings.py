"""Options that are remembered between sessions."""

import json
from dataclasses import asdict, dataclass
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


def save(path: Path, settings: Settings) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise files.FileError(f"Can't create {path.parent}: {error.strerror}") from error
    files.save(path, json.dumps(asdict(settings), indent=2) + "\n")
