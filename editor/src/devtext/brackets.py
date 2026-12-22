"""Pair up brackets and find the ones without a partner."""

import re
from collections.abc import Iterable, Sequence
from functools import lru_cache
from typing import NamedTuple

from . import markdown

CLOSERS = {")": "(", "]": "[", "}": "{"}
BRACKET = re.compile(r"[()\[\]{}]")

Position = tuple[int, int]


class Bracket(NamedTuple):
    row: int
    column: int
    character: str


class Brackets(NamedTuple):
    # Each bracket's partner, in both directions.
    pairs: dict[Position, Position]
    # The columns, by row, of brackets without a partner.
    unclosed: dict[int, list[int]]


def pair(brackets: Iterable[Bracket], flagged: str = "()[]{}") -> Brackets:
    """Match brackets in order. Only the kinds in ``flagged`` are reported when they have no partner."""
    pairs: dict[Position, Position] = {}
    alone: list[Bracket] = []
    waiting: list[Bracket] = []
    for bracket in brackets:
        opener = CLOSERS.get(bracket.character)
        if opener is None:
            waiting.append(bracket)
            continue
        depth = len(waiting) - 1
        while depth >= 0 and waiting[depth].character != opener:
            depth -= 1
        if depth < 0:
            alone.append(bracket)
            continue
        # Anything opened after the partner was never closed.
        alone += waiting[depth + 1 :]
        partner = waiting[depth]
        del waiting[depth:]
        pairs[partner[:2]] = bracket[:2]
        pairs[bracket[:2]] = partner[:2]
    unclosed: dict[int, list[int]] = {}
    for row, column, character in alone + waiting:
        if character in flagged:
            unclosed.setdefault(row, []).append(column)
    return Brackets(pairs, unclosed)


# Text where a lone bracket is normal, such as the interval $[0, 1)$. Its brackets only pair with each other.
_LITERAL = {"code", "math", "url", "comment"}
# "a) " or "1) " at the start of a line may be a list marker, or close a bracket from the line above.
_LIST_MARKER = re.compile(r"\s*\w{1,3}\)(?=\s)")


@lru_cache(maxsize=16384)
def _line_brackets(line: str, kind: str) -> tuple[tuple[tuple[int, str], ...], tuple[tuple[int, str], ...]]:
    """The brackets of one Markdown line: those in ordinary text, and those in literal ranges."""
    literal: set[int] = set()
    for start, end, style in markdown.spans(line, kind):
        if style in _LITERAL:
            literal.update(range(start, end))
    ordinary, inside = [], []
    for match in BRACKET.finditer(line):
        column = match.start()
        if column and line[column - 1] == "\\":
            continue
        (inside if column in literal else ordinary).append((column, match[0]))
    return tuple(ordinary), tuple(inside)


def in_markdown(lines: Sequence[str], kinds: Sequence[str]) -> Brackets:
    """Pair the brackets of prose. A pair never reaches past a blank line, a code block or front matter."""
    result = Brackets({}, {})
    block: list[Bracket] = []
    block_kind = ""
    math = False

    def finish() -> None:
        if not block:
            return
        # Code blocks may hold shell, where ``case`` patterns end with a lone bracket.
        flagged = "" if math else "([]{}" if block_kind == "code-block" else "()[]{}"
        found = pair(block, flagged)
        result.pairs.update(found.pairs)
        for row, columns in found.unclosed.items():
            marker = _LIST_MARKER.match(lines[row])
            if columns := [column for column in columns if not marker or column != marker.end() - 1]:
                result.unclosed[row] = columns
        block.clear()

    for row, (line, kind) in enumerate(zip(lines, kinds, strict=True)):
        region = kind if kind in ("code-block", "front-matter") else ""
        if region != block_kind or (not region and not math and not line.strip()):
            finish()
            block_kind = region
        if not region and line.strip() == "$$":
            finish()
            math = not math
            continue
        if not BRACKET.search(line):
            continue
        ordinary, literal = _line_brackets(line, kind)
        block += [Bracket(row, *found) for found in ordinary]
        if literal:
            result.pairs.update(pair(Bracket(row, *found) for found in literal).pairs)
    finish()
    return result
