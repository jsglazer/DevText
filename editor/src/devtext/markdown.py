"""Recognise Markdown without rendering it.

``scan`` classifies whole lines (it needs the lines above for fences and front matter) and ``spans``
finds inline markup in one line. Both return style names; each name is a component class in
``devtext.tcss`` (``h1`` is ``.editor--h1``). Nothing here changes the text.
"""

import re
from collections.abc import Sequence
from functools import lru_cache
from typing import NamedTuple

STYLES = (
    "h1", "h2", "h3", "h4", "h5", "h6",
    "bold", "italic", "strike", "highlight", "code", "code-block", "math",
    "link", "url", "tag", "quote", "list-marker", "rule", "front-matter", "comment", "markup",
)  # fmt: skip

HEADINGS = STYLES[:6]


class Span(NamedTuple):
    start: int
    end: int
    style: str


class Heading(NamedTuple):
    level: int
    title: str
    row: int


_FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+|$)")
_RULE = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}>")
_LIST = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])[ \t]+(?:\[[ xX]\](?=[ \t]))?")


def scan(lines: Sequence[str]) -> list[str]:
    """Return the block style of every line, or "" for ordinary text."""
    kinds: list[str] = []
    fence = ""
    start = 0
    if lines and lines[0].rstrip() == "---":
        for row in range(1, len(lines)):
            if lines[row].rstrip() in ("---", "..."):
                kinds = ["front-matter"] * (row + 1)
                start = row + 1
                break
    for row in range(start, len(lines)):
        line = lines[row]
        match = _FENCE.match(line)
        if fence:
            kinds.append("code-block")
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = ""
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            kinds.append("code-block")
        elif heading := _HEADING.match(line):
            kinds.append(f"h{len(heading[1])}")
        elif (setext := _SETEXT.match(line)) and row > start and _is_paragraph(lines[row - 1], kinds[-1]):
            kinds[-1] = "h1" if setext[1][0] == "=" else "h2"
            kinds.append("markup")
        elif _RULE.match(line):
            kinds.append("rule")
        elif _QUOTE.match(line):
            kinds.append("quote")
        else:
            kinds.append("")
    return kinds


def _is_paragraph(line: str, kind: str) -> bool:
    return kind == "" and bool(line.strip()) and not _LIST.match(line)


def outline(lines: Sequence[str], kinds: Sequence[str]) -> list[Heading]:
    """List the headings of a scanned document."""
    return [
        Heading(int(kind[1]), _title(lines[row]), row) for row, kind in enumerate(kinds) if kind in HEADINGS
    ]


def _title(line: str) -> str:
    text = _HEADING.sub("", line)
    text = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", text)
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|__|==|~~|`|(?<!\w)[*_]|[*_](?!\w)", "", text).strip()


# Inline patterns. Quantifiers are bounded so that a very long line stays fast.
_ESCAPE = re.compile(r"\\[!-/:-@\[-`{-~]")
_CODE = re.compile(r"(?<!`)(`+)(?!`)(.{1,2000}?)(?<!`)\1(?!`)")
_COMMENT = re.compile(r"%%.{0,2000}?%%|<!--.{0,2000}?-->")
_MATH = re.compile(r"\$\$[^$]{1,2000}\$\$|\$(?![\s$])[^$]{0,2000}(?<![\s$])\$(?!\d)")
_WIKI = re.compile(r"(!?\[\[)([^\[\]]{1,500})(\]\])")
_LINK = re.compile(
    r"(!?\[)([^\[\]]{0,1000})(\]\()([^()\s]{0,2000}(?:\([^()\s]{0,500}\)[^()\s]{0,500})?[^()]{0,200})(\))"
)
_URL = re.compile(r"\bhttps?://[^\s<>)\]]{1,2000}")
_TAG = re.compile(r"(?<![\w/#&])#[^\W\d_][\w/-]*")
_FOOTNOTE = re.compile(r"\[\^[^\]\s]{1,100}\]")
_EMPHASIS = (
    (re.compile(r"(\*\*)(?=[^\s*]|\*[^\s*])(.{1,2000}?)(?<=\S)(\*\*)(?!\*(?!\*))"), "bold"),
    (re.compile(r"(?<!\w)(__)(?=\S)(.{1,2000}?)(?<=\S)(__)(?!\w)"), "bold"),
    (re.compile(r"(~~)(?=\S)(.{1,2000}?)(?<=\S)(~~)"), "strike"),
    (re.compile(r"(==)(?=[^\s=])(.{1,2000}?)(?<=[^\s=])(==)"), "highlight"),
)
_ITALIC = (
    re.compile(r"(?<![\w*])(\*)(?![\s*])(.{1,2000}?)(?<![\s*])(\*)(?![\w*])"),
    re.compile(r"(?<![\w_])(_)(?![\s_])(.{1,2000}?)(?<![\s_])(_)(?![\w_])"),
)
_BOLD_ITALIC = re.compile(r"(\*\*\*|___)(?=\S)(.{1,2000}?)(?<=\S)\1")


