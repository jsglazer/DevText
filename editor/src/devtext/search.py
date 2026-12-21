"""Plain-text search in the open document."""

import re
from collections.abc import Sequence
from typing import NamedTuple


class Match(NamedTuple):
    row: int
    start: int
    end: int


def find_all(lines: Sequence[str], query: str) -> list[Match]:
    """Find every match. Case matters only if the query has a capital letter (Vim's smartcase)."""
    if not query:
        return []
    flags = 0 if any(character.isupper() for character in query) else re.IGNORECASE
    pattern = re.compile(re.escape(query), flags)
    return [Match(row, *found.span()) for row, line in enumerate(lines) for found in pattern.finditer(line)]


def next_index(matches: Sequence[Match], position: tuple[int, int], step: int) -> int | None:
    """Index of the match after (step 1) or before (step -1) the position, wrapping round."""
    if not matches:
        return None
    if step > 0:
        return next((i for i, m in enumerate(matches) if (m.row, m.start) > position), 0)
    earlier = [i for i, m in enumerate(matches) if (m.row, m.start) < position]
    return earlier[-1] if earlier else len(matches) - 1


def excerpt(line: str, match: Match, before: int = 12, after: int = 60) -> tuple[str, int, int]:
    """Cut the line around a match. Returns the text and the match's place in it."""
    start = max(0, match.start - before)
    if start:
        # Begin on a word if there is one before the match.
        space = line.find(" ", start, match.start)
        start = space + 1 if space != -1 else start
    lead = "…" if start else ""
    text = (lead + line[start : match.end + after]).replace("\t", " ")
    offset = len(lead) - start
    return text, match.start + offset, match.end + offset
