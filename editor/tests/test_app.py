"""Tests that drive the whole app with keys."""

import os
import re
from concurrent.futures import ThreadPoolExecutor

import pytest
from textual import events

from devtext import __version__, files, host, recent, settings
from devtext.app import DevTextApp
from devtext.dialogs import ChoiceDialog, CommandsDialog, OpenDialog, PathDialog

SAMPLE = """# Title

Some **bold** text with a cat.

## Second

Another cat sits here.
"""


@pytest.fixture
def make(tmp_path):
    def build(text=SAMPLE, name="note.md"):
        path = tmp_path / name
        path.write_text(text)
        return DevTextApp(path, user_styles=tmp_path / "user.tcss")

    return build


async def test_starts_in_navigate_mode_and_letters_do_not_type(make):
    app = make()
    async with app.run_test() as pilot:
        assert app.editor.mode == "navigate"
        await pilot.press("x", "z", "q", "tab", "delete", "ctrl+k", "ctrl+x", "ctrl+w")
        app.post_message(events.Paste("pasted"))
        await pilot.pause()
        assert app.editor.text == SAMPLE
        assert not app.unsaved


async def test_insert_then_escape(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("l", "i", "X", "Y", "escape")
        assert app.editor.text == "aXYbc"
        assert app.editor.mode == "navigate"
        assert app.editor.cursor_location == (0, 2)
        await pilot.press("u")
        assert app.editor.text == "abc"
        assert not app.unsaved


async def test_only_i_enters_insert_mode(make):
    app = make("abc\ndef")
    async with app.run_test() as pilot:
        for key in [
            *"abcdeghjklnpqrtuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
            "enter",
            "space",
            "tab",
            "backspace",
        ]:
            await pilot.press(key)
            assert app.editor.mode == "navigate", key
        assert app.editor.text == "abc\ndef"
        await pilot.press("i")
        assert app.editor.mode == "insert"


async def test_control_keys_move_and_delete_in_insert_mode(make):
    app = make("one two\nthree")
    async with app.run_test() as pilot:
        await pilot.press("i")
        for key, expected in [
            ("ctrl+f", (0, 1)), ("ctrl+n", (1, 1)), ("ctrl+b", (1, 0)), ("ctrl+p", (0, 0)),
            ("ctrl+e", (0, 7)), ("ctrl+a", (0, 0)),
        ]:  # fmt: skip
            await pilot.press(key)
            assert app.editor.cursor_location == expected, key
        await pilot.press("ctrl+d", "ctrl+f", "ctrl+h")
        assert app.editor.text == "e two\nthree"
        await pilot.press("ctrl+f", "ctrl+k")
        assert app.editor.text == "e\nthree"
        assert app.editor.mode == "insert"
        assert app.editor.has_focus


async def test_s_saves(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X", "escape", "s")
        await pilot.pause()
        assert app.path.read_text() == "Xabc"
        assert app.editor.mode == "navigate"


async def test_o_opens_another_file(make, tmp_path, monkeypatch):
    monkeypatch.delenv("DEVTEXT_HOST", raising=False)
    app = make("abc")
    (tmp_path / "other.md").write_text("# Other")
    async with app.run_test() as pilot:
        await pilot.press("i", "X", "escape", "o")
        await pilot.pause()
        assert isinstance(app.screen, ChoiceDialog)
        await pilot.press("enter")
        await pilot.pause()
        assert app.path.read_text() == "Xabc"
        assert isinstance(app.screen, OpenDialog)
        await pilot.press(*"none", "enter")
        assert isinstance(app.screen, OpenDialog)
        app.screen.query_one("#path").value = str(tmp_path / "other.md")
        await pilot.press("enter")
        await pilot.pause()
        assert app.editor.text == "# Other"
        assert app.path == tmp_path / "other.md"
        assert not app.unsaved


async def test_o_asks_the_mac_app_to_open(make, monkeypatch):
    monkeypatch.setenv("DEVTEXT_HOST", "1")
    app = make()
    async with app.run_test() as pilot:
        written = []
        monkeypatch.setattr(app._driver, "write", written.append)
        await pilot.press("o")
        await pilot.pause()
        assert host.title_sequence("DEVTEXT;open") in written
        assert len(app.screen_stack) == 1


async def test_m_lists_the_commands(make):
    app = make()
    async with app.run_test(size=(100, 24)) as pilot:
        await pilot.press("m")
        await pilot.pause()
        assert isinstance(app.screen, CommandsDialog)
        await pilot.press("G")
        await pilot.pause()
        assert app.screen.query_one("#commands").scroll_y > 0
        await pilot.press("m")
        await pilot.pause()
        assert len(app.screen_stack) == 1
        assert app.editor.has_focus


async def test_line_numbers_are_remembered(make):
    app = make()
    async with app.run_test() as pilot:
        assert not app.editor.show_line_numbers
        await pilot.press("alt+l")
        await pilot.pause()
        assert app.editor.render_line(0).text.strip().startswith("1  # Title")
    app = make()
    async with app.run_test() as pilot:
        assert app.editor.show_line_numbers
        await pilot.press("i", "alt+l")
        assert not app.editor.show_line_numbers
        assert app.editor.text == SAMPLE


async def test_damaged_settings_give_the_defaults(make, tmp_path):
    for content in ("{", "[]", '{"line_numbers": 3}'):
        (tmp_path / "settings.json").write_text(content)
        assert not make().settings.line_numbers


async def test_option_tab_moves_through_the_sidebar(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.press("alt+b", "i", "alt+tab")
        assert app.sidebar.display
        assert app.editor.mode == "navigate"
        assert app.sidebar.outline.has_focus
        await pilot.press("alt+tab")
        assert app.sidebar.search_input.has_focus
        await pilot.press("alt+tab")
        assert app.sidebar.outline.has_focus
        await pilot.press("alt+tab", "c", "a", "t", "alt+tab")
        assert app.sidebar.results.has_focus
        await pilot.press("alt+shift+tab")
        assert app.sidebar.search_input.has_focus
        await pilot.press("escape")
        assert app.editor.has_focus


async def test_paste_in_insert_mode_keeps_line_breaks(make):
    app = make("")
    async with app.run_test() as pilot:
        await pilot.press("i")
        app.post_message(events.Paste("one\ntwo"))
        await pilot.pause()
        assert app.editor.text == "one\ntwo"


async def test_navigation_keys(make):
    app = make("\n".join(f"line {n}" for n in range(1, 41)))
    async with app.run_test(size=(100, 24)) as pilot:
        editor = app.editor
        for keys, expected in [
            ("5 j", (5, 0)), ("k", (4, 0)), ("G", (39, 0)), ("j", (39, 0)), ("g g", (0, 0)), ("k", (0, 0)),
            ("1 0 G", (9, 0)), ("7 g g", (6, 0)), ("w", (6, 5)), ("0", (6, 0)), ("$", (6, 5)), ("j", (7, 5)),
        ]:  # fmt: skip
            await pilot.press(*keys.replace("$", "dollar_sign").split())
            assert editor.cursor_location == expected, keys
        await pilot.press("g", "g", "ctrl+d")
        half = editor.cursor_location[0]
        assert half > 5
        await pilot.press("ctrl+u")
        assert editor.cursor_location == (0, 0)


async def test_j_walks_wrapped_rows(make):
    app = make("word " * 100 + "\nend")
    async with app.run_test(size=(100, 24)) as pilot:
        await pilot.press("j")
        row, column = app.editor.cursor_location
        assert row == 0
        assert column > 0
        await pilot.press("9", "9", "j")
        assert app.editor.cursor_location[0] == 1


async def test_text_is_shown_raw_with_styles(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.pause()
        line = app.editor.get_line(2)
        assert line.plain == "Some **bold** text with a cat."
        bold = [span for span in line.spans if (span.start, span.end) == (7, 11)]
        assert bold[0].style.bold
        assert bold[0].style.color.triplet.hex == "#f8f8f3"
        assert app.editor.get_line(0).spans[-1].style.color.triplet.hex == "#f8d2a4"


async def test_outline_follows_and_jumps(make):
    app = make()
    async with app.run_test() as pilot:
        assert [h.title for h in app.sidebar.headings] == ["Title", "Second"]
        await pilot.press("G")
        assert app.sidebar.outline.highlighted == 1
        await pilot.press("alt+t", "k", "enter")
        assert app.editor.has_focus
        assert app.editor.cursor_location == (0, 0)
        await pilot.press("j", "i", "#", "space", "N", "e", "w", "enter", "escape")
        assert [h.title for h in app.sidebar.headings] == ["Title", "New", "Second"]


async def test_outline_jumps_correctly_after_lines_move(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.press("j", "i", "a", "enter", "b", "enter", "escape", "alt+t", "G", "enter")
        assert app.editor.document.lines[app.editor.cursor_location[0]] == "## Second"


async def test_search(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.press("/", "c", "a", "t")
        assert len(app.matches) == 2
        assert app.editor.cursor_location == (2, 26)
        await pilot.press("enter")
        assert app.editor.has_focus
        await pilot.press("n")
        assert app.editor.cursor_location == (6, 8)
        await pilot.press("n")
        assert app.editor.cursor_location == (2, 26)
        await pilot.press("N")
        assert app.editor.cursor_location == (6, 8)
        await pilot.press("alt+f", "z", "z")
        assert app.matches == []
        await pilot.press("escape")
        assert app.editor.has_focus


async def test_save(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X")
        assert app.unsaved
        await pilot.press("alt+s")
        assert app.path.read_text() == "Xabc"
        assert not app.unsaved
        assert app.editor.mode == "insert"


async def test_save_warns_when_file_changed_on_disk(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X")
        app.path.write_text("from elsewhere")
        await pilot.press("alt+s")
        assert isinstance(app.screen, ChoiceDialog)
        await pilot.press("escape")
        assert app.path.read_text() == "from elsewhere"
        await pilot.press("alt+s", "right", "enter")
        assert app.path.read_text() == "Xabc"


async def test_save_as_asks_before_replacing_outside_changes(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X")
        app.path.write_text("from elsewhere")
        await pilot.press("alt+s", "enter")
        assert isinstance(app.screen, PathDialog)
        await pilot.press("enter")
        assert isinstance(app.screen, PathDialog)
        assert app.path.read_text() == "from elsewhere"
        await pilot.press("enter")
        assert app.path.read_text() == "Xabc"


async def test_save_as_to_the_unchanged_file_needs_one_enter(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X")
        app.action_save_as()
        await pilot.pause()
        await pilot.press("enter")
        assert app.path.read_text() == "Xabc"


async def test_untitled_save_as(tmp_path):
    app = DevTextApp(user_styles=tmp_path / "user.tcss")
    (tmp_path / "taken.md").write_text("old")
    async with app.run_test() as pilot:
        await pilot.press("i", "h", "i", "alt+s")
        assert isinstance(app.screen, PathDialog)
        field = app.screen.query_one("#path")
        field.value = str(tmp_path / "taken.md")
        await pilot.pause()
        await pilot.press("enter")
        assert isinstance(app.screen, PathDialog)
        assert (tmp_path / "taken.md").read_text() == "old"
        await pilot.press("enter")
        assert (tmp_path / "taken.md").read_text() == "hi"
        assert app.path == tmp_path / "taken.md"


async def test_quit_clean(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.press("alt+q")
        await pilot.pause()
        assert not app.is_running or app._exit


@pytest.mark.parametrize(
    ("keys", "saved", "exits"),
    [(["enter"], "Xabc", True), (["right", "enter"], "abc", True), (["escape"], "abc", False)],
)
async def test_quit_unsaved(make, keys, saved, exits):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X", "alt+q")
        assert isinstance(app.screen, ChoiceDialog)
        await pilot.press(*keys)
        await pilot.pause()
        assert app._exit == exits
        assert app.path.read_text() == saved


async def test_user_styles_apply_reload_and_survive_errors(make):
    app = make()
    app.user_styles.write_text(".editor--h1 { color: #112233; }")

    def heading_colour():
        return app.editor.get_line(0).spans[-1].style.color.triplet.hex

    async with app.run_test() as pilot:
        await pilot.pause()
        assert heading_colour() == "#112233"
        app.user_styles.write_text(".editor--h1 { color: #445566; } /* longer */")
        app.check_styles()
        await pilot.pause()
        assert heading_colour() == "#445566"
        app.user_styles.write_text(".editor--h1 { color: nonsense")
        app.check_styles()
        await pilot.pause()
        assert heading_colour() == "#445566"
        app.user_styles.unlink()
        app.check_styles()
        await pilot.pause()
        assert heading_colour() == "#f8d2a4"


async def test_edit_styles_creates_a_copy(make):
    app = make()
    async with app.run_test() as pilot:
        app.action_edit_styles()
        await pilot.pause()
        assert app.path == app.user_styles
        assert "$peach" in app.editor.text
        assert not app.editor.use_markdown


async def test_sidebar_toggle(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.press("alt+b")
        assert not app.sidebar.display
        await pilot.press("alt+f")
        assert app.sidebar.display


def test_host_title(monkeypatch, tmp_path):
    monkeypatch.setenv("DEVTEXT_HOST", "1")
    assert host.title(tmp_path / "a;é.md", True, "#282a35").startswith("DEVTEXT;1;#282a35;/")
    assert host.title(tmp_path / "a;é.md", True, "#282a35").endswith("a%3B%C3%A9.md")
    monkeypatch.delenv("DEVTEXT_HOST")
    assert host.title(None, False, "#282a35") == "Untitled — DevText"


async def test_cursor_line_does_not_hide_markup_backgrounds(make):
    app = make("==marked== text")
    async with app.run_test() as pilot:
        await pilot.pause()
        segments = [s for s in app.editor.render_line(0) if "marked" in s.text]
        assert segments[0].style.bgcolor.triplet.hex == "#f8d2a4"


async def test_dialog_buttons_show_their_labels(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X", "alt+q")
        await pilot.pause()
        for button in app.screen.query("Button"):
            assert button.content_size.height == 1


async def test_j_stops_on_the_last_character_but_remembers_the_column(make):
    app = make("a long line\nabc\n\na long line")
    async with app.run_test() as pilot:
        await pilot.press("7", "l", "j")
        assert app.editor.cursor_location == (1, 2)
        await pilot.press("j")
        assert app.editor.cursor_location == (2, 0)
        await pilot.press("j")
        assert app.editor.cursor_location == (3, 7)


async def test_quitting_with_edits_still_queued_does_not_crash(make):
    app = make("text " * 2000)
    async with app.run_test() as pilot:
        await pilot.press("i")
        for _ in range(20):
            app.editor.insert("x")
    assert app._exception is None


def bar(app):
    return app.query_one("#command-bar").render().plain


async def test_command_bar_shows_the_time_and_command(make):
    app = make()
    async with app.run_test() as pilot:
        for keys, expected in [
            ("j", "Down: j"), ("3 l", "Right: 3l"), ("g g", "Top: gg"), ("4 G", "Go to line 4: 4G"),
            ("2 g g", "Go to line 2: 2gg"), ("ctrl+d", "Half a page down: ^d"), ("s", "Saved note.md"),
            ("alt+l", "Show line numbers"), ("i", "Insert mode: i"), ("ctrl+e", "End of line: ^e"),
            ("x", "End of line: ^e"), ("escape", "Navigate mode: esc"), ("u", "Undo: u"),
            ("alt+b", "Hide sidebar"), ("/ c a t enter", "Go to result: cat (1 of 2)"),
        ]:  # fmt: skip
            await pilot.press(*keys.split())
            await pilot.pause()
            assert re.fullmatch(r"\d\d-\d\d \d\d:\d\d:\d\d " + re.escape(expected), bar(app)), (
                keys,
                bar(app),
            )


async def test_bars_and_sidebar_do_not_overlap(make):
    app = make()
    async with app.run_test(size=(100, 24)):
        assert app.query_one("#command-bar").region.y == 23
        assert app.status.region.y == 22
        assert app.sidebar.region.bottom == app.editor.region.bottom == 22


async def test_arrows_move_through_results_from_the_search_box(make):
    app = make("cat\ncat\ncat")
    async with app.run_test() as pilot:
        await pilot.press("/", "c", "a", "t")
        for key, row in [("down", 1), ("down", 2), ("down", 0), ("up", 2), ("up", 1)]:
            await pilot.press(key)
            assert app.editor.cursor_location == (row, 0)
            assert app.sidebar.results.highlighted == row
            assert app.sidebar.search_input.has_focus
        await pilot.press("enter")
        assert app.editor.has_focus
        assert app.editor.cursor_location == (1, 0)
        # Editing forgets the place in the results. Return still goes to one.
        await pilot.press("i", "x", "escape", "/")
        assert app.match_index is None
        await pilot.press("enter")
        assert app.editor.has_focus
        assert app.match_index == 1
        await pilot.press("/", "z", "down", "up", "enter")
        assert app.sidebar.search_input.has_focus


async def test_recent_files_open_from_the_sidebar(make, tmp_path, monkeypatch):
    monkeypatch.delenv("DEVTEXT_HOST", raising=False)
    async with make("one", "one.md").run_test():
        pass
    app = make("two", "two.json")
    async with app.run_test() as pilot:
        assert [path.name for path in app.sidebar.recent_files] == ["two.json", "one.md"]
        await pilot.press("ctrl+tab")
        assert app.sidebar.recent.display
        assert not app.sidebar.outline.display
        assert app.editor.has_focus
        await pilot.press("alt+tab")
        assert app.sidebar.recent.has_focus
        await pilot.press("ctrl+tab")
        assert app.sidebar.outline.has_focus
        await pilot.press("alt+r", "G", "enter")
        await pilot.pause()
        assert app.editor.text == "one"
        assert app.editor.has_focus
        assert [path.name for path in app.sidebar.recent_files] == ["one.md", "two.json"]
        names = [command.title for command in app.get_system_commands(app.screen)]
        assert "Open recent: two.json" in names
        assert "Open recent: one.md" not in names
        (tmp_path / "two.json").unlink()
        app.open_recent(tmp_path / "two.json")
        assert app.path.name == "one.md"
    app = make("three", "three.md")
    async with app.run_test():
        assert app.sidebar.recent.display


async def test_recent_files_use_a_new_window_in_the_mac_app(make, tmp_path, monkeypatch):
    monkeypatch.setenv("DEVTEXT_HOST", "1")
    app = make("abc")
    other = tmp_path / "a b.txt"
    other.write_text("x")
    async with app.run_test() as pilot:
        recent.add(app.recent_path, other)
        app.check_recent()
        written = []
        monkeypatch.setattr(app._driver, "write", written.append)
        await pilot.press("alt+r", "g", "enter")
        await pilot.pause()
        assert any(text.startswith("\x1b]2;DEVTEXT;open;/") and "a%20b.txt" in text for text in written)
        assert app.editor.text == "abc"


async def test_windows_keep_each_others_options(make):
    first, second = make(), make()
    async with first.run_test() as pilot:
        await pilot.press("alt+l")
    async with second.run_test() as pilot:
        await pilot.press("ctrl+tab")
    saved = make().settings
    assert saved.line_numbers
    assert saved.recent_files


@pytest.mark.parametrize("name", ["a.txt", "a.json", "a.vs", "a.py", "a.yaml", "a.unknown", "Makefile"])
async def test_any_text_format_opens(make, name):
    app = make('{"a": 1}\n# b\n', name)
    async with app.run_test() as pilot:
        await pilot.press("i", "x", "escape", "s")
        assert app.path.read_text() == 'x{"a": 1}\n# b\n'


async def test_version_is_in_the_bottom_right_of_the_status_bar(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.pause()
        version = app.status.query_one("#version")
        assert str(version.render()) == f"v{__version__}"
        assert version.region.right == app.size.width


async def test_saving_remembers_the_last_edited_file(make):
    app = make()
    async with app.run_test() as pilot:
        assert settings.load(app.settings_path).last_edited == ""
        await pilot.press("i", "x", "escape", "s")
        assert settings.load(app.settings_path).last_edited == str(app.path)
        await pilot.press("alt+l")
        assert settings.load(app.settings_path).last_edited == str(app.path)


async def outside_change(app, pilot, text):
    app.path.write_text(text)
    for _ in range(2):
        app.check_file()
    await pilot.pause()


async def test_an_outside_change_shows_and_keeps_the_place(make):
    app = make("one\ntwo\nthree")
    async with app.run_test() as pilot:
        await pilot.press("j", "l")
        await outside_change(app, pilot, "zero\none\ntwo and more")
        assert app.editor.text == "zero\none\ntwo and more"
        assert app.editor.cursor_location == (1, 1) and not app.unsaved
        # A shorter file moves the cursor back to its end.
        await pilot.press("G")
        await outside_change(app, pilot, "x")
        assert app.editor.text == "x" and app.editor.cursor_location[0] == 0
        await pilot.press("i", "Y", "alt+s")
        assert app.path.read_text() in {"Yx", "xY"} and not app.unsaved


async def test_an_outside_change_leaves_unsaved_text_alone(make):
    app = make("abc")
    async with app.run_test() as pilot:
        await pilot.press("i", "X")
        await outside_change(app, pilot, "from elsewhere")
        assert app.editor.text == "Xabc" and app.unsaved
        assert len(app._notifications) == 1
        app.check_file()
        assert len(app._notifications) == 1
        # Refreshing asks first, and Esc keeps the text.
        await pilot.press("alt+shift+r")
        assert isinstance(app.screen, ChoiceDialog)
        await pilot.press("escape")
        assert app.editor.text == "Xabc"
        await pilot.press("alt+shift+r", "right", "enter")
        assert app.editor.text == "from elsewhere" and not app.unsaved


async def test_a_deleted_file_keeps_its_text(make):
    app = make("abc")
    async with app.run_test() as pilot:
        app.path.unlink()
        app.check_file()
        app.check_file()
        await pilot.press("alt+shift+r")
        assert app.editor.text == "abc"


def test_recovery_copies_are_found(tmp_path, monkeypatch):
    monkeypatch.setattr(files.tempfile, "tempdir", str(tmp_path))
    path = tmp_path / "docs" / "b.md"
    path.parent.mkdir()
    path.write_text("saved")
    old = files.time.time() - 60
    for name, text in {
        "devtext-x1-b.md": "lost",
        "devtext-x2-b.md": "saved",
        "devtext-x3-a-b.md": "other",
    }.items():
        (tmp_path / name).write_text(text)
        os.utime(tmp_path / name, (old, old))
    (tmp_path / "devtext-x4-b.md").write_text("being saved now")
    assert files.recovery_copies(path) == [tmp_path / "devtext-x1-b.md"]


def test_windows_do_not_lose_each_others_options(tmp_path):
    path = tmp_path / "config" / "settings.json"
    with ThreadPoolExecutor(8) as pool:
        list(
            pool.map(
                lambda n: settings.change(path, **{("wrap", "line_numbers")[n % 2]: n % 2 == 1}), range(40)
            )
        )
    saved = settings.load(path)
    assert saved.line_numbers and not saved.wrap
    assert [item.name for item in path.parent.iterdir()] == ["settings.json"]
