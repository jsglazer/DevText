"""The text area: Markdown and code colouring, search highlights, and insert and navigate modes."""

from collections.abc import Sequence
from dataclasses import dataclass

from pygments.lexer import Lexer
from rich.style import Style
from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.document._document import EditResult, Location, Selection
from textual.document._document_navigator import DocumentNavigator
from textual.document._edit import Edit
from textual.document._wrapped_document import WrappedDocument
from textual.geometry import Region
from textual.message import Message
from textual.reactive import reactive
from textual.scroll_view import ScrollView
from textual.strip import Strip
from textual.timer import Timer
from textual.widgets import TextArea

from . import brackets, markdown, motions, syntax
from .commands import INSERT_KEYS, NAVIGATE_KEYS, describe
from .document import TextDocument
from .search import Match

NAVIGATE = "navigate"
INSERT = "insert"

# Terminals report Control-Space under either name.
_SELECT_KEYS = ("ctrl+@", "ctrl+space")

# Documents with more characters than this are coloured when typing pauses, not on every key.
_COLOUR_AT_ONCE = 20_000
# Code with more characters than this, or longer lines, isn't coloured.
_MAX_CODE = 500_000
_MAX_CODE_LINE = 5_000

# Keys that do in navigate mode what another key does.
_ALIASES = {
    "backspace": "h",
    "space": "l",
    "enter": "j",
    "ctrl+b": "h",
    "ctrl+f": "l",
    "ctrl+n": "j",
    "ctrl+p": "k",
}


_STYLES = (*markdown.STYLES, *syntax.STYLES, "match", "match-current", "bracket-match", "bracket-unclosed")


class _Line(Text):
    """Puts whole-line styles, such as the cursor line, underneath the markup instead of over it."""

    def stylize(self, style: str | Style, start: int = 0, end: int | None = None) -> None:
        if start == 0 and end is None:
            self.stylize_before(style)
        else:
            super().stylize(style, start, end)


@dataclass
class _LineMove(Edit):
    """An edit that leaves a given selection, also when it is redone."""

    selection: Selection

    def do(self, text_area: TextArea, record_selection: bool = True) -> EditResult:
        result = super().do(text_area, record_selection)
        self._updated_selection = self.selection
        return result


