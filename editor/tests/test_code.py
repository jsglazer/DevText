"""Tests for code colouring, brackets, selecting and line wrap."""

from pathlib import Path

import pytest
from textual import events

from devtext import brackets, editor, markdown, settings, syntax
from devtext.app import DevTextApp
from devtext.brackets import Bracket


@pytest.fixture
def make(tmp_path):
    def build(text, name="note.md"):
        path = tmp_path / name
        path.write_text(text)
        return DevTextApp(path, user_styles=tmp_path / "user.tcss")

    return build


def in_text(text):
    lines = text.split("\n")
    return brackets.in_markdown(lines, markdown.scan(lines))


def in_code(name, text):
    lexer = syntax.for_file(Path(name), text)[1]
    return syntax.analyse(lexer, text.split("\n"))


def styles_at(app, row, column):
    return [s.style for s in app.editor.get_line(row).spans if s.start <= column < s.end]


# ----- Languages -----


@pytest.mark.parametrize(
    ("name", "text", "language"),
    [
        ("a.css", "", "CSS"), ("a.tcss", "", "CSS"), ("a.json", "", "JSON"), ("a.sh", "", "Bash"),
        (".zshrc", "", "Bash"), ("a.py", "", "Python"), ("a.swift", "", "Swift"), ("a.do", "", "Stata"),
        ("Makefile", "", "Makefile"), ("run", "#!/bin/zsh\n", "Bash"), ("run", "#!/usr/bin/env python3\n", "Python"),
    ],
)  # fmt: skip
def test_language_is_recognised(name, text, language):
    use_markdown, lexer = syntax.for_file(Path(name), text)
    assert (use_markdown, lexer.name) == (False, language)


@pytest.mark.parametrize(
    ("name", "expected"), [("a.md", True), ("a.txt", True), ("notes", True), ("a.vs", False)]
)
def test_other_files_have_no_language(name, expected):
    assert syntax.for_file(Path(name), "#!nonsense") == (expected, None)
    assert syntax.for_file(None, "") == (True, None)


def test_positions_survive_unusual_text():
    text = "\n\n\ufeffx = '''a\nb'''\n\n"
    spans, _ = in_code("a.py", text)
    lines = text.split("\n")
    assert len(spans) == len(lines)
    strings = [
        (row, lines[row][s.start : s.end])
        for row, found in enumerate(spans)
        for s in found
        if s.style == "syntax-string"
    ]
    assert "".join(part for _, part in strings) == "'''ab'''"
    assert strings[-1][0] == 3


# ----- Brackets -----


def test_pairs_and_leftovers():
    found = brackets.pair(Bracket(0, i, c) for i, c in enumerate("([)]{}"))
    assert found.pairs == {(0, 0): (0, 2), (0, 2): (0, 0), (0, 4): (0, 5), (0, 5): (0, 4)}
    assert found.unclosed == {0: [3, 1]} or found.unclosed == {0: [1, 3]}


@pytest.mark.parametrize(
    ("text", "unclosed"),
    [
        ("a (b", {0: [2]}),
        ("a b)", {0: [3]}),
        ("a (b\nc) d", {}),
        ("a (b\n\nword) d", {0: [2], 2: [4]}),
        ("1) one\n  a) two\n- [ ] three", {}),
        ("the range $[0, 1)$ and `f(`", {}),
        ("$$\n[0, 1)\n$$\n(", {3: [0]}),
        (r"\( and [a](b)", {}),
        ("```sh\ncase x in a) f { ;;\n\n} (\n```", {3: [2]}),
    ],
)
def test_unclosed_in_markdown(text, unclosed):
    assert in_text(text).unclosed == unclosed


@pytest.mark.parametrize(
    ("name", "text", "unclosed"),
    [
        ("a.py", "f('(', x)  # (", {}),
        ("a.py", "f(x\ng[1]", {0: [1]}),
        ("a.json", '{"a": [1, 2}', {0: [6]}),
        ("a.sh", 'case $x in\na) echo "$(f)" ;;\nesac\n{', {3: [0]}),
        ("a.tex", "$[0, 1)$ \\textbf{x", {0: [16]}),
        ("a.html", "<p>1) one :)</p>", {}),
        ("a.diff", "-f(\n+g(x\n", {}),
    ],
)
def test_unclosed_in_code(name, text, unclosed):
    assert in_code(name, text)[1].unclosed == unclosed


