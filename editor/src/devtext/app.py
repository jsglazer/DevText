"""The DevText application."""

import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import replace
from functools import partial
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.containers import Horizontal
from textual.screen import Screen
from textual.theme import Theme
from textual.widgets import Input, OptionList, TextArea

from . import devstyle, files, host, recent, search, settings, syntax
from .dialogs import ChoiceDialog, CommandsDialog, OpenDialog, PathDialog
from .document import has_mixed_newlines
from .editor import Editor
from .markdown import outline
from .widgets import CommandBar, Sidebar, StatusBar

DEFAULT_STYLES = Path(__file__).with_name("devtext.tcss")
STARTER_STYLES = Path(__file__).with_name("starter.tcss")
USER_STYLES = Path.home() / ".config" / "devtext" / "devtext.tcss"

_WORD = re.compile(r"\w+(?:['’\-]\w+)*")


class DevTextApp(App[None]):
    TITLE = "DevText"
    COMMAND_PALETTE_BINDING = "alt+p"
    # Commands use Option, which leaves the control keys for moving around while typing.
    BINDINGS = [
        Binding("alt+s", "save", "Save", priority=True),
        Binding("f12", "save_as", "Save as", priority=True),
        Binding("alt+o", "open", "Open", priority=True),
        Binding("alt+f", "search", "Search", priority=True),
        Binding("alt+t", "outline", "Outline", priority=True),
        Binding("alt+r", "recent", "Recent files", priority=True),
        Binding("alt+shift+r,alt+R", "refresh_file", "Read the file again", priority=True),
        Binding("ctrl+tab", "switch_list", "Outline or recent files", priority=True),
        Binding("alt+tab", "sidebar_section(1)", "Next sidebar section", priority=True),
        Binding("alt+shift+tab", "sidebar_section(-1)", "Previous sidebar section", priority=True),
        Binding("alt+b,super+b", "toggle_sidebar", "Sidebar", priority=True),
        Binding("alt+l", "toggle_line_numbers", "Line numbers", priority=True),
        Binding("alt+w", "toggle_wrap", "Line wrap", priority=True),
        # Textual's own ctrl+q quits without asking about unsaved changes, so it stays replaced.
        Binding("alt+q,ctrl+q", "request_quit", "Quit", priority=True),
        Binding("escape", "focus_editor", show=False),
    ]

    def __init__(self, path: Path | None = None, *, user_styles: Path = USER_STYLES) -> None:
        self.user_styles = user_styles
        self.settings_path = user_styles.with_name("settings.json")
        self.settings = settings.load(self.settings_path)
        self.recent_path = user_styles.with_name("recent.json")
        self._recent_stamp: files.Stamp | None = None
        # The style profile, which DevText.app writes.
        self.theme_path = user_styles.with_name("theme.css")
        super().__init__()
        self.path = path.expanduser().absolute() if path else None
        text, self._stamp = files.load(self.path) if self.path else ("", None)
        # A change by another program: the version that has settled, and the last one the person was told about.
        self._seen_stamp = self._told_stamp = self._stamp
        self._initial_text = text
        self._saved_text = ""
        self.unsaved = False
        self.words = 0
        self.matches: list[search.Match] = []
        self.match_index: int | None = None
        self._theme_stamp: files.Stamp | None = None
        self._styles_stamp: files.Stamp | None = None
        self._styles_checked = False
        self._profile = self._read_profile()
        self._default_styles = DEFAULT_STYLES.read_text(encoding="utf-8")
        # The user's stylesheet as it is on disk, and the last version that worked.
        self._user_css = self._good_user_css = ""
        default_css, _ = devstyle.compose(self._default_styles, "", self._profile)
        self.stylesheet.add_source(default_css, read_from=(str(DEFAULT_STYLES), ""))

    def compose(self) -> ComposeResult:
        use_markdown, lexer = syntax.for_file(self.path, self._initial_text)
        editor = Editor(
            self._initial_text,
            use_markdown=use_markdown,
            lexer=lexer,
            soft_wrap=self.settings.wrap,
            id="editor",
        )
        editor.show_line_numbers = self.settings.line_numbers
        with Horizontal(id="main"):
            yield Sidebar()
            yield editor
        yield StatusBar()
        yield CommandBar()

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

    def report(self, command: str) -> None:
        """Show a command in the command bar."""
        if not self._shutting_down:
            self.screen_stack[0].query_one(CommandBar).show(command)

    @on(Editor.CommandRun)
    def _editor_command(self, event: Editor.CommandRun) -> None:
        self.report(event.description)

    @property
    def _shutting_down(self) -> bool:
        """True once the widgets are going away. Messages can still arrive after that."""
        return self._exit or not self.screen_stack

    def on_mount(self) -> None:
        self._saved_text = self.editor.text
        self.check_styles()
        self.set_interval(0.5, self.check_styles)
        self.sidebar.show_top_list(self.settings.recent_files)
        if self._stamp is not None:
            self._add_recent()
        self.check_recent()
        self.set_interval(0.5, self.check_recent)
        self.set_interval(0.5, self.check_file)
        self.editor.focus()
        self._refresh_document()
        self._refresh_mode()
        self._warn_about_newlines(self._initial_text)
        self._offer_recovery()

    def _warn_about_newlines(self, text: str) -> None:
        if has_mixed_newlines(text):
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

    def check_styles(self) -> None:
        """Apply the style profile and the user's stylesheet when either appears, changes or goes away."""
        if self._shutting_down:
            return
        try:
            theme_stamp, styles_stamp = files.stamp(self.theme_path), files.stamp(self.user_styles)
        except files.FileError:
            return
        first = not self._styles_checked
        theme_changed = first or theme_stamp != self._theme_stamp
        styles_changed = first or styles_stamp != self._styles_stamp
        if not theme_changed and not styles_changed:
            return
        self._styles_checked = True
        self._theme_stamp, self._styles_stamp = theme_stamp, styles_stamp
        if theme_changed:
            self._profile = self._read_profile()
        problem = None
        if styles_changed:
            try:
                css, _ = files.load(self.user_styles)
                self._user_css = "" if devstyle.is_old_default(css) else css
            except files.FileError as error:
                problem = error
        problem = self._apply_styles(self._user_css) or problem
        if problem and styles_changed:
            self.log.error(problem)
            self.notify(
                f"{self.user_styles.name} has an error, so it was not applied. {_first_line(problem)}",
                title="Styles",
                severity="error",
                markup=False,
            )
        if problem and theme_changed and self._apply_styles(self._good_user_css):
            self._apply_styles("")
        self.call_after_refresh(self._write_title)

    def _read_profile(self) -> devstyle.Profile | None:
        try:
            return devstyle.read_profile(self.theme_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return None

    def _apply_styles(self, user_css: str) -> Exception | None:
        """Show the profile with a user's stylesheet on top. If that has an error, return it and change nothing."""
        default_css, own_css = devstyle.compose(self._default_styles, user_css, self._profile)
        stylesheet = self.stylesheet.copy()
        try:
            for path, css in ((DEFAULT_STYLES, default_css), (self.user_styles, own_css)):
                stylesheet.source.pop((str(path), ""), None)
                stylesheet.add_source(css, read_from=(str(path), ""))
            stylesheet.parse()
        except Exception as error:  # noqa: BLE001 - Textual raises unrelated types for bad CSS.
            return error
        self._good_user_css = user_css
        self.stylesheet = stylesheet
        self._apply_theme()
        for screen in self.screen_stack:
            stylesheet.update(screen)
        self.refresh_css(animate=False)
        self.editor.notify_style_update()
        self.status.show_mode(self.editor.mode)
        self._refresh_cursor()
        return None

    def _apply_theme(self) -> None:
        """Give Textual's own parts, such as the command palette and messages, the profile's colours."""
        if self._profile is None:
            self.theme = "textual-dark"
            return
        colors = self._profile.colors
        name = f"devstyle-{'dark' if self._profile.dark else 'light'}"
        self.register_theme(
            Theme(
                name=name,
                dark=self._profile.dark,
                primary=colors["accent"],
                secondary=colors["link"],
                accent=colors["accent"],
                background=colors["bg"],
                surface=colors["panel"],
                panel=colors["raised"],
                foreground=colors["fg"],
                error=colors["error"],
                warning=colors["warning"],
                success=colors["success"],
            )
        )
        self.theme = name

    def action_edit_styles(self) -> None:
        """Create the user's stylesheet if needed, then open it here."""
        self.report("Edit styles")

        def open_styles() -> None:
            try:
                if not self.user_styles.exists():
                    self.user_styles.parent.mkdir(parents=True, exist_ok=True)
                    files.save(self.user_styles, STARTER_STYLES.read_text(encoding="utf-8"))
                self._open(self.user_styles)
                if devstyle.is_old_default(self.editor.text):
                    self.notify(
                        "This is an unedited copy of older defaults, so DevText ignores it. If you change it, "
                        "all its colours replace the profile's. To start with a short file instead, delete it "
                        "and choose Edit Styles again.",
                        title="Styles",
                        timeout=15,
                    )
            except (OSError, files.FileError) as error:
                self.notify(str(error), severity="error", markup=False)

        self._after_unsaved(open_styles)

    def _open(self, path: Path) -> None:
        text, self._stamp = files.load(path)
        self.path = path
        self.editor.enter_navigate()
        self.editor.set_language(*syntax.for_file(path, text))
        self.editor.load_text(text)
        self._saved_text = self.editor.text
        self.unsaved = False
        self._write_title()
        self._warn_about_newlines(text)
        self._add_recent()
        self.report(f"Opened {path.name}")
        self.action_focus_editor()

    # ----- Changes by other programs -----

    def check_file(self) -> None:
        """Read the file again when another program changes it. Unsaved changes stay, with a message."""
        if self._shutting_down or self.path is None or len(self.screen_stack) > 1:
            return
        try:
            current = files.stamp(self.path)
        except files.FileError:
            return
        # Wait until a change has settled, so that a file is not read while it is being written.
        settled, self._seen_stamp = current == self._seen_stamp, current
        if current == self._stamp:
            self._told_stamp = current
            return
        if not settled or current == self._told_stamp:
            return
        self._told_stamp = current
        if current is None:
            self.notify(
                f"{self.path.name} was moved or deleted. Save to write it again.",
                severity="warning",
                markup=False,
            )
        elif self.unsaved:
            keys = "⇧⌘R" if host.is_hosted() else "⇧⌥R"
            self.notify(
                f"Another program changed {self.path.name}. {keys} shows its version. Saving asks which to keep.",
                severity="warning",
                timeout=15,
                markup=False,
            )
        else:
            self._reload()

    def action_refresh_file(self) -> None:
        """Read the file from disk again, asking first if that discards changes."""
        if len(self.screen_stack) > 1:
            return
        self.report("Read the file again")
        if self.path is None:
            self.notify("This document has not been saved yet")
            return
        if not self.unsaved:
            self._reload()
            return

        def answered(answer: str | None) -> None:
            if answer == "reload":
                self._reload()

        self.push_screen(
            ChoiceDialog(
                f"Read {self.path.name} from disk again?",
                "Your unsaved changes will be lost.",
                {"cancel": "Cancel", "reload": "Discard changes"},
            ),
            answered,
        )

    def _reload(self) -> None:
        """Show the file as it is on disk, at the same place."""
        if self.path is None:
            return
        try:
            text, current = files.load(self.path)
        except files.FileError as error:
            self.notify(str(error), severity="error", markup=False)
            return
        if current is None:
            self.notify(f"{self.path.name} is no longer there", severity="error", markup=False)
            return
        self._stamp = self._seen_stamp = self._told_stamp = current
        if text != self.editor.text:
            editor = self.editor
            (row, column), scroll = editor.cursor_location, editor.scroll_offset
            editor.load_text(text)
            row = min(row, editor.document.line_count - 1)
            editor.go_to(row, min(column, len(editor.document.get_line(row))), center=False)
            editor.scroll_to(scroll.x, scroll.y, animate=False)
        self._saved_text = self.editor.text
        self._set_unsaved(False)
        self._refresh_document()
        self.report(f"Read {self.path.name} again")

    def _offer_recovery(self) -> None:
        """Say where the text of an interrupted save is."""
        if self.path is None:
            return
        for copy in files.recovery_copies(self.path):
            self.notify(
                f"Saving {self.path.name} was interrupted before. The text from then is in {copy}",
                title="Recovered text",
                severity="warning",
                timeout=30,
                markup=False,
            )

    # ----- Recent files -----

    def _add_recent(self) -> None:
        if self.path is None or self.path == self.user_styles:
            return
        try:
            recent.add(self.recent_path, self.path)
        except files.FileError as error:
            self.notify(str(error), severity="warning", markup=False)
        self.check_recent()

    def check_recent(self) -> None:
        """Show the recent files again if this window or another one changed the list."""
        if self._shutting_down:
            return
        try:
            current = files.stamp(self.recent_path)
        except files.FileError:
            return
        if current != self._recent_stamp:
            self._recent_stamp = current
            self.sidebar.show_recent(recent.load(self.recent_path))

    def _show_list(self, recent_files: bool) -> None:
        """Choose what the top of the sidebar lists, here and in windows opened from now on."""
        self.sidebar.show_top_list(recent_files)
        if recent_files != self.settings.recent_files:
            self._change_settings(recent_files=recent_files)

    def action_recent(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Recent files")
            self.editor.enter_navigate()
            self._show_list(True)
            self.sidebar.remove_class("-hidden")
            self.sidebar.recent.focus()

    def action_switch_list(self) -> None:
        """Switch the top of the sidebar between the outline and the recent files."""
        if len(self.screen_stack) == 1:
            self._show_list(not self.settings.recent_files)
            self.sidebar.remove_class("-hidden")
            self.report("Sidebar: " + ("recent files" if self.settings.recent_files else "outline"))

    @on(OptionList.OptionSelected, "#recent")
    def _recent_selected(self, event: OptionList.OptionSelected) -> None:
        self.open_recent(self.sidebar.recent_files[event.option_index])

    def open_recent(self, path: Path) -> None:
        """Open a file from the list: in its own tab in DevText.app, or here in a terminal."""
        if len(self.screen_stack) > 1:
            return
        self.report(f"Open recent: {path.name}")
        if path == self.path:
            self.action_focus_editor()
        elif not path.is_file():
            self.notify(f"{path} is no longer there", severity="error", markup=False)
        elif host.is_hosted():
            self._ask_host(host.open_request(path))
            self.action_focus_editor()
        else:
            self._after_unsaved(lambda: self._try_open(path))

    # ----- Opening -----

    def _ask_host(self, request: str) -> None:
        if self._driver is not None:
            self._driver.write(host.title_sequence(request))
            self._write_title()

    def _try_open(self, path: Path) -> None:
        try:
            self._open(path)
        except files.FileError as error:
            self.notify(str(error), severity="error", markup=False)

    @on(Editor.OpenRequested)
    def action_open(self) -> None:
        """Open another file: in a new tab in DevText.app, or in place of this one in a terminal."""
        if len(self.screen_stack) > 1:
            return
        self.report("Open")
        if host.is_hosted():
            self._ask_host(host.OPEN_REQUEST)
            return

        def chosen(path: Path | None) -> None:
            if path is not None:
                self._try_open(path)

        folder = self.path.parent if self.path else Path.cwd()
        self._after_unsaved(lambda: self.push_screen(OpenDialog(folder), chosen))

    # ----- Saving and quitting -----

    @on(Editor.SaveRequested)
    def action_save(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Save")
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
        if len(self.screen_stack) == 1:
            self.report("Save as")
        self._save_as()

    def _save_as(self, then: Callable[[], None] | None = None) -> None:
        def chosen(path: Path | None) -> None:
            if path is not None:
                self._write(path, then)

        def changed_on_disk() -> bool:
            try:
                return self.path is not None and files.stamp(self.path) != self._stamp
            except files.FileError:
                return True

        if len(self.screen_stack) == 1:
            suggested = self.path or self._suggested_path()
            self.push_screen(PathDialog(suggested, self.path, changed_on_disk), chosen)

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
            self.editor.set_language(*syntax.for_file(path, text))
            self.editor.recolour()
        self._saved_text = text
        self.unsaved = self.editor.text != text
        self._write_title()
        self._refresh_cursor()
        self._add_recent()
        if path != self.user_styles:
            self._change_settings(last_edited=str(path))
        self.report(f"Saved {path.name}")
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
        if len(self.screen_stack) == 1:
            self.report("Quit")
        self._after_unsaved(self.exit)

    # ----- Sidebar -----

    def action_toggle_sidebar(self) -> None:
        self.sidebar.toggle_class("-hidden")
        self.report("Hide sidebar" if self.sidebar.has_class("-hidden") else "Show sidebar")
        if self.sidebar.has_class("-hidden") and len(self.screen_stack) == 1:
            self.editor.focus()

    def action_sidebar_section(self, step: int) -> None:
        if len(self.screen_stack) == 1:
            self.editor.enter_navigate()
            self.sidebar.remove_class("-hidden")
            self.sidebar.focus_section(step)
            self.report("Next sidebar section" if step > 0 else "Previous sidebar section")

    def action_focus_editor(self) -> None:
        if len(self.screen_stack) == 1:
            self.editor.focus()
            self._refresh_cursor()

    def action_outline(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Outline")
            self.editor.enter_navigate()
            self._show_list(False)
            self.sidebar.remove_class("-hidden")
            self.sidebar.outline.focus()

    @on(Editor.SearchRequested)
    def action_search(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Search")
            self.editor.enter_navigate()
            self.sidebar.remove_class("-hidden")
            self.sidebar.search_input.focus()

    @on(Editor.TypedAhead)
    def _typed_ahead(self, event: Editor.TypedAhead) -> None:
        # The focus also changes in a later callback, so this comes after it.
        self.call_later(self.sidebar.search_input.post_message, event.key)

    @on(OptionList.OptionSelected, "#outline")
    def _heading_selected(self, event: OptionList.OptionSelected) -> None:
        heading = self.sidebar.headings[event.option_index]
        self.editor.go_to(heading.row)
        self.report(f"Go to heading: {heading.title or '(untitled)'}")
        self.action_focus_editor()

    @on(Input.Changed, "#search-input")
    def _query_changed(self) -> None:
        self._run_search()

    @on(Input.Submitted, "#search-input")
    def _query_submitted(self) -> None:
        if self.match_index is None and self.matches:
            # The document changed since the search, so start again from the cursor.
            row, column = self.editor.cursor_location
            self._go_to_match(search.next_index(self.matches, (row, column - 1), 1) or 0)
        if self.match_index is not None:
            self._report_match("Go to result")
            self.action_focus_editor()

    def action_step_result(self, step: int) -> None:
        """Move through the results from the search box."""
        if not self.matches:
            return
        if self.match_index is None:
            index = search.next_index(self.matches, self.editor.cursor_location, step) or 0
        else:
            index = (self.match_index + step) % len(self.matches)
        self._go_to_match(index)
        self._report_match("Next result" if step > 0 else "Previous result")

    def _report_match(self, command: str) -> None:
        if self.match_index is not None:
            query = self.sidebar.search_input.value
            self.report(f"{command}: {query} ({self.match_index + 1:,} of {len(self.matches):,})")

    @on(OptionList.OptionSelected, "#search-results")
    def _result_selected(self, event: OptionList.OptionSelected) -> None:
        self._go_to_match(event.option_index)
        self._report_match("Go to result")
        self.action_focus_editor()

    @on(Editor.StepRequested)
    def _step(self, event: Editor.StepRequested) -> None:
        if not self.sidebar.search_input.value:
            self.notify("Press / to search first")
            return
        index = search.next_index(self.matches, self.editor.cursor_location, event.step)
        if index is not None:
            self._go_to_match(index)
            self._report_match("Next match" if event.step > 0 else "Previous match")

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

    # ----- Options and commands -----

    def action_toggle_line_numbers(self) -> None:
        """Show or hide line numbers here and in windows opened from now on."""
        self._change_settings(line_numbers=not self.settings.line_numbers)
        self.editor.show_line_numbers = self.settings.line_numbers
        self.report("Show line numbers" if self.settings.line_numbers else "Hide line numbers")

    def action_toggle_wrap(self) -> None:
        """Wrap long lines or let them run off the side, here and in windows opened from now on."""
        self._change_settings(wrap=not self.settings.wrap)
        self.editor.soft_wrap = self.settings.wrap
        self.report("Wrap lines" if self.settings.wrap else "Don't wrap lines")

    def _change_settings(self, **changes: bool | str) -> None:
        """Change options here and in the saved file, keeping what other windows saved there."""
        self.settings = replace(self.settings, **changes)
        try:
            settings.change(self.settings_path, **changes)
        except files.FileError as error:
            self.notify(str(error), severity="error", markup=False)

    @on(Editor.CommandsRequested)
    def action_show_commands(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Show commands")
            self.push_screen(CommandsDialog())

    def action_command_palette(self) -> None:
        if len(self.screen_stack) == 1:
            self.report("Command palette")
        super().action_command_palette()

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield SystemCommand("Save", "Save the document", self.action_save)
        yield SystemCommand("Save as", "Save under another name", self.action_save_as)
        yield SystemCommand("Open", "Open another file", self.action_open)
        yield SystemCommand("Read the file again", "Show the file as it is on disk", self.action_refresh_file)
        yield SystemCommand("Recent files", "List recent files in the sidebar", self.action_recent)
        for path in self.sidebar.recent_files:
            if path != self.path:
                yield SystemCommand(
                    f"Open recent: {path.name}", recent.label(path), partial(self.open_recent, path)
                )
        yield SystemCommand("Search", "Find text in the document", self.action_search)
        yield SystemCommand("Outline", "Jump to a heading", self.action_outline)
        yield SystemCommand(
            "Switch sidebar list", "Show the outline or the recent files", self.action_switch_list
        )
        yield SystemCommand("Toggle sidebar", "Show or hide the sidebar", self.action_toggle_sidebar)
        yield SystemCommand(
            "Toggle line numbers", "Show or hide line numbers", self.action_toggle_line_numbers
        )
        yield SystemCommand("Toggle line wrap", "Wrap long lines, or don't", self.action_toggle_wrap)
        yield SystemCommand("Show commands", "List every key command", self.action_show_commands)
        yield SystemCommand("Edit styles", "Open your own stylesheet", self.action_edit_styles)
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