class Editor(TextArea):
    DEFAULT_CSS = """
    Editor, Editor:focus { border: none; }
    """

    # Textual would also select the whole widget on a double click.
    ALLOW_SELECT = False

    COMPONENT_CLASSES = {f"editor--{name}" for name in _STYLES}

    BINDINGS = [
        # The Mac's usual control keys. TextArea already has ^a, ^e, ^d, ^k, ^u and ^w.
        Binding("ctrl+f", "cursor_right", show=False),
        Binding("ctrl+b", "cursor_left", show=False),
        Binding("ctrl+n", "cursor_down", show=False),
        Binding("ctrl+p", "cursor_up", show=False),
        Binding("ctrl+h", "delete_left", show=False),
        # Command and an arrow, in terminals that pass them on. For left and right, DevText.app sends
        # home and end instead, which also work in the search box.
        Binding("super+left", "cursor_line_start", show=False),
        Binding("super+right", "cursor_line_end", show=False),
        Binding("super+up", "cursor_document_start", show=False),
        Binding("super+down", "cursor_document_end", show=False),
        Binding("shift+super+left", "cursor_line_start(True)", show=False),
        Binding("shift+super+right", "cursor_line_end(True)", show=False),
        Binding("shift+super+up", "cursor_document_start(True)", show=False),
        Binding("shift+super+down", "cursor_document_end(True)", show=False),
        Binding("alt+left", "cursor_word_left", show=False),
        Binding("alt+right", "cursor_word_right", show=False),
        Binding("alt+backspace", "delete_word_left", show=False),
        Binding("alt+ctrl+up", "move_lines(-1)", show=False),
        Binding("alt+ctrl+down", "move_lines(1)", show=False),
    ]

    mode: reactive[str] = reactive(NAVIGATE)

    class ModeChanged(Message):
        """Insert or navigate mode was entered."""

    class SearchRequested(Message):
        """The / key was pressed."""

    class TypedAhead(Message):
        """A key arrived after search was requested but before the search box had the focus."""

        def __init__(self, key: events.Key) -> None:
            super().__init__()
            self.key = key

    class SaveRequested(Message):
        """The s key was pressed."""

    class OpenRequested(Message):
        """The o key was pressed."""

    class CommandsRequested(Message):
        """The m key was pressed."""

    class CommandRun(Message):
        """A key ran one of the editor's own commands."""

        def __init__(self, description: str) -> None:
            super().__init__()
            self.description = description

    class StepRequested(Message):
        """n (1) or N (-1) was pressed."""

        def __init__(self, step: int) -> None:
            super().__init__()
            self.step = step

    def __init__(
        self,
        text: str = "",
        *,
        use_markdown: bool = True,
        lexer: Lexer | None = None,
        soft_wrap: bool = True,
        id: str | None = None,
    ) -> None:
        self.use_markdown = use_markdown
        self.lexer = lexer
        self._code_spans: list[list[markdown.Span]] = []
        self._brackets = brackets.Brackets({}, {})
        self._bracket_pair: tuple[Location, ...] = ()
        self._coloured_lines: list[str] = []
        self._colour_timer: Timer | None = None
        # Where Control-Space started a selection. Until it ends, every movement extends the selection.
        self._anchor: Location | None = None
        # True from asking for the search box until it has the focus.
        self._search_requested = False
        self.line_kinds: list[str] = []
        self._matches: dict[int, list[tuple[Match, bool]]] = {}
        self._count = ""
        self._pending_g = False
        super().__init__(text, id=id, soft_wrap=soft_wrap, tab_behavior="indent", read_only=True)
        self.cursor_blink = False
        self.match_cursor_bracket = False

    # ----- Document and colouring -----

    def _set_document(self, text: str, language: str | None) -> None:
        self.document = TextDocument(text)
        self.wrapped_document = WrappedDocument(self.document, tab_width=self.indent_width)
        self.navigator = DocumentNavigator(self.wrapped_document)
        self._anchor = None
        self._scan()
        self._colour()
        self.move_cursor((0, 0))
        self._rewrap_and_refresh_virtual_size()

    def _build_highlight_map(self) -> None:
        """Called by TextArea after every edit."""
        self._anchor = None
        self._scan()
        if self._colour_timer is not None:
            self._colour_timer.stop()
        if sum(map(len, self.document.lines)) <= _COLOUR_AT_ONCE:
            self._colour()
        else:
            self._shift_colours()
            self._colour_timer = self.set_timer(0.3, self._colour)

    def _scan(self) -> None:
        self._line_cache.clear()
        lines = self.document.lines
        self.line_kinds = markdown.scan(lines) if self.use_markdown else [""] * len(lines)

    def _colour(self) -> None:
        """Colour code and match brackets in the whole document."""
        lines = self.document.lines
        self._colour_timer = None
        self._coloured_lines = list(lines)
        if self.lexer is None:
            self._code_spans = []
            self._brackets = brackets.in_markdown(lines, self.line_kinds)
        elif sum(map(len, lines)) <= _MAX_CODE:
            self._code_spans, self._brackets = syntax.analyse(self.lexer, lines)
        else:
            self._code_spans, self._brackets = [], brackets.Brackets({}, {})
        self._line_cache.clear()
        self._match_brackets()
        self.refresh()

    def _shift_colours(self) -> None:
        """Until the document is coloured again, move the old colours along with their lines."""
        old, new = self._coloured_lines, self.document.lines
        shorter = min(len(old), len(new))
        top = 0
        while top < shorter and old[top] == new[top]:
            top += 1
        bottom = 0
        while bottom < shorter - top and old[-1 - bottom] == new[-1 - bottom]:
            bottom += 1
        moved = len(new) - len(old)
        if self._code_spans:
            changed = [[] for _ in range(len(new) - top - bottom)]
            self._code_spans = self._code_spans[:top] + changed + self._code_spans[len(old) - bottom :]
        unclosed = {
            (row if row < top else row + moved): columns
            for row, columns in self._brackets.unclosed.items()
            if row < top or row >= len(old) - bottom
        }
        self._brackets = brackets.Brackets({}, unclosed)
        self._coloured_lines = list(new)
        self._match_brackets()

    def _match_brackets(self) -> None:
        """Find the bracket at the cursor and its partner. When typing, the one just typed counts too."""
        row, column = self.cursor_location
        places = [(row, column), (row, column - 1)] if self.mode == INSERT else [(row, column)]
        found = next(
            ((place, self._brackets.pairs[place]) for place in places if place in self._brackets.pairs), ()
        )
        if found != self._bracket_pair:
            self._bracket_pair = found
            self._line_cache.clear()
            self.refresh()

    def _watch_selection(self, previous_selection: Selection, selection: Selection) -> None:
        super()._watch_selection(previous_selection, selection)
        self._match_brackets()

    def set_language(self, use_markdown: bool, lexer: Lexer | None) -> None:
        """Choose how to colour the text. It takes effect with the next load_text or recolour."""
        self.use_markdown = use_markdown
        self.lexer = lexer

    def recolour(self) -> None:
        self._scan()
        self._colour()

    def set_matches(self, matches: Sequence[Match], current: Match | None) -> None:
        self._matches = {}
        for match in matches:
            self._matches.setdefault(match.row, []).append((match, match == current))
        self._line_cache.clear()
        self.refresh()

    def get_line(self, line_index: int) -> Text:
        line = _Line(self.document.get_line(line_index), end="", no_wrap=True)
        if self.use_markdown and line_index < len(self.line_kinds):
            for start, end, name in markdown.spans(line.plain, self.line_kinds[line_index]):
                line.stylize(self._markup_style(name), start, end)
        if line_index < len(self._code_spans) and len(line) <= _MAX_CODE_LINE:
            for start, end, name in self._code_spans[line_index]:
                line.stylize(self._markup_style(name), start, end)
        for column in self._brackets.unclosed.get(line_index, ()):
            line.stylize(self._markup_style("bracket-unclosed"), column, column + 1)
        for row, column in self._bracket_pair:
            if row == line_index:
                line.stylize(self._markup_style("bracket-match"), column, column + 1)
        for match, current in self._matches.get(line_index, ()):
            line.stylize(self._markup_style("match-current" if current else "match"), match.start, match.end)
        return line

    def _markup_style(self, name: str) -> Style:
        return self.get_component_rich_style(f"editor--{name}", partial=True)

    def render_lines(self, crop: Region) -> list[Strip]:
        # The cursor line and selection only add a background, so Markdown colours stay visible under them.
        self._theme.apply_css(self)
        for attribute in ("cursor_line_style", "selection_style"):
            if style := getattr(self._theme, attribute):
                setattr(self._theme, attribute, Style(bgcolor=style.bgcolor))
        return ScrollView.render_lines(self, crop)

    # ----- Modes -----

    def on_mount(self) -> None:
        self.add_class(f"-{self.mode}")

    def watch_mode(self, old: str, mode: str) -> None:
        self.read_only = mode == NAVIGATE  # Blocks typing, paste, cut and delete.
        self.remove_class(f"-{old}")
        self.add_class(f"-{mode}")
        self._reset_keys()
        self._match_brackets()
        self.post_message(self.ModeChanged())

    def enter_navigate(self) -> None:
        if self.mode == NAVIGATE:
            return
        self._anchor = None
        self.mode = NAVIGATE
        self.history.checkpoint()
        row, column = self.cursor_location
        self.move_cursor(motions.clamp(self.document.lines, (row, column - 1)))

    def enter_insert(self) -> None:
        self.history.checkpoint()
        selected = self._selected_range() if self._anchor not in (None, self.cursor_location) else None
        self._anchor = None
        self.mode = INSERT
        if selected:
            self.selection = selected

    def go_to(self, row: int, column: int = 0, *, center: bool = True) -> None:
        self.move_cursor(self.clamp_visitable((row, column)), center=center)

    # ----- Selecting -----

    def toggle_selecting(self) -> None:
        """Start a selection at the cursor that every movement extends, or drop it."""
        if self._anchor is None:
            self._anchor = self.cursor_location
            self.selection = Selection.cursor(self._anchor)
        else:
            self._stop_selecting()

    def _stop_selecting(self) -> None:
        self._anchor = None
        self.selection = Selection.cursor(self.cursor_location)

    def _after(self, location: Location) -> Location:
        """The place after a character, without leaving its line."""
        row, column = location
        return row, min(column + 1, len(self.document.lines[row]))

    def _selected_range(self) -> Selection:
        """What Control-Space selected. In navigate mode it includes the character under the cursor."""
        start, end = self.selection
        return (
            Selection(start, self._after(end)) if self.mode == NAVIGATE and end >= start else self.selection
        )

    def move_cursor(
        self, location: Location, select: bool = False, center: bool = False, record_width: bool = True
    ) -> None:
        super().move_cursor(location, select or self._anchor is not None, center, record_width)
        if self._anchor is not None:
            # Going backwards in navigate mode, the character where the selection started stays in it.
            backwards = self.mode == NAVIGATE and self.cursor_location < self._anchor
            start = self._after(self._anchor) if backwards else self._anchor
            self.selection = Selection(start, self.cursor_location)

    def on_mouse_down(self) -> None:
        self._anchor = None

    def on_click(self, event: events.Click) -> None:
        """Select the word under a double click, and the paragraph under a triple click."""
        if event.chain < 2:
            return
        lines = self.document.lines
        place = self.get_target_document_location(event)
        if event.chain == 2:
            self.selection = Selection(*motions.word_at(lines, place, prose=self.lexer is None))
        else:
            self.selection = Selection(*motions.paragraph_at(lines, place))
        self.record_cursor_width()

    def action_select_all(self) -> None:
        self._anchor = None
        super().action_select_all()

    def action_select_line(self) -> None:
        self._anchor = None
        super().action_select_line()

    def action_copy(self) -> None:
        if self._anchor is None:
            super().action_copy()
            return
        if text := self.get_text_range(*sorted(self._selected_range())):
            self.app.copy_to_clipboard(text)
        self._stop_selecting()

    # ----- Moving lines -----

    def _selected_rows(self) -> tuple[int, int]:
        """The first and last line that the selection touches, or the cursor's line."""
        (first, _), (last, column) = sorted(self.selection)
        # A selection that ends at the start of a line leaves that line out, except where Control-Space
        # selects the character under the cursor.
        on_character = self._anchor is not None and self.mode == NAVIGATE
        if last > first and column == 0 and not on_character:
            last -= 1
        return first, last

    def action_move_lines(self, step: int) -> None:
        """Swap the selected lines, or the cursor's line, with the line above (-1) or below (1)."""
        lines = self.document.lines
        first, last = self._selected_rows()
        top, bottom = min(first, first + step), max(last, last + step)
        if top < 0 or bottom >= len(lines):
            return
        block = lines[first : last + 1]
        moved = [*block, lines[top]] if step < 0 else [lines[bottom], *block]

        def follow(location: Location) -> Location:
            row, column = location[0] + step, location[1]
            return (row, column) if row < len(lines) else (bottom, len(moved[-1]))

        anchor = self._anchor and follow(self._anchor)
        selection = Selection(follow(self.selection.start), follow(self.selection.end))
        text = self.document.newline.join(moved)
        self.edit(_LineMove(text, (top, 0), (bottom, len(lines[bottom])), False, selection))
        self._anchor = anchor  # Every edit clears it.

    # ----- Moving -----

    def action_cursor_left(self, select: bool = False) -> None:
        super().action_cursor_left(select or self._anchor is not None)

    def action_cursor_right(self, select: bool = False) -> None:
        super().action_cursor_right(select or self._anchor is not None)

    def action_cursor_line_end(self, select: bool = False) -> None:
        if select and self._anchor is None:
            # Past the last character in navigate mode too, so that it is selected.
            self.move_cursor(super().get_cursor_line_end_location(), select=True)
        else:
            super().action_cursor_line_end(select)

    def action_cursor_document_start(self, select: bool = False) -> None:
        self.move_cursor((0, 0), select=select)

    def action_cursor_document_end(self, select: bool = False) -> None:
        end = self.document.end
        if self.mode == NAVIGATE and (not select or self._anchor is not None):
            end = motions.clamp(self.document.lines, end)
        self.move_cursor(end, select=select)

    def get_cursor_line_start_location(self, smart_home: bool = False) -> Location:
        # TextArea stops at the first character when lines don't wrap. Always go to the start.
        return super().get_cursor_line_start_location()

    def get_cursor_line_end_location(self) -> Location:
        end = super().get_cursor_line_end_location()
        return motions.clamp(self.document.lines, end) if self.mode == NAVIGATE else end

    def _reset_keys(self) -> None:
        self._count = ""
        self._pending_g = False

    @property
    def pending_keys(self) -> str:
        return self._count + ("g" if self._pending_g else "")

    # ----- Keys -----

    def check_consume_key(self, key: str, character: str | None = None) -> bool:
        return key == "tab" or (character is not None and character.isprintable())

    def on_blur(self) -> None:
        self._search_requested = False

    async def _on_key(self, event: events.Key) -> None:
        if self._search_requested and event.is_printable:
            event.stop()
            event.prevent_default()
            self.post_message(self.TypedAhead(events.Key(event.key, event.character)))
            return
        if event.key in _SELECT_KEYS:
            event.stop()
            event.prevent_default()
            self._reset_keys()
            self.toggle_selecting()
            action = "Start selection" if self._anchor is not None else "Cancel selection"
            self.post_message(self.CommandRun(describe(action, "ctrl+space")))
            return
        if event.key == "escape":
            event.stop()
            event.prevent_default()
            if self.mode == INSERT:
                self._report(INSERT_KEYS, "escape")
                self.enter_navigate()
            else:
                self._reset_keys()
                self._stop_selecting()
            return
        if self.mode == INSERT:
            self._report(INSERT_KEYS, event.key)
            return  # TextArea's own handler runs next.
        key = _ALIASES.get(event.key) or (event.character if event.is_printable else event.key)
        if key is not None and self._navigate(key):
            event.stop()
            event.prevent_default()
        elif event.is_printable or event.key == "tab":
            # Unused letters do nothing, rather than reaching other key bindings.
            event.stop()
            event.prevent_default()
        else:
            self._report(NAVIGATE_KEYS, event.key)

    def on_paste(self) -> None:
        if self.mode == INSERT:
            self.post_message(self.CommandRun("Paste"))

    def _report(self, names: dict[str, str], key: str, typed: str | None = None) -> None:
        """Tell the command bar about a key, if it is a command."""
        if name := names.get(key):
            self.post_message(self.CommandRun(describe(name, typed or key)))

    def _navigate(self, key: str) -> bool:
        """Run one navigate-mode key. Returns False if the key means nothing here."""
        if key.isascii() and key.isdigit() and (key != "0" or self._count):
            self._count = (self._count + key)[:6]
            self._pending_g = False
            return True
        had_count = bool(self._count)
        count = int(self._count or 1)
        after_g = self._pending_g
        typed = self.pending_keys + key
        self._reset_keys()

        lines = self.document.lines
        if key == "g":
            if after_g:
                self.go_to(count - 1, center=False)
            else:
                self._pending_g = True
                self._count = str(count) if had_count else ""
        elif key == "G":
            self.go_to(count - 1 if had_count else len(lines) - 1, center=False)
        elif key in motions.MOTIONS:
            position = motions.move(lines, self.cursor_location, key, count)
            self.move_cursor(position)
        elif key in ("j", "k"):
            self._move_rows(count if key == "j" else -count)
        elif key in ("ctrl+d", "ctrl+u"):
            rows = max(1, self.scrollable_content_region.height // 2) * count
            self._move_rows(rows if key == "ctrl+d" else -rows)
        elif key in ("/", "f"):
            self._search_requested = True
            self.post_message(self.SearchRequested())
        elif key in ("n", "N"):
            self.post_message(self.StepRequested(1 if key == "n" else -1))
        elif key == "i":
            self.enter_insert()
        elif key == "s":
            self.post_message(self.SaveRequested())
        elif key == "o":
            self.post_message(self.OpenRequested())
        elif key == "m":
            self.post_message(self.CommandsRequested())
        elif key == "u":
            self._replay(self.undo, count)
        elif key == "ctrl+r":
            self._replay(self.redo, count)
        else:
            return False
        if key in ("g", "G") and had_count and not self._pending_g:
            self.post_message(self.CommandRun(describe(f"Go to line {count}", typed)))
        else:
            self._report(NAVIGATE_KEYS, "gg" if after_g and key == "g" else key, typed)
        return True

    def _move_rows(self, rows: int) -> None:
        """Move by screen rows, so long wrapped paragraphs are easy to walk through."""
        step = self.get_cursor_down_location if rows > 0 else self.get_cursor_up_location
        edge = len(self.document.lines) - 1 if rows > 0 else 0
        for _ in range(abs(rows)):
            before = self.cursor_location
            target = step()
            # On the first or last screen row TextArea jumps to the line's end; Vim stays put.
            if target == before or (
                before[0] == edge and self._screen_row(target) == self._screen_row(before)
            ):
                break
            self.move_cursor(target, record_width=False)
        self.move_cursor(motions.clamp(self.document.lines, self.cursor_location), record_width=False)

    def _screen_row(self, location: tuple[int, int]) -> int:
        return self.wrapped_document.location_to_offset(location).y

    def _replay(self, action, count: int) -> None:
        for _ in range(count):
            action()
        self.move_cursor(motions.clamp(self.document.lines, self.cursor_location))
