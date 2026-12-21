"""The DevText application."""

import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.screen import Screen
from textual.widgets import Input, OptionList, TextArea

from . import files, host, search
from .dialogs import ChoiceDialog, PathDialog
from .document import has_mixed_newlines
from .editor import Editor
from .markdown import outline
from .widgets import Sidebar, StatusBar

DEFAULT_STYLES = Path(__file__).with_name("devtext.tcss")
USER_STYLES = Path.home() / ".config" / "devtext" / "devtext.tcss"

_WORD = re.compile(r"\w+(?:['’\-]\w+)*")


class DevTextApp(App[None]):
    TITLE = "DevText"
    BINDINGS = [
        Binding("ctrl+s", "save", "Save", priority=True),
        Binding("f12", "save_as", "Save as", priority=True),
        Binding("ctrl+f", "search", "Search", priority=True),
        Binding("ctrl+t", "outline", "Outline", priority=True),
        Binding("ctrl+b", "toggle_sidebar", "Sidebar", priority=True),
        Binding("ctrl+q", "request_quit", "Quit", priority=True),
        Binding("escape", "focus_editor", show=False),
    ]

    def __init__(self, path: Path | None = None, *, user_styles: Path = USER_STYLES) -> None:
        self.user_styles = user_styles
        super().__init__(css_path=DEFAULT_STYLES)
        self.path = path.expanduser().absolute() if path else None
        text, self._stamp = files.load(self.path) if self.path else ("", None)
        self._mixed_newlines = has_mixed_newlines(text)
        self._initial_text = text
        self._saved_text = ""
        self.unsaved = False
        self.words = 0
        self.matches: list[search.Match] = []
        self.match_index: int | None = None
        self._styles_stamp: files.Stamp | None = None
        self._styles_checked = False

    def compose(self) -> ComposeResult:
        yield Sidebar()
        yield StatusBar()
        yield Editor(self._initial_text, use_markdown=files.is_markdown(self.path), id="editor")

    @property
    def editor(self) -> Editor:
        # Look on the main screen: a dialog may be on top.
        return self.screen_stack[0].query_one("#editor", Editor)

    @property
    def sidebar(self) -> Sidebar:
        return self.screen_stack[0].query_one(Sidebar)

    @property
    def status(self) -> StatusBar:
        return self.screen_stack[0].query_one(StatusBar)

    @property
    def _shutting_down(self) -> bool:
        """True once the widgets are going away. Messages can still arrive after that."""
        return self._exit or not self.screen_stack

    def on_mount(self) -> None:
        self._saved_text = self.editor.text
        self.check_user_styles()
        self.set_interval(0.5, self.check_user_styles)
        self.editor.focus()
        self._refresh_document()
        self._refresh_mode()
        if self._mixed_newlines:
            self.notify(
                "This file mixes line endings. Saving will make them all the same.", severity="warning"
            )

    # ----- Keeping the display up to date -----

    @on(TextArea.Changed, "#editor")
    def _editor_changed(self) -> None:
        if self._shutting_down:
            return
        self._set_unsaved(self.editor.text != self._saved_text)
        self._refresh_document()

    def _refresh_document(self) -> None:
        editor = self.editor
        self.sidebar.show_outline(outline(editor.document.lines, editor.line_kinds))
        self.words = sum(1 for _ in _WORD.finditer(editor.text))
        if self.sidebar.search_input.value:
            self._run_search(keep_position=True)
        self._refresh_cursor()

    @on(TextArea.SelectionChanged, "#editor")
    def _refresh_cursor(self) -> None:
        if self._shutting_down:
            return
        row, column = self.editor.cursor_location
        self.sidebar.follow_cursor(row)
        name = self.path.name if self.path else "Untitled"
        self.status.show_info(name, self.unsaved, self.words, row, column, self.editor.pending_keys)

    @on(Editor.ModeChanged)
    def _refresh_mode(self) -> None:
        if self._shutting_down:
            return
        self.status.show_mode(self.editor.mode)
        self._refresh_cursor()

    def _set_unsaved(self, unsaved: bool) -> None:
        if unsaved != self.unsaved:
            self.unsaved = unsaved
            self._write_title()

    def _write_title(self) -> None:
        if self._driver is not None and not self.is_headless:
            background = self.editor.styles.background.rgb
            text = host.title(self.path, self.unsaved, "#{:02x}{:02x}{:02x}".format(*background))
            self._driver.write(host.title_sequence(text))

    # ----- Styles -----

    def check_user_styles(self) -> None:
        """Load the user's stylesheet when it appears, changes or goes away."""
        if self._shutting_down:
            return
        try:
            current = files.stamp(self.user_styles)
        except files.FileError:
            return
        if current == self._styles_stamp and self._styles_checked:
            return
        self._styles_checked = True
        previous, self._styles_stamp = self._styles_stamp, current
        if current is not None:
            self._load_styles([DEFAULT_STYLES, self.user_styles])
        elif previous is not None:
            self._load_styles([DEFAULT_STYLES])
        self.call_after_refresh(self._write_title)

    def _load_styles(self, paths: list[Path]) -> None:
        # Start from the built-in widget rules, then add the files.
        stylesheet = self.stylesheet.copy()
        try:
            for source in [key for key in stylesheet.source if key[0] == str(self.user_styles)]:
                del stylesheet.source[source]
            stylesheet.read_all(paths)
            stylesheet.parse()
        except Exception as error:  # noqa: BLE001 - Textual raises unrelated types for bad CSS.
            self.log.error(error)
            self.notify(
                f"{self.user_styles.name} has an error, so it was not applied. {_first_line(error)}",
                title="Styles",
                severity="error",
                markup=False,
            )
            return
        self.stylesheet = stylesheet
        for screen in self.screen_stack:
            stylesheet.update(screen)
        self.refresh_css(animate=False)
        self.editor.notify_style_update()
        self.status.show_mode(self.editor.mode)
        self._refresh_cursor()

    def action_edit_styles(self) -> None:
        """Create the user's stylesheet if needed, then open it here."""

        def open_styles() -> None:
            try:
                if not self.user_styles.exists():
                    self.user_styles.parent.mkdir(parents=True, exist_ok=True)
                    files.save(self.user_styles, DEFAULT_STYLES.read_text(encoding="utf-8"))
                self._open(self.user_styles)
            except (OSError, files.FileError) as error:
                self.notify(str(error), severity="error", markup=False)

        self._after_unsaved(open_styles)

    def _open(self, path: Path) -> None:
        text, self._stamp = files.load(path)
        self.path = path
        self.editor.enter_navigate()
        self.editor.set_use_markdown(files.is_markdown(path))
        self.editor.load_text(text)
        self._saved_text = self.editor.text
        self.unsaved = False
        self._write_title()
        self.action_focus_editor()

    # ----- Saving and quitting -----

    def action_save(self) -> None:
        self._save()

    def _save(self, then: Callable[[], None] | None = None) -> None:
        if len(self.screen_stack) > 1:
            return
        if self.path is None:
            self._save_as(then)
            return
        path = self.path
        try:
            changed = files.stamp(path) != self._stamp
        except files.FileError as error:
            self.notify(str(error), severity="error", markup=False)
            return
        if not changed:
            self._write(path, then)
            return

        def answered(answer: str | None) -> None:
            if answer == "replace":
                self._write(path, then)
            elif answer == "save-as":
                self._save_as(then)

        self.push_screen(
            ChoiceDialog(
                f"{path.name} changed on disk",
                "Another program changed, moved or deleted this file since DevText last read it.",
                {"save-as": "Save as…", "replace": "Replace it", "cancel": "Cancel"},
            ),
            answered,
        )

    def action_save_as(self) -> None:
        self._save_as()

    def _save_as(self, then: Callable[[], None] | None = None) -> None:
        def chosen(path: Path | None) -> None:
            if path is not None:
                self._write(path, then)

        if len(self.screen_stack) == 1:
            self.push_screen(PathDialog(self.path or self._suggested_path(), self.path), chosen)

    def _suggested_path(self) -> Path:
        headings = self.sidebar.headings
        name = re.sub(r"[/:\\\0]+", "-", headings[0].title)[:80].strip(" .") if headings else ""
        documents = Path.home() / "Documents"
        folder = documents if host.is_hosted() and documents.is_dir() else Path.cwd()
        return folder / f"{name or 'Untitled'}.md"

    def _write(self, path: Path, then: Callable[[], None] | None) -> None:
        text = self.editor.text
        try:
            self._stamp = files.save(path, text)
        except files.FileError as error:
            self.notify(str(error), severity="error", timeout=15, markup=False)
            return
        if path != self.path:
            self.path = path
            self.editor.set_use_markdown(files.is_markdown(path))
        self._saved_text = text
        self.unsaved = self.editor.text != text
        self._write_title()
        self._refresh_cursor()
        if then:
            then()

    def _after_unsaved(self, then: Callable[[], None]) -> None:
        """Run something that discards the document, asking first if it has unsaved changes."""
        if len(self.screen_stack) > 1:
            return
        if not self.unsaved:
            then()
            return

        def answered(answer: str | None) -> None:
            if answer == "save":
                self._save(then)
            elif answer == "discard":
                then()

        name = self.path.name if self.path else "Untitled"
        self.push_screen(
            ChoiceDialog(
                f"Save changes to {name}?",
                "Your changes will be lost if you don't save them.",
                {"save": "Save", "discard": "Don't save", "cancel": "Cancel"},
            ),
            answered,
        )

    def action_request_quit(self) -> None:
        self._after_unsaved(self.exit)

    # ----- Sidebar -----

    def action_toggle_sidebar(self) -> None:
        self.sidebar.toggle_class("-hidden")
        if self.sidebar.has_class("-hidden") and len(self.screen_stack) == 1:
            self.editor.focus()

    def action_focus_editor(self) -> None:
        if len(self.screen_stack) == 1:
            self.editor.focus()
            self._refresh_cursor()

    def action_outline(self) -> None:
        if len(self.screen_stack) == 1:
            self.editor.enter_navigate()
            self.sidebar.remove_class("-hidden")
            self.sidebar.outline.focus()

    @on(Editor.SearchRequested)
    def action_search(self) -> None:
        if len(self.screen_stack) == 1:
            self.editor.enter_navigate()
            self.sidebar.remove_class("-hidden")
            self.sidebar.search_input.focus()

    @on(OptionList.OptionSelected, "#outline")
    def _heading_selected(self, event: OptionList.OptionSelected) -> None:
        self.editor.go_to(self.sidebar.headings[event.option_index].row)
        self.action_focus_editor()

    @on(Input.Changed, "#search-input")
    def _query_changed(self) -> None:
        self._run_search()

    @on(Input.Submitted, "#search-input")
    def _query_submitted(self) -> None:
        if self.match_index is not None:
            self.action_focus_editor()

    @on(OptionList.OptionSelected, "#search-results")
    def _result_selected(self, event: OptionList.OptionSelected) -> None:
        self._go_to_match(event.option_index)
        self.action_focus_editor()

    @on(Editor.StepRequested)
    def _step(self, event: Editor.StepRequested) -> None:
        if not self.sidebar.search_input.value:
            self.notify("Press / to search first")
            return
        index = search.next_index(self.matches, self.editor.cursor_location, event.step)
        if index is not None:
            self._go_to_match(index)

    def _run_search(self, keep_position: bool = False) -> None:
        """Find the query again. While typing a query, jump to the first match from the cursor on."""
        query = self.sidebar.search_input.value
        lines = self.editor.document.lines
        self.matches = search.find_all(lines, query)
        self.match_index = None
        self.sidebar.show_results(query, self.matches, lines)
        if self.matches and not keep_position:
            row, column = self.editor.cursor_location
            self._go_to_match(search.next_index(self.matches, (row, column - 1), 1) or 0)
        else:
            self._show_matches()

    def _go_to_match(self, index: int) -> None:
        self.match_index = index
        match = self.matches[index]
        self.editor.go_to(match.row, match.start)
        self._show_matches()

    def _show_matches(self) -> None:
        current = self.matches[self.match_index] if self.match_index is not None else None
        self.editor.set_matches(self.matches, current)
        self.sidebar.show_count(self.sidebar.search_input.value, len(self.matches), self.match_index)

    # ----- Command palette -----

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield SystemCommand("Save", "Save the document", self.action_save)
        yield SystemCommand("Save as", "Save under another name", self.action_save_as)
        yield SystemCommand("Search", "Find text in the document", self.action_search)
        yield SystemCommand("Outline", "Jump to a heading", self.action_outline)
        yield SystemCommand(
            "Toggle sidebar", "Show or hide the outline and search", self.action_toggle_sidebar
        )
        yield SystemCommand("Edit styles", "Open your own copy of the stylesheet", self.action_edit_styles)
        yield SystemCommand("Quit", "Close DevText", self.action_request_quit)


def _first_line(error: Exception) -> str:
    return next((line.strip() for line in str(error).splitlines() if line.strip()), "")


def run(path: Path | None, edit_styles: bool = False) -> int:
    try:
        app = DevTextApp(path)
    except files.FileError as error:
        print(f"devtext: {error}", file=sys.stderr)
        return 1
    if edit_styles:
        app.call_later(app.action_edit_styles)
    app.run()
    return app.return_code or 0
