"""Use the Textual screen stack to preserve focus and selection."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.visual import VisualType
from textual.widgets import OptionList, Static

__all__ = ["Choices", "Confirm", "Detail"]


class Confirm(ModalScreen[bool]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss", "Cancel")]

    def __init__(self, count: int) -> None:
        super().__init__()
        self.count: int = count

    def compose(self) -> ComposeResult:
        yield OptionList("Cancel", f"Delete {self.count} record(s)")

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        self.dismiss(event.option_index == 1)


class Choices(ModalScreen[str]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss", "Back")]

    def __init__(self, options: dict[str, tuple[str, str]]) -> None:
        super().__init__()
        self.options: dict[str, tuple[str, str]] = options

    def compose(self) -> ComposeResult:
        yield OptionList(
            *(f"{key}    {label}" for key, (_, label) in self.options.items()),
            markup=False,
        )

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        self.dismiss(list(self.options.values())[event.option_index][0])


class Detail(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "dismiss", "Back")]

    def __init__(self, value: VisualType) -> None:
        super().__init__()
        self.value: VisualType = value

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(self.value, markup=False)
