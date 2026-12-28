"""Build editable request fields from Pydantic models."""

from enum import Enum
from typing import ClassVar, Literal, get_args, get_origin

from pydantic import BaseModel, SecretBytes, SecretStr, ValidationError
from pydantic.fields import FieldInfo
from pydantic_core import to_json
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from ...common.implementation.terminal import decode, needs_json, option_type

__all__ = ["RequestForm"]


def choices(annotation: object) -> tuple[object, ...]:
    if get_origin(annotation) is Literal:
        return get_args(annotation)
    if annotation is bool:
        return (True, False)
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return tuple(member.value for member in annotation)
    return ()


def editor(field: FieldInfo) -> Input | Select[object]:
    annotation = option_type(field.annotation)
    if values := choices(annotation):
        return Select(
            [(Text(str(item)), item) for item in values],
            prompt="Choose a value",
        )
    structured = needs_json(annotation) or get_origin(annotation) is list
    return Input(
        placeholder="JSON"
        if structured
        else getattr(annotation, "__name__", "Value"),
        password=annotation in (SecretStr, SecretBytes),
    )


def read(field: FieldInfo, widget: Input | Select[object]) -> object:
    value = widget.value
    annotation = option_type(field.annotation)
    if isinstance(value, str) and (
        needs_json(annotation) or get_origin(annotation) is list
    ):
        return decode(value)
    return value


class RequestForm(ModalScreen[BaseModel | None]):
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "cancel", "Back"),
        ("ctrl+r", "submit", "Run"),
    ]
    DEFAULT_CSS: ClassVar[str] = """
    RequestForm { align: center middle; background: $background 80%; }
    RequestForm > VerticalScroll { width: 76; max-width: 95%; height: auto; max-height: 90%; padding: 1 2; background: $panel; border: round $accent; }
    RequestForm Label { margin-top: 1; text-style: bold; }
    RequestForm Horizontal { height: auto; margin-top: 1; }
    RequestForm Button { margin-right: 1; }
    RequestForm .errors { color: $error; }
    """

    def __init__(
        self,
        path: str,
        model: type[BaseModel],
        values: dict[str, object] | None = None,
    ) -> None:
        super().__init__()
        self.model: type[BaseModel] = model
        self.path: str = path
        self.fields: dict[str, Input | Select[object]] = {
            name: editor(field) for name, field in model.model_fields.items()
        }

        for name, value in (values or {}).items():
            widget = self.fields[name]
            if isinstance(widget, Input):
                widget.value = (
                    to_json(value).decode()
                    if widget.placeholder == "JSON"
                    else str(value)
                )
            else:
                widget.value = value

    def compose(self) -> ComposeResult:
        with VerticalScroll() as panel:
            panel.border_title = self.path
            panel.can_focus = False
            for name, widget in self.fields.items():
                field = self.model.model_fields[name]
                suffix = " *" if field.is_required() else " (optional)"
                yield Label(Text(name.replace("_", " ").title() + suffix))
                if field.description:
                    yield Static(Text(field.description))
                yield widget
            yield Static("", classes="errors")
            with Horizontal():
                yield Button("Run  Ctrl+R", variant="primary", id="run")
                yield Button("Back  Esc", id="back")

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "run":
            self.action_submit()
        else:
            self.action_cancel()

    def on_input_submitted(self) -> None:
        self.action_submit()

    def action_submit(self) -> None:
        values = {
            name: read(self.model.model_fields[name], widget)
            for name, widget in self.fields.items()
            if widget.value not in ("", Select.NULL)
        }
        try:
            request = self.model.model_validate(values, by_name=True)
        except ValidationError as error:
            issues = error.errors(include_input=False, include_url=False)
            message = "\n".join(
                f"{'.'.join(map(str, issue['loc']))}: {issue['msg']}"
                for issue in issues
            )
            self.query_one(".errors", Static).update(Text(message))
            return
        self.dismiss(request)
