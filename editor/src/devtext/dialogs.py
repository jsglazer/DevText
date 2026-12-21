"""Modal questions."""

from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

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
    """Ask where to save. A name that is already taken needs a second Enter."""

    DEFAULT_CSS = _LAYOUT.format(name="PathDialog")
    BINDINGS = [Binding("escape", "dismiss(None)", show=False)]

    def __init__(self, suggested: Path, current: Path | None) -> None:
        super().__init__()
        self._suggested, self._current = suggested, current
        self._confirmed: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static("Save as", classes="dialog-title")
            yield Input(str(self._suggested), id="path", select_on_focus=False)
            yield Static("Enter to save, Esc to cancel", id="path-message", classes="dialog-detail")

    def on_input_changed(self) -> None:
        self._confirmed = None

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if not event.value.strip():
            return self._say("Type a file name")
        path = Path(event.value.strip()).expanduser()
        if not path.is_absolute():
            path = self._suggested.parent / path
        if path.is_dir():
            return self._say("That is a folder. Add a file name")
        if not path.parent.is_dir():
            return self._say(f"There is no folder {path.parent}")
        if path.exists() and path != self._current and path != self._confirmed:
            self._confirmed = path
            return self._say(f"{path.name} already exists. Press Enter again to replace it")
        self.dismiss(path)

    def _say(self, message: str) -> None:
        label = self.query_one("#path-message", Static)
        label.update(Content(message))
        label.set_classes("dialog-error")
