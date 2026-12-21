"""Read and write documents without losing anything."""

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

MARKDOWN_SUFFIXES = {"", ".md", ".markdown", ".mdown", ".mkd", ".qmd", ".rmd", ".txt"}


class FileError(Exception):
    """A file problem worded for the person using the app."""


@dataclass(frozen=True)
class Stamp:
    """Identifies the version of a file on disk."""

    modified: int
    size: int


def is_markdown(path: Path | None) -> bool:
    return path is None or path.suffix.lower() in MARKDOWN_SUFFIXES


def stamp(path: Path) -> Stamp | None:
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise FileError(f"Can't check {path.name}: {error.strerror}") from error
    return Stamp(info.st_mtime_ns, info.st_size)


def load(path: Path) -> tuple[str, Stamp | None]:
    """Read a file. A path that does not exist yet is an empty document."""
    if path.is_dir():
        raise FileError(f"{path} is a folder")
    try:
        current = stamp(path)
        if current is None:
            return "", None
        return path.read_bytes().decode("utf-8"), current
    except UnicodeDecodeError as error:
        raise FileError(f"{path.name} is not UTF-8 text") from error
    except OSError as error:
        raise FileError(f"Can't open {path.name}: {error.strerror}") from error


def save(path: Path, text: str) -> Stamp | None:
    """Write a file in place, which keeps its Finder tags, permissions, creation date and links.

    The text first goes to a recovery copy, so an interrupted write can't lose it.
    """
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise FileError("The text has characters that can't be saved as UTF-8") from error
    recovery = None
    try:
        descriptor, name = tempfile.mkstemp(prefix="devtext-", suffix=f"-{path.name[-80:]}")
        _write(descriptor, data)
        recovery = Path(name)
        _write(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), data)
    except OSError as error:
        kept = f". Your text is in {recovery}" if recovery else ""
        raise FileError(f"Can't save {path.name}: {error.strerror}{kept}") from error
    recovery.unlink(missing_ok=True)
    return stamp(path)


def _write(descriptor: int, data: bytes) -> None:
    with os.fdopen(descriptor, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
