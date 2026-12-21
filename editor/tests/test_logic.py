"""Tests for the parts that need no app."""

import itertools
import os
from pathlib import Path

import pytest

from devtext import files, markdown, motions, recent, search
from devtext.document import TextDocument, has_mixed_newlines


def styled(line, kind=""):
    return {(line[s.start : s.end], s.style) for s in markdown.spans(line, kind) if s.style != "markup"}


# ----- document -----


@pytest.mark.parametrize("text", ["", "a", "a\n", "a\r\nb\r\n", "a\x0cb\u2028c\x85d\n", "\n\n", "é漢🙂\n"])
def test_document_round_trip(text):
    assert TextDocument(text).text == text


def test_replace_range_keeps_unusual_separators():
    document = TextDocument("one\ntwo")
    result = document.replace_range((0, 3), (1, 0), "\u2028x\ny")
    assert document.lines == ["one\u2028x", "ytwo"]
    assert (result.end_location, result.replaced_text) == ((1, 1), "\n")


def test_replace_range_deletes_backwards():
    document = TextDocument("one\ntwo\nthree")
    assert document.replace_range((2, 2), (0, 1), "").replaced_text == "ne\ntwo\nth"
    assert document.lines == ["oree"]


def test_mixed_newlines():
    assert has_mixed_newlines("a\r\nb\n")
    assert not has_mixed_newlines("a\nb\n")


# ----- markdown -----


def test_scan_blocks():
    lines = [
        "---",
        "a: 1",
        "---",
        "# T",
        "text",
        "```py",
        "# no",
        "```",
        "> q",
        "***",
        "#tag",
        "Two",
        "---",
        "- x",
        "---",
    ]
    fm, code = "front-matter", "code-block"
    assert markdown.scan(lines) == [
        fm, fm, fm, "h1", "", code, code, code, "quote", "rule", "", "h2", "markup", "", "rule",
    ]  # fmt: skip


def test_unclosed_front_matter_is_not_front_matter():
    assert markdown.scan(["---", "text"]) == ["rule", ""]


def test_fence_needs_matching_close():
    assert markdown.scan(["````", "```", "````", "x"]) == ["code-block"] * 3 + [""]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("**b** and *i*", {("b", "bold"), ("i", "italic")}),
        ("***x***", {("x", "bold"), ("x", "italic")}),
        ("**a *b* c**", {("a *b* c", "bold"), ("b", "italic")}),
        ("*a **b** c*", {("a **b** c", "italic"), ("b", "bold")}),
        ("snake_case_name and 2 * 3 * 4", set()),
        ("`**no**`", {("`**no**`", "code")}),
        (r"\*no\*", set()),
        ("[t](http://u.v/a_(b)_c)", {("t", "link"), ("http://u.v/a_(b)_c", "url")}),
        ("[[Note|alias]] #tag/sub #1", {("Note|alias", "link"), ("#tag/sub", "tag")}),
        ("cost $x^2$ and $5 or $10", {("$x^2$", "math")}),
        ("~~s~~ ==h== %%c%%", {("s", "strike"), ("h", "highlight"), ("%%c%%", "comment")}),
        ("- [ ] task", {("- [ ]", "list-marker")}),
        ("12. item", {("12.", "list-marker")}),
    ],
)
def test_inline(line, expected):
    assert styled(line) == expected


def test_spans_stay_inside_the_line():
    for line in ["# ", "#", ">", "**", "[](", "$$", "``", "- ", "***a**", "\\"]:
        kind = markdown.scan([line])[0]
        for span in markdown.spans(line, kind):
            assert 0 <= span.start <= span.end <= len(line)


def test_every_span_style_is_declared():
    line = r"***a*** `b` $c$ [d](e) [[f]] #g ~~h~~ ==i== %%j%% https://k.l \*"
    assert {s.style for s in markdown.spans(line)} <= set(markdown.STYLES)


def test_long_line_is_fast():
    import time

    start = time.perf_counter()
    markdown.spans("*a _b [c $d `e **f " * 3000)
    assert time.perf_counter() - start < 2


def test_outline():
    lines = ["# One ##", "```", "# no", "```", "### **Two** [[a|b]]", "Set", "==="]
    assert markdown.outline(lines, markdown.scan(lines)) == [(1, "One", 0), (3, "Two b", 4), (1, "Set", 5)]


# ----- motions -----

LINES = ["foo bar.baz  qux", "", "  second line", "last"]