async def test_code_is_coloured_and_follows_edits(make):
    app = make("def f(a):\n    return 'x'\n", "a.py")
    async with app.run_test() as pilot:
        await pilot.pause()
        keyword = app.editor._markup_style("syntax-keyword")
        assert keyword in styles_at(app, 0, 0)
        assert app.editor._markup_style("syntax-string") in styles_at(app, 1, 11)
        await pilot.press("i", "#", "space")
        assert app.editor._markup_style("syntax-comment") in styles_at(app, 0, 3)


async def test_large_files_are_coloured_after_a_pause(make, monkeypatch):
    monkeypatch.setattr(editor, "_COLOUR_AT_ONCE", 10)
    app = make("a = 1\nb = (2\nc = 'x'\n", "a.py")
    async with app.run_test() as pilot:
        await pilot.pause()
        string = app.editor._markup_style("syntax-string")
        unclosed = app.editor._markup_style("bracket-unclosed")
        await pilot.press("i", "enter")
        assert string in styles_at(app, 3, 4)
        assert unclosed in styles_at(app, 2, 4)
        await pilot.press("(")
        assert unclosed not in styles_at(app, 1, 0)
        await pilot.pause(0.5)
        assert unclosed in styles_at(app, 1, 0)


async def test_save_as_changes_the_language(make, tmp_path):
    app = make("x = 'a'")
    async with app.run_test() as pilot:
        await pilot.pause()
        app._write(tmp_path / "a.py", None)
        assert app.editor.lexer.name == "Python"
        assert app.editor._markup_style("syntax-string") in styles_at(app, 0, 5)


async def test_bracket_at_the_cursor_and_its_partner(make):
    app = make("a (b [c]\nd) e")
    async with app.run_test() as pilot:
        await pilot.press("l", "l")
        style = app.editor._markup_style("bracket-match")
        assert app.editor._bracket_pair == ((0, 2), (1, 1))
        assert style in styles_at(app, 0, 2)
        assert style in styles_at(app, 1, 1)
        await pilot.press("l")
        assert app.editor._bracket_pair == ()
        # When typing, the bracket just before the cursor counts.
        await pilot.press("i", "escape", "j", "$", "i", "(", "x", ")")
        assert app.editor._bracket_pair[0][0] == 1
        assert len(app.editor._bracket_pair) == 2


# ----- Selecting -----


@pytest.mark.parametrize("key", ["ctrl+@", "ctrl+space"])
@pytest.mark.parametrize(
    ("keys", "copied"),
    [
        ("e", "one"), ("$", "one two"), ("w b w", "one t"), ("j", "one two\nt"), ("right", "on"),
        ("w {0}", None), ("G 0 k {0} {0} e", "one"), ("w w {0} {0} b", "two\nt"), ("", "o"),
    ],
)  # fmt: skip
async def test_control_space_selects(make, key, keys, copied):
    app = make("one two\nthree")
    async with app.run_test() as pilot:
        await pilot.press(key, *keys.format(key).split())
        if copied is None:
            assert app.editor.selection.is_empty
            return
        await pilot.press("ctrl+c")
        assert app.clipboard == copied
        assert app.editor.selection.is_empty
        await pilot.press("l")
        assert app.editor.selection.is_empty


async def test_escape_cancels_a_selection(make):
    app = make("one two")
    async with app.run_test() as pilot:
        await pilot.press("ctrl+@", "w")
        assert app.editor.selected_text == "one "
        await pilot.press("escape", "h")
        assert app.editor.selection.is_empty
        assert app.editor.mode == "navigate"


async def test_a_selection_can_be_replaced_or_made_in_insert_mode(make):
    app = make("one two")
    async with app.run_test() as pilot:
        await pilot.press("ctrl+@", "e", "i", "X")
        assert app.editor.text == "X two"
        await pilot.press("ctrl+@", "end")
        assert app.editor.selected_text == " two"
        await pilot.press("Y", "Z", "left")
        assert app.editor.text == "XYZ"
        assert app.editor.selection.is_empty


