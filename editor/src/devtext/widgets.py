"""The sidebar and the status bar."""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from .editor import INSERT
from .markdown import Heading
from .search import Match, excerpt

MAX_RESULTS = 500


class NavList(OptionList):
    """A list that also moves with Vim keys."""

    DEFAULT_CSS = """
    NavList, NavList:focus { height: 1fr; border: none; text-wrap: nowrap; text-overflow: ellipsis; }
    """

    BINDINGS = [
        Binding("j", "cursor_down", show=False),
        Binding("k", "cursor_up", show=False),
        Binding("g", "first", show=False),
        Binding("G", "last", show=False),
        Binding("ctrl+d", "page_down", show=False),
        Binding("ctrl+u", "page_up", show=False),
    ]


class Sidebar(Vertical):
    DEFAULT_CSS = """
    Sidebar { dock: left; height: 1fr; }
    Sidebar.-hidden { display: none; }
    Sidebar Static { height: 1; }
    Sidebar Input, Sidebar Input:focus { border: none; height: 1; }
    Sidebar.-no-query #search-results { display: none; }
    """

    def __init__(self) -> None:
        super().__init__(id="sidebar", classes="-no-query")
        self.headings: list[Heading] = []

    def compose(self) -> ComposeResult:
        yield Static("Outline", classes="sidebar-title")
        yield NavList(id="outline")
        yield Static("Search", id="search-title", classes="sidebar-title")
        yield Input(placeholder="Find in this document", id="search-input", select_on_focus=True)
        yield Static("", id="search-count")
        yield NavList(id="search-results")

    @property
    def outline(self) -> NavList:
        return self.query_one("#outline", NavList)

    @property
    def results(self) -> NavList:
        return self.query_one("#search-results", NavList)

    @property
    def search_input(self) -> Input:
        return self.query_one("#search-input", Input)

    def focus_section(self, step: int) -> None:
        """Move to the next (1) or previous (-1) of the outline, the search box and the results."""
        sections = [self.outline, self.search_input]
        if self.results.option_count:
            sections.append(self.results)
        focused = [index for index, section in enumerate(sections) if section.has_focus]
        start = focused[0] if focused else (-1 if step > 0 else 0)
        sections[(start + step) % len(sections)].focus()

    def show_outline(self, headings: list[Heading]) -> None:
        old, self.headings = self.headings, headings
        # Line numbers change with every new line; only redraw when the list looks different.
        if [h[:2] for h in old] == [h[:2] for h in headings]:
            return
        top = min((heading.level for heading in headings), default=1)
        kept = self.outline.highlighted
        self.outline.clear_options()
        self.outline.add_options(
            Option(Content("  " * (heading.level - top) + (heading.title or "(untitled)")))
            for heading in headings
        )
        if kept is not None and headings:
            self.outline.highlighted = min(kept, len(headings) - 1)

    def follow_cursor(self, row: int) -> None:
        """Highlight the heading that the cursor is under."""
        if self.outline.has_focus:
            return
        above = [index for index, heading in enumerate(self.headings) if heading.row <= row]
        self.outline.highlighted = above[-1] if above else None

    def show_results(self, query: str, matches: list[Match], lines: list[str]) -> None:
        self.set_class(not query, "-no-query")
        self.results.clear_options()
        options = []
        for match in matches[:MAX_RESULTS]:
            text, start, end = excerpt(lines[match.row], match)
            options.append(Option(Content(text).stylize("bold", start, end)))
        self.results.add_options(options)

    def show_count(self, query: str, total: int, current: int | None) -> None:
        if not query:
            text = ""
        elif not total:
            text = "No matches"
        elif current is None:
            text = f"{total:,} match" + ("" if total == 1 else "es")
        else:
            text = f"{current + 1:,} of {total:,}"
        self.query_one("#search-count", Static).update(Content(text))
        if current is not None and current < self.results.option_count and not self.results.has_focus:
            self.results.highlighted = current


class StatusBar(Horizontal):
    DEFAULT_CSS = """
    StatusBar { dock: bottom; height: 1; }
    StatusBar #mode { width: auto; padding: 0 1; }
    StatusBar #hints { width: 1fr; padding: 0 1; text-wrap: nowrap; text-overflow: ellipsis; }
    StatusBar #info { width: auto; padding: 0 1; text-wrap: nowrap; }
    """

    COMPONENT_CLASSES = {"status--key", "status--file", "status--unsaved"}

    HINTS = {
        "insert": [
            ("esc", "Navigate"),
            ("⌥s", "Save"),
            ("⌥f", "Search"),
            ("⌥b", "Sidebar"),
            ("⌥p", "Palette"),
        ],
        "navigate": [
            ("i", "Insert"),
            ("hjkl", "Move"),
            ("/", "Search"),
            ("s", "Save"),
            ("o", "Open"),
            ("⌥tab", "Sidebar"),
            ("m", "Commands"),
        ],
    }

    def __init__(self) -> None:
        super().__init__(id="status")

    def compose(self) -> ComposeResult:
        yield Static(id="mode")
        yield Static(id="hints")
        yield Static(id="info")

    def show_mode(self, mode: str) -> None:
        badge = self.query_one("#mode", Static)
        badge.update("INSERT" if mode == INSERT else "NAVIGATE")
        badge.set_class(mode != INSERT, "-navigate")
        key_style = self.get_visual_style("status--key", partial=True)
        parts: list[Content] = []
        for key, label in self.HINTS[mode]:
            parts += [Content(key).stylize(key_style), Content(f" {label}  ")]
        self.query_one("#hints", Static).update(Content("").join(parts))

    def show_info(self, name: str, unsaved: bool, words: int, row: int, column: int, keys: str) -> None:
        file_style = self.get_visual_style("status--file", partial=True)
        unsaved_style = self.get_visual_style("status--unsaved", partial=True)
        content = Content("").join(
            [
                Content(f"{keys}  " if keys else ""),
                Content("● " if unsaved else "").stylize(unsaved_style),
                Content(name).stylize(file_style),
                Content(f"  {words:,} word{'' if words == 1 else 's'}  {row + 1}:{column + 1}"),
            ]
        )
        self.query_one("#info", Static).update(content)