@pytest.mark.parametrize(
    ("key", "path"),
    [
        ("w", [(0, 0), (0, 4), (0, 7), (0, 8), (0, 13), (1, 0), (2, 2), (2, 9), (3, 0), (3, 3), (3, 3)]),
        ("e", [(0, 0), (0, 2), (0, 6), (0, 7), (0, 10), (0, 15), (2, 7), (2, 12), (3, 3), (3, 3)]),
        ("b", [(3, 3), (3, 0), (2, 9), (2, 2), (1, 0), (0, 13), (0, 8), (0, 7), (0, 4), (0, 0), (0, 0)]),
        ("}", [(0, 3), (1, 0), (3, 3), (3, 3)]),
        ("{", [(3, 2), (1, 0), (0, 0), (0, 0)]),
        ("l", [(3, 2), (3, 3), (3, 3)]),
        ("h", [(0, 1), (0, 0), (0, 0)]),
    ],
)
def test_motion_path(key, path):
    for before, after in itertools.pairwise(path):
        assert motions.move(LINES, before, key) == after


def test_line_motions_and_counts():
    assert motions.move(LINES, (2, 5), "0") == (2, 0)
    assert motions.move(LINES, (2, 5), "^") == (2, 2)
    assert motions.move(LINES, (2, 5), "$") == (2, 12)
    assert motions.move(LINES, (2, 5), "$", 2) == (3, 3)
    assert motions.move(LINES, (0, 0), "w", 3) == (0, 8)
    assert motions.move(LINES, (0, 0), "w", 999999) == (3, 3)


@pytest.mark.parametrize("key", list(motions.MOTIONS))
@pytest.mark.parametrize("lines", [[""], ["", ""], ["   "], ["a"], ["a", "   ", "é漢 b"]])
def test_motions_stay_in_bounds(key, lines):
    for row, line in enumerate(lines):
        for column in range(len(line) + 1):
            position = motions.move(lines, (row, column), key)
            assert position == motions.clamp(lines, position)


# ----- search -----


def test_search_smartcase_and_literal():
    lines = ["Cat cat", "a.c abc"]
    assert len(search.find_all(lines, "cat")) == 2
    assert len(search.find_all(lines, "Cat")) == 1
    assert search.find_all(lines, "a.c") == [(1, 0, 3)]
    assert search.find_all(lines, "") == []


def test_next_index_wraps():
    matches = search.find_all(["x x", "x"], "x")
    assert search.next_index(matches, (0, 0), 1) == 1
    assert search.next_index(matches, (1, 0), 1) == 0
    assert search.next_index(matches, (0, 0), -1) == 2
    assert search.next_index([], (0, 0), 1) is None


def test_excerpt_marks_the_match():
    line = "a long line of words before the needle and after"
    match = search.find_all([line], "needle")[0]
    text, start, end = search.excerpt(line, match)
    assert text[start:end] == "needle"
    assert text.startswith("…")


# ----- files -----


def test_save_keeps_permissions_links_and_inode(tmp_path):
    real = tmp_path / "real.md"
    real.write_text("old")
    real.chmod(0o600)
    link = tmp_path / "link.md"
    link.symlink_to(real)
    inode = real.stat().st_ino
    stamp = files.save(link, "new\r\n\u2028")
    assert real.read_bytes() == "new\r\n\u2028".encode()
    assert link.is_symlink()
    assert (real.stat().st_ino, real.stat().st_mode & 0o777) == (inode, 0o600)
    assert files.load(link) == ("new\r\n\u2028", stamp)


def test_load_problems(tmp_path):
    assert files.load(tmp_path / "new.md") == ("", None)
    with pytest.raises(files.FileError, match="folder"):
        files.load(tmp_path)
    binary = tmp_path / "b"
    binary.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(files.FileError, match="UTF-8"):
        files.load(binary)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_failed_save_keeps_a_recovery_copy(tmp_path):
    path = tmp_path / "locked.md"
    path.write_text("old")
    path.chmod(0o400)
    with pytest.raises(files.FileError) as caught:
        files.save(path, "precious")
    recovery = str(caught.value).rpartition("Your text is in ")[2]
    assert Path(recovery).read_text() == "precious"
    os.unlink(recovery)
    assert path.read_text() == "old"


def test_recent_files_are_newest_first_without_repeats(tmp_path):
    store = tmp_path / "config" / "recent.json"
    paths = [tmp_path / f"{n}.txt" for n in range(recent.LIMIT + 5)]
    for path in paths:
        path.write_text("")
        recent.add(store, path)
    recent.add(store, paths[-3])
    loaded = recent.load(store)
    assert loaded[:3] == [paths[-3], paths[-1], paths[-2]]
    assert len(loaded) == recent.LIMIT
    paths[-1].unlink()
    assert paths[-1] not in recent.load(store)


@pytest.mark.parametrize("content", ["{", "{}", "[1, null]"])
def test_damaged_recent_files_are_empty(tmp_path, content):
    store = tmp_path / "recent.json"
    store.write_text(content)
    assert recent.load(store) == []
