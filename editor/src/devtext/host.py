"""How the editor talks to DevText.app, which runs it in an embedded terminal.

The app reads the window title. When DEVTEXT_HOST is set the title carries the document's state:
``DEVTEXT;<unsaved 0|1>;<#rrggbb page colour>;<percent-encoded path>``. The Swift side parses this in
Sources/DevTextCore/HostState.swift.

The title ``DEVTEXT;open`` asks the app to show its Open panel. The state follows it straight away.
``DEVTEXT;open;<percent-encoded path>`` asks it to open that file in its own window.
"""

import os
from pathlib import Path
from urllib.parse import quote

OPEN_REQUEST = "DEVTEXT;open"


def is_hosted() -> bool:
    return "DEVTEXT_HOST" in os.environ


def open_request(path: Path) -> str:
    return f"{OPEN_REQUEST};{quote(str(path))}"


def title(path: Path | None, unsaved: bool, background: str) -> str:
    if is_hosted():
        return f"DEVTEXT;{int(unsaved)};{background};{quote(str(path or ''))}"
    name = path.name if path else "Untitled"
    printable = "".join(character for character in name if character.isprintable())
    return f"{'● ' if unsaved else ''}{printable} — DevText"


def title_sequence(text: str) -> str:
    return f"\x1b]2;{text}\x07"
