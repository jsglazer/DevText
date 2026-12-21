"""A Textual document that only breaks lines on real newlines.

Textual's own Document uses ``str.splitlines``, which also splits on form feeds, U+2028, U+0085 and
others. Opening and saving a file would turn those characters into newlines. This class splits on
``\\r\\n``, ``\\r`` and ``\\n`` only, so text survives a round trip.
"""

import re

from textual.document._document import Document, EditResult, Location

_NEWLINE = re.compile(r"\r\n|\r|\n")


def split_lines(text: str) -> list[str]:
    """Split on newlines; text ending in a newline yields a final empty line."""
    return _NEWLINE.split(text)


def has_mixed_newlines(text: str) -> bool:
    return len(set(_NEWLINE.findall(text))) > 1


class TextDocument(Document):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self._lines = split_lines(text)

    def replace_range(self, start: Location, end: Location, text: str) -> EditResult:
        (top_row, top_column), (bottom_row, bottom_column) = top, bottom = sorted((start, end))
        lines = self._lines
        replaced = self.get_text_range(top, bottom)
        before = lines[top_row][:top_column] if top_row < len(lines) else ""
        after = lines[bottom_row][bottom_column:] if bottom_row < len(lines) else ""
        inserted = split_lines(text)
        inserted[0] = before + inserted[0]
        end_location = (top_row + len(inserted) - 1, len(inserted[-1]))
        inserted[-1] += after
        lines[top_row : bottom_row + 1] = inserted
        return EditResult(end_location, replaced)
