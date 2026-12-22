"""Colour source code with Pygments.

``for_file`` chooses the language and ``analyse`` returns the styled ranges of every line, with the
document's brackets. Each style name is a component class in ``devtext.tcss``.
"""

import re
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from pygments.lexer import Lexer
from pygments.lexers import find_lexer_class_for_filename, get_lexer_by_name
from pygments.token import (
    Comment,
    Generic,
    Keyword,
    Literal,
    Name,
    Number,
    Operator,
    String,
    Text,
    _TokenType,
)
from pygments.util import ClassNotFound

from . import files
from .brackets import BRACKET, Bracket, Brackets, pair
from .markdown import Span

# The first match wins, so narrower token types come before the ones that contain them.
_TOKEN_STYLES = (
    (Comment.Preproc, "syntax-keyword"),
    (Comment.PreprocFile, "syntax-string"),
    (Comment, "syntax-comment"),
    (String.Interpol, "syntax-operator"),
    (String.Escape, "syntax-constant"),
    (Number, "syntax-number"),
    (Literal, "syntax-string"),
    (Keyword.Constant, "syntax-constant"),
    (Keyword.Type, "syntax-type"),
    (Keyword, "syntax-keyword"),
    (Operator.Word, "syntax-keyword"),
    (Operator, "syntax-operator"),
    (Name.Function, "syntax-function"),
    (Name.Builtin, "syntax-builtin"),
    (Name.Class, "syntax-type"),
    (Name.Namespace, "syntax-type"),
    (Name.Exception, "syntax-type"),
    (Name.Decorator, "syntax-attribute"),
    (Name.Attribute, "syntax-attribute"),
    (Name.Tag, "syntax-tag"),
    (Name.Variable, "syntax-variable"),
    (Name.Constant, "syntax-constant"),
    (Name.Entity, "syntax-constant"),
    (Generic.Inserted, "syntax-inserted"),
    (Generic.Deleted, "syntax-deleted"),
    (Generic.Heading, "syntax-heading"),
    (Generic.Subheading, "syntax-heading"),
)
STYLES = tuple(dict.fromkeys(name for _, name in _TOKEN_STYLES))

# Files that Pygments doesn't know, or takes for a less likely language.
_LANGUAGES = {
    ".tcss": "css",
    ".jsonc": "json",
    ".ipynb": "json",
    ".canvas": "json",
    ".base": "yaml",
    ".plist": "xml",
    ".csl": "xml",
    ".svelte": "html",
    ".sty": "tex",
    ".cls": "tex",
    ".sql": "sql",
    ".conf": "ini",
    ".gitconfig": "ini",
    ".env": "bash",
}
_SHEBANG = re.compile(r"#!\s*(?:\S*/)?([^/\s]+)(?:\s+(?:-\S+\s+)*([^\s-]\S*))?")

# Which brackets to report when they have no partner, where that isn't all of them. Shell ``case`` patterns
# end with a lone bracket, TeX has intervals such as [0, 1), and a diff shows only part of a file.
_FLAGGED = {"Bash": "([]{}", "Makefile": "([]{}", "TeX": "{}", "Diff": ""}
# Languages whose plain text is prose.
_MARKUP = {"HTML", "XML"}


def for_file(path: Path | None, text: str) -> tuple[bool, Lexer | None]:
    """Decide how to colour a file: whether it is Markdown, and otherwise the language, if it is known."""
    if path is None or (path.suffix and files.is_markdown(path)):
        return True, None
    lexer = _find_lexer(path, text)
    return lexer is None and files.is_markdown(path), lexer


def _find_lexer(path: Path, text: str) -> Lexer | None:
    try:
        if language := _LANGUAGES.get((path.suffix or path.name).lower()):
            return get_lexer_by_name(language)
        if found := find_lexer_class_for_filename(path.name, text[:10_000]):
            return found()
        if shebang := _SHEBANG.match(text):
            program = shebang[2] if shebang[1] == "env" and shebang[2] else shebang[1]
            return get_lexer_by_name(re.sub(r"[\d.]+$", "", program))
    except ClassNotFound:
        pass
    return None


@lru_cache(maxsize=512)
def _style(token: _TokenType) -> str | None:
    return next((name for parent, name in _TOKEN_STYLES if token in parent), None)


def analyse(lexer: Lexer, lines: Sequence[str]) -> tuple[list[list[Span]], Brackets]:
    """Find the styled ranges of every line and match the brackets outside strings and comments."""
    spans: list[list[Span]] = [[] for _ in lines]
    brackets: list[Bracket] = []
    skipped = (String, Comment, Literal.Scalar) + ((Text,) if lexer.name in _MARKUP else ())
    row = column = 0
    # Unlike get_tokens, this leaves the text alone, so positions stay right.
    for _, token, value in lexer.get_tokens_unprocessed("\n".join(lines) + "\n"):
        style = _style(token)
        has_brackets = not any(token in kind for kind in skipped)
        for index, part in enumerate(value.split("\n")):
            if index:
                row, column = row + 1, 0
            if not part or row >= len(lines):
                continue
            if style and not part.isspace():
                spans[row].append(Span(column, column + len(part), style))
            if has_brackets:
                for match in BRACKET.finditer(part):
                    if not part[: match.start()].endswith("\\"):
                        brackets.append(Bracket(row, column + match.start(), match[0]))
            column += len(part)
    return spans, pair(brackets, _FLAGGED.get(lexer.name, "()[]{}"))