@pytest.mark.parametrize("mode", ["navigate", "insert"])
@pytest.mark.parametrize(
    ("key", "selected"),
    [
        ("shift+super+left", "two "), ("shift+super+right", "words"),
        ("shift+home", "two "), ("shift+end", "words"),
        ("shift+super+up", "one\ntwo "), ("shift+super+down", "words\nend"),
    ],
)  # fmt: skip
async def test_shift_command_arrows_select(make, mode, key, selected):
    app = make("one\ntwo words\nend")
    async with app.run_test() as pilot:
        if mode == "insert":
            await pilot.press("i")
        app.editor.go_to(1, 4)
        await pilot.press(key)
        assert app.editor.selected_text == selected
        await pilot.press("ctrl+c")
        assert app.clipboard == selected


async def test_command_arrows_move_and_extend_a_control_space_selection(make):
    app = make("one\ntwo words\nend")
    async with app.run_test() as pilot:
        await pilot.press("super+down")
        assert app.editor.cursor_location == (2, 2)
        await pilot.press("super+up")
        assert app.editor.cursor_location == (0, 0)
        assert app.editor.selection.is_empty
        await pilot.press("ctrl+space", "super+down", "ctrl+c")
        assert app.clipboard == app.editor.text


@pytest.mark.parametrize("key", ["alt+b", "super+b"])
async def test_sidebar_opens_and_closes_in_either_mode(make, key):
    app = make("one")
    async with app.run_test() as pilot:
        for mode in ("navigate", "insert"):
            assert app.editor.mode == mode
            hidden = app.sidebar.has_class("-hidden")
            await pilot.press(key)
            assert app.sidebar.has_class("-hidden") != hidden
            await pilot.press(key)
            assert app.sidebar.has_class("-hidden") == hidden
            app.editor.focus()
            await pilot.press("i")
        assert app.editor.text == "ione"


@pytest.mark.parametrize(
    ("times", "place", "selected"),
    [
        (1, (2, 5), ""), (2, (2, 5), "don't"), (3, (2, 5), "I don't know.\nMore text"),
        (4, (2, 5), "I don't know.\nMore text"), (2, (3, 30), "text"), (2, (1, 0), ""), (3, (1, 0), ""),
        (3, (0, 1), "top"),
    ],
)  # fmt: skip
async def test_clicks_select_a_word_then_the_paragraph(make, times, place, selected):
    app = make("top\n\nI don't know.\nMore text\n\nlast")
    async with app.run_test() as pilot:
        await pilot.pause()
        row, column = place
        text = app.editor.content_region.offset - app.editor.region.offset
        offset = (text.x + app.editor.gutter_width + column, text.y + row)
        await pilot.click(app.editor, offset=offset, times=times)
        assert app.editor.selected_text == selected
        assert not app.screen.selections  # Textual's own selection of whole widgets stays off.
        await pilot.press("ctrl+c")
        assert not selected or app.clipboard == selected
        await pilot.press("h")
        assert app.editor.selection.is_empty


# ----- Lines -----


@pytest.mark.parametrize("mode", ["navigate", "insert"])
@pytest.mark.parametrize(
    ("start", "end", "key", "text", "moved_start", "moved_end"),
    [
        ((1, 1), (1, 1), "up", "bb\na\n\ndd", (0, 1), (0, 1)),
        ((1, 1), (1, 1), "down", "a\n\nbb\ndd", (2, 1), (2, 1)),
        ((0, 0), (0, 0), "up", "a\nbb\n\ndd", (0, 0), (0, 0)),
        ((3, 1), (3, 1), "down", "a\nbb\n\ndd", (3, 1), (3, 1)),
        ((0, 1), (1, 1), "down", "\na\nbb\ndd", (1, 1), (2, 1)),
        # Selected backwards.
        ((3, 1), (1, 1), "up", "bb\n\ndd\na", (2, 1), (0, 1)),
        # The line that the selection ends at the start of stays.
        ((0, 0), (1, 0), "down", "bb\na\n\ndd", (1, 0), (2, 0)),
        ((2, 0), (3, 0), "down", "a\nbb\ndd\n", (3, 0), (3, 0)),
    ],
)  # fmt: skip
async def test_lines_move(make, mode, start, end, key, text, moved_start, moved_end):
    app = make("a\nbb\n\ndd")
    async with app.run_test() as pilot:
        if mode == "insert":
            await pilot.press("i")
        app.editor.selection = editor.Selection(start, end)
        await pilot.press(f"alt+ctrl+{key}")
        assert app.editor.text == text
        assert app.editor.selection == (moved_start, moved_end)
        assert app.editor.mode == mode


