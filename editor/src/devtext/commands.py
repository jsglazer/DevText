"""Every key command: the list that m opens, and the names shown in the command bar."""

COMMANDS: dict[str, list[tuple[str, str]]] = {
    "Navigate mode": [
        ("i", "Insert text here"),
        ("s", "Save"),
        ("o", "Open a file"),
        ("m", "Show this list"),
        ("h j k l", "Left, down, up, right"),
        ("w b e", "Next word, previous word, end of word"),
        ("0 ^ $", "Start of line, first character, end of line"),
        ("{ }", "Previous and next paragraph"),
        ("gg G", "Top and bottom"),
        ("12G", "Go to line 12"),
        ("5j 3w", "Repeat a movement"),
        ("^d ^u", "Half a page down and up"),
        ("/", "Search"),
        ("↓ ↑", "In the search box: next and previous result"),
        ("enter", "In the search box: go to the result"),
        ("n N", "Next and previous match"),
        ("u ^r", "Undo and redo"),
    ],
    "Insert mode": [
        ("esc", "Back to navigate mode"),
        ("^f ^b", "Right and left"),
        ("^n ^p", "Down and up"),
        ("^a ^e", "Start and end of line"),
        ("^d ^h", "Delete the next or previous character"),
        ("^w ^u", "Delete back a word, or to the start of the line"),
        ("^k", "Delete to the end of the line"),
        ("⌥← ⌥→", "Back and forward a word"),
        ("^z ^y", "Undo and redo"),
        ("^x ^c ^v", "Cut, copy and paste"),
    ],
    "Either mode": [
        ("⌥s", "Save"),
        ("f12", "Save as"),
        ("⌥o", "Open a file"),
        ("⌥f", "Search"),
        ("⌥t", "Outline"),
        ("⌥r", "Recent files"),
        ("^tab", "Switch the sidebar between outline and recent files"),
        ("⌥tab", "Next sidebar section"),
        ("⇧⌥tab", "Previous sidebar section"),
        ("⌥b", "Show or hide the sidebar"),
        ("⌥l", "Show or hide line numbers"),
        ("⌥p", "Command palette"),
        ("⌥q", "Quit"),
    ],
}

# What the command bar calls each key. Keys that run an app command are named by the app instead.
_EITHER_KEYS = {
    "ctrl+a": "Start of line",
    "ctrl+e": "End of line",
    "ctrl+c": "Copy",
    "ctrl+z": "Undo",
    "ctrl+y": "Redo",
    "f7": "Select all",
    "alt+left": "Back a word",
    "alt+right": "Forward a word",
}
NAVIGATE_KEYS = _EITHER_KEYS | {
    "h": "Left",
    "j": "Down",
    "k": "Up",
    "l": "Right",
    "w": "Next word",
    "b": "Previous word",
    "e": "End of word",
    "0": "Start of line",
    "^": "First character",
    "$": "End of line",
    "{": "Previous paragraph",
    "}": "Next paragraph",
    "gg": "Top",
    "G": "Bottom",
    "ctrl+d": "Half a page down",
    "ctrl+u": "Half a page up",
    "u": "Undo",
    "ctrl+r": "Redo",
    "i": "Insert mode",
}
INSERT_KEYS = _EITHER_KEYS | {
    "escape": "Navigate mode",
    "ctrl+f": "Right",
    "ctrl+b": "Left",
    "ctrl+n": "Down",
    "ctrl+p": "Up",
    "ctrl+d": "Delete the next character",
    "ctrl+h": "Delete the previous character",
    "ctrl+w": "Delete back a word",
    "alt+backspace": "Delete back a word",
    "ctrl+u": "Delete to the start of the line",
    "ctrl+k": "Delete to the end of the line",
    "ctrl+x": "Cut",
    "ctrl+v": "Paste",
}


def describe(name: str, keys: str) -> str:
    """Name a command and the keys that ran it, such as ``Down: 5j``."""
    symbols = keys.replace("ctrl+", "^").replace("alt+", "⌥").replace("escape", "esc")
    return f"{name}: {symbols}"
