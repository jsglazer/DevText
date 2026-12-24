"""Vim motions as pure functions from (lines, cursor) to a new cursor.

Every motion keeps the cursor on a character, as Vim's normal mode does: the last column of a line is
``len(line) - 1``, or 0 when the line is empty.
"""

import re
from collections.abc import Callable, Sequence

Lines = Sequence[str]
Position = tuple[int, int]


def last_column(line: str) -> int:
    return max(0, len(line) - 1)


def clamp(lines: Lines, position: Position) -> Position:
    row = min(max(0, position[0]), len(lines) - 1)
    return row, min(max(0, position[1]), last_column(lines[row]))


def _kind(character: str) -> int:
    if character.isspace():
        return 0
    return 1 if character.isalnum() or character == "_" else 2


def word_forward(lines: Lines, position: Position) -> Position:
    """w: the start of the next word. An empty line counts as a word."""
    row, column = position
    line = lines[row]
    if column < len(line):
        kind = _kind(line[column])
        while kind and column < len(line) and _kind(line[column]) == kind:
            column += 1
    while True:
        line = lines[row]
        while column < len(line) and _kind(line[column]) == 0:
            column += 1
        if column < len(line):
            return row, column
        if row + 1 >= len(lines):
            return row, last_column(line)
        row, column = row + 1, 0
        if not lines[row]:
            return row, 0


def word_end(lines: Lines, position: Position) -> Position:
    """e: the last character of this word, or of the next one."""
    row, column = position[0], position[1] + 1
    while True:
        line = lines[row]
        while column < len(line) and _kind(line[column]) == 0:
            column += 1
        if column < len(line):
            break
        if row + 1 >= len(lines):
            return row, last_column(line)
        row, column = row + 1, 0
    kind = _kind(line[column])
    while column + 1 < len(line) and _kind(line[column + 1]) == kind:
        column += 1
    return row, column


def word_back(lines: Lines, position: Position) -> Position:
    """b: the start of this word, or of the previous one. An empty line counts as a word."""
    row, column = position[0], min(position[1], len(lines[position[0]])) - 1
    while True:
        line = lines[row]
        while column >= 0 and _kind(line[column]) == 0:
            column -= 1
        if column >= 0:
            break
        if row == 0:
            return 0, 0
        row -= 1
        if not lines[row]:
            return row, 0
        column = len(lines[row]) - 1
    kind = _kind(line[column])
    while column > 0 and _kind(line[column - 1]) == kind:
        column -= 1
    return row, column


def paragraph_forward(lines: Lines, position: Position) -> Position:
    """}: the next blank line after some text."""
    row = position[0]
    while row < len(lines) and not lines[row].strip():
        row += 1
    while row < len(lines) and lines[row].strip():
        row += 1
    if row >= len(lines):
        return len(lines) - 1, last_column(lines[-1])
    return row, 0


def paragraph_back(lines: Lines, position: Position) -> Position:
    """{: the previous blank line before some text."""
    row = position[0]
    while row > 0 and not lines[row].strip():
        row -= 1
    while row > 0 and lines[row].strip():
        row -= 1
    return row, 0


_WORDS = re.compile(r"\w+|\s+|[^\w\s]+")
# In prose, an apostrophe inside a word is part of it.
_PROSE_WORDS = re.compile(r"\w+(?:['’]\w+)*|\s+|[^\w\s]+")


def word_at(lines: Lines, position: Position, *, prose: bool = False) -> tuple[Position, Position]:
    """The start and end of the word, spaces or punctuation at a place. The end is past the last character."""
    row, column = position
    line = lines[row]
    column = min(column, last_column(line))
    for word in (_PROSE_WORDS if prose else _WORDS).finditer(line):
        if column < word.end():
            return (row, word.start()), (row, word.end())
    return (row, 0), (row, 0)


def paragraph_at(lines: Lines, position: Position) -> tuple[Position, Position]:
    """The start and end of the lines around a place up to the nearest blank ones, as for { and }."""
    first = last = position[0]
    if lines[first].strip():
        while first > 0 and lines[first - 1].strip():
            first -= 1
        while last + 1 < len(lines) and lines[last + 1].strip():
            last += 1
    return (first, 0), (last, len(lines[last]))


def left(lines: Lines, position: Position) -> Position:
    return clamp(lines, (position[0], position[1] - 1))


def right(lines: Lines, position: Position) -> Position:
    return clamp(lines, (position[0], position[1] + 1))


def line_start(lines: Lines, position: Position) -> Position:
    return position[0], 0


def first_character(lines: Lines, position: Position) -> Position:
    line = lines[position[0]]
    return clamp(lines, (position[0], len(line) - len(line.lstrip())))


def line_end(lines: Lines, position: Position) -> Position:
    return position[0], last_column(lines[position[0]])


# Motions that repeat with a count. j, k, gg and G depend on wrapping or take the count as a line number,
# so the editor handles them.
MOTIONS: dict[str, Callable[[Lines, Position], Position]] = {
    "h": left,
    "l": right,
    "w": word_forward,
    "b": word_back,
    "e": word_end,
    "0": line_start,
    "^": first_character,
    "$": line_end,
    "{": paragraph_back,
    "}": paragraph_forward,
}


def move(lines: Lines, position: Position, key: str, count: int = 1) -> Position:
    motion = MOTIONS[key]
    if key == "$":
        position = (min(position[0] + count - 1, len(lines) - 1), position[1])
        return line_end(lines, position)
    for _ in range(count):
        moved = motion(lines, position)
        if moved == position:
            break
        position = moved
    return position