async def test_moved_lines_are_undone_and_redone(make):
    app = make("a\nb\nc")
    async with app.run_test() as pilot:
        await pilot.press("alt+ctrl+down", "alt+ctrl+down", "alt+ctrl+down")
        assert (app.editor.text, app.editor.cursor_location) == ("b\nc\na", (2, 0))
        assert app.unsaved
        await pilot.press("u")
        assert (app.editor.text, app.editor.cursor_location) == ("b\na\nc", (1, 0))
        await pilot.press("ctrl+r")
        assert (app.editor.text, app.editor.cursor_location) == ("b\nc\na", (2, 0))
        await pilot.press("u", "u")
        assert app.editor.text == "a\nb\nc"


async def test_control_space_selection_moves_with_its_lines(make):
    app = make("a\nb\nc\nd")
    async with app.run_test() as pilot:
        # The cursor is on the first character of b, which is part of the selection.
        await pilot.press("ctrl+space", "j", "alt+ctrl+down", "alt+ctrl+down")
        assert app.editor.text == "c\nd\na\nb"
        await pilot.press("alt+ctrl+up", "ctrl+c")
        assert app.editor.text == "c\na\nb\nd"
        assert app.clipboard == "a\nb"


async def test_moving_lines_keeps_windows_newlines(make):
    app = make("")
    async with app.run_test() as pilot:
        app.editor.load_text("a\r\nb\r\nc")
        await pilot.press("alt+ctrl+down")
        assert app.editor.text == "b\r\na\r\nc"


@pytest.mark.parametrize(("start", "end"), [("home", "end"), ("super+left", "super+right")])
async def test_start_and_end_of_line(make, start, end):
    app = make("  one two\nthree", "a.xyz")
    async with app.run_test() as pilot:
        await pilot.press("alt+w", end)
        assert app.editor.cursor_location == (0, 8)
        await pilot.press(start)
        assert app.editor.cursor_location == (0, 0)
        await pilot.press("i", end)
        assert app.editor.cursor_location == (0, 9)
        await pilot.press(start)
        assert app.editor.cursor_location == (0, 0)


async def test_wrap_is_toggled_and_remembered(make):
    app = make("word " * 100 + "\nend")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert app.editor.wrapped_document.height > 2
        await pilot.press("alt+w", "$")
        await pilot.pause()
        assert app.editor.wrapped_document.height == 2
        assert app.editor.scroll_x > 0
        assert not settings.load(app.settings_path).wrap
    app = make("word " * 100 + "\nend")
    async with app.run_test() as pilot:
        await pilot.press("$")
        await pilot.pause()
        assert app.editor.wrapped_document.height == 2
        await pilot.press("alt+w")
        await pilot.pause()
        assert app.editor.wrapped_document.height > 2
        assert app.editor.scroll_x == 0
        assert app.editor.render_line(0).text.startswith("word word")


async def test_f_opens_search(make):
    app = make("one two")
    async with app.run_test() as pilot:
        await pilot.press("f", "t", "w")
        assert app.sidebar.search_input.value == "tw"
        assert app.editor.cursor_location == (0, 4)


@pytest.mark.parametrize("key", ["f", "/"])
async def test_typing_fast_after_f_goes_to_the_search_box(make, key):
    app = make("one sum")
    async with app.run_test() as pilot:
        for character in key + "sum":
            app.editor.post_message(events.Key("slash" if character == "/" else character, character))
        await pilot.pause()
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert app.sidebar.search_input.value == "sum"
        await pilot.press("escape", "l")
        assert app.editor.has_focus
        assert app.editor.cursor_location == (0, 5)
