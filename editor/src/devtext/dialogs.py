"""Modal questions."""

from collections.abc import Callable
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

from .commands import COMMANDS

_LAYOUT = """
    {name} {{ align: center middle; }}
    {name} .dialog {{ width: 70; max-width: 95%; height: auto; padding: 1 2; }}
    {name} .dialog-buttons {{ height: 1; margin-top: 1; }}
    {name} Button, {name} Button:focus, {name} Button:hover {{
        height: 1; min-width: 10; border: none !important; margin-right: 2; padding: 0 1;
    }}
    {name} Input, {name} Input:focus {{ border: none; height: 1; margin-top: 1; }}
"""


class ChoiceDialog(ModalScreen[str | None]):
    """Ask a question with a button for each answer. Escape gives None."""

    DEFAULT_CSS = _LAYOUT.format(name="ChoiceDialog")
    BINDINGS = [
        Binding("escape", "dismiss(None)", show=False),
        Binding("left,h", "app.focus_previous", show=False),
        Binding("right,l", "app.focus_next", show=False),
    ]

    def __init__(self, title: str, detail: str, choices: dict[str, str]) -> None:
        super().__init__()
        self._title, self._detail, self._choices = title, detail, choices

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(Content(self._title), classes="dialog-title")
            yield Static(Content(self._detail), classes="dialog-detail")
            with Horizontal(classes="dialog-buttons"):
                for key, label in self._choices.items():
                    yield Button(Content(label), id=key)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id)


class PathDialog(ModalScreen[Path | None]):
    """Ask where to save. Replacing another file, or changes that another program made, needs a second Enter."""

    DEFAULT_CSS = _LAYOUT.format(name="PathDialog")
    BINDINGS = [Binding("escape", "dismiss(None)", show=False)]
    HEADING = "Save as"
    HINT = "Enter to save, Esc to cancel"

    def __init__(
        self,
        suggested: Path,
        current: Path | None = None,
        changed_on_disk: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__()
        self._suggested, self._current = suggested, current
        self._changed_on_disk = changed_on_disk
        self._confirmed: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(self.HEADING, classes="dialog-title")
            yield Input(self._initial_value(), id="path", select_on_focus=False)
            yield Static(self.HINT, id="path-message", classes="dialog-detail")

    def _initial_value(self) -> str:
        return str(self._suggested)

    def on_input_changed(self) -> None:
        self._confirmed = None

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if not event.value.strip():
            return self._say("Type a file name")
        path = Path(event.value.strip()).expanduser()
        if not path.is_absolute():
            path = self._suggested.parent / path
        if problem := self._problem(path):
            return self._say(problem)
        self.dismiss(path)

    def _problem(self, path: Path) -> str | None:
        """Why the path can't be used, or None if it can."""
        if path.is_dir():
            return "That is a folder. Add a file name"
        if not path.parent.is_dir():
            return f"There is no folder {path.parent}"
        if path.exists() and path != self._confirmed:
            if path != self._current:
                self._confirmed = path
                return f"{path.name} already exists. Press Enter again to replace it"
            if self._changed_on_disk():
                self._confirmed = path
                return f"Another program changed {path.name}. Press Enter again to replace it"
        return None

    def _say(self, message: str) -> None:
        label = self.query_one("#path-message", Static)
        label.update(Content(message))
        label.set_classes("dialog-error")


class OpenDialog(PathDialog):
    """Ask which file to open. The suggested path is the folder to start in."""

    HEADING = "Open"
    HINT = "Enter to open, Esc to cancel"

    def _initial_value(self) -> str:
        return f"{self._suggested}/".replace("//", "/")

    def _problem(self, path: Path) -> str | None:
        if path.is_dir():
            return "That is a folder. Add a file name"
        if not path.exists():
            return f"There is no file {path}"
        return None


class CommandsDialog(ModalScreen[None]):
    """List every key command."""

    DEFAULT_CSS = (
        _LAYOUT.format(name="CommandsDialog")
        + """
    CommandsDialog #commands { height: auto; max-height: 100%; }
    CommandsDialog .dialog { max-height: 90%; }
    CommandsDialog .dialog-title { margin-top: 1; }
    CommandsDialog #commands-title { margin-top: 0; }
    """
    )
    BINDINGS = [
        Binding("escape,m,q,enter", "dismiss(None)", show=False),
        Binding("j", "scroll('scroll_down')", show=False),
        Binding("k", "scroll('scroll_up')", show=False),
        Binding("ctrl+d", "scroll('scroll_page_down')", show=False),
        Binding("ctrl+u", "scroll('scroll_page_up')", show=False),
        Binding("g", "scroll('scroll_home')", show=False),
        Binding("G", "scroll('scroll_end')", show=False),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll(classes="dialog", id="commands"):
            yield Static(
                "Commands: j and k to scroll, Esc to close", id="commands-title", classes="dialog-detail"
            )
            for heading, commands in COMMANDS.items():
                yield Static(heading, classes="dialog-title")
                yield Static(
                    Content("\n").join(Content(f"{keys:<10}{label}") for keys, label in commands),
                    classes="dialog-detail",
                )

    def action_scroll(self, method: str) -> None:
        getattr(self.query_one("#commands"), method)(animate=False)