@lru_cache(maxsize=4096)
def spans(line: str, kind: str = "") -> tuple[Span, ...]:
    """Find the styled ranges of one line. Later spans are drawn over earlier ones."""
    found: list[Span] = []
    if kind in ("code-block", "front-matter", "rule", "markup"):
        return (Span(0, len(line), kind),) if line else ()
    if kind in HEADINGS:
        heading = _HEADING.match(line)  # None for a heading underlined with === or ---.
        if heading:
            found.append(Span(heading.start(1), heading.end(1), "markup"))
        found.append(Span(heading.end() if heading else 0, len(line), kind))
    elif kind == "quote":
        marker = line.index(">") + 1
        found += [Span(0, marker, "markup"), Span(marker, len(line), "quote")]
    elif not kind and (item := _LIST.match(line)):
        found.append(Span(item.start(), len(item[0].rstrip()), "list-marker"))

    text = line

    def hide(start: int, end: int) -> None:
        """Blank out a range so that later patterns cannot match inside it."""
        nonlocal text
        text = text[:start] + "\0" * (end - start) + text[end:]

    # Literal ranges first: markup inside them does not count.
    for match in _CODE.finditer(text):
        found.append(Span(*match.span(), "code"))
        hide(*match.span())
    for match in _ESCAPE.finditer(text):
        found.append(Span(match.start(), match.start() + 1, "markup"))
        hide(*match.span())
    for pattern, style in ((_COMMENT, "comment"), (_MATH, "math")):
        for match in pattern.finditer(text):
            found.append(Span(*match.span(), style))
            hide(*match.span())
    for match in _WIKI.finditer(text):
        found += _marked(match, "link")
        hide(*match.span())
    for match in _LINK.finditer(text):
        found += [
            Span(*match.span(1), "markup"),
            Span(*match.span(2), "link"),
            Span(*match.span(3), "markup"),
            Span(*match.span(4), "url"),
            Span(*match.span(5), "markup"),
        ]
        hide(match.start(3), match.end())
    for pattern, style in ((_URL, "url"), (_FOOTNOTE, "link"), (_TAG, "tag")):
        for match in pattern.finditer(text):
            found.append(Span(*match.span(), style))
            hide(*match.span())

    for match in _BOLD_ITALIC.finditer(text):
        found += [Span(*match.span(2), "bold"), Span(*match.span(2), "italic")]
        found += [Span(*match.span(1), "markup"), Span(match.end(2), match.end(), "markup")]
        hide(*match.span())
    for pattern, style in _EMPHASIS:
        for match in pattern.finditer(text):
            found += _marked(match, style)
    for pattern in _ITALIC:
        for match in pattern.finditer(text):
            found += _marked(match, "italic")
    return tuple(found)


def _marked(match: re.Match[str], style: str) -> list[Span]:
    return [Span(*match.span(2), style), Span(*match.span(1), "markup"), Span(*match.span(3), "markup")]
