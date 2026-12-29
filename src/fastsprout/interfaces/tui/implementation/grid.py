"""Keep sorting, paging and selection local to the mounted table."""

from pydantic import BaseModel
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import DataTable, Input, Static

from fastsprout.core import BaseSchema
from fastsprout.core.dto.conversion import field_names

from ...common import bindings
from ...common.datas import selected_operations
from .. import tui
from ..protocols.recordable import Recordable
from .navigation import choices

__all__ = ["Grid"]


def sort_key(value: object) -> tuple[bool, float | str]:
    return value is None, value if isinstance(value, (int, float)) else str(
        value
    )


class Grid(Vertical):
    def __init__(self, service: Recordable, vim: bool) -> None:
        super().__init__()
        self.service: Recordable = service
        selected = selected_operations(bindings(type(service)), "tui", tui)
        self.operations: frozenset[str] = (
            service.operations
            if selected is None
            else service.operations & selected
        )
        self.vim: bool = vim
        self.table: DataTable[Text] = DataTable(cursor_type="cell")
        self.search: Input = Input(placeholder="Find in table")
        self.details: Static = Static(classes="details", markup=False)
        self.controls: Static = Static(classes="controls", markup=False)
        self.page: int = 0
        self.page_size: int = 50
        self.rows: list[BaseModel] = []
        self.keys: list[object] = []
        self.marked: set[object] = set()
        self.filters: BaseSchema | None = None
        self.order: str = ""
        self.reverse: bool = False
        self.prefix: str = ""
        self.busy: bool = False
        self.custom: dict[str, tuple[str, str]] = {}
        self.border_title: str = type(service).__name__.removesuffix("Service")

    def compose(self) -> ComposeResult:
        self.search.display = False
        yield self.search
        yield self.table
        yield self.details
        yield self.controls

    def choices(self) -> dict[str, tuple[str, str]]:
        return choices(self.vim, self.custom, self.operations)

    def hints(self) -> None:
        position = (
            f"{self.page * self.page_size + self.table.cursor_row + 1}/{len(self.rows)}"
            if self.keys
            else "No records"
        )
        mode = "NORMAL " if self.vim else ""
        keys = "  ".join(
            f"[{key}] {label}"
            for key, (_, label) in self.choices().items()
            if key in {"a", "i", "dd", "f5"} or key in self.custom
        )
        self.controls.update(
            Text(
                f"{mode}{position}  {len(self.marked)} selected  {keys}  [?] Actions"
            )
        )

    def redraw(self, *, keep: bool = True) -> None:
        selected = self.selected if keep else None
        self.table.clear(columns=True)
        self.keys.clear()
        self.details.update("")
        if not self.rows:
            self.hints()
            return
        names = field_names(self.service.entity, "read")
        columns = [
            key for key in type(self.rows[0]).model_fields if key in names
        ]
        self.table.add_columns(*(Text(name) for name in columns))
        start = self.page_start(selected)
        for row in self.rows[start : start + self.page_size]:
            key = getattr(row, "id", None)
            self.keys.append(key)
            self.table.add_row(
                *(
                    Text(
                        str(getattr(row, name)),
                        style="reverse" if key in self.marked else "",
                    )
                    for name in columns
                )
            )
        if selected is not None and selected in self.keys:
            self.table.move_cursor(row=self.keys.index(selected))
        self.hints()

    def page_start(self, selected: object) -> int:
        if self.order:
            self.rows.sort(
                key=lambda row: sort_key(getattr(row, self.order)),
                reverse=self.reverse,
            )
        if selected is not None:
            position = next(
                (
                    i
                    for i, row in enumerate(self.rows)
                    if getattr(row, "id", None) == selected
                ),
                None,
            )
            if position is not None:
                self.page = position // self.page_size
        self.page = min(self.page, (len(self.rows) - 1) // self.page_size)
        return self.page * self.page_size

    @property
    def selected(self) -> object:
        index = self.table.cursor_row
        return self.keys[index] if index < len(self.keys) else None

    @on(DataTable.HeaderSelected)
    def sort(self, event: DataTable.HeaderSelected) -> None:
        column = str(self.table.ordered_columns[event.column_index].label)
        self.reverse = column == self.order and not self.reverse
        self.order = column
        self.redraw()

    def find(self, step: int) -> None:
        size = len(self.keys)
        for offset in range(1, size + 1):
            index = (self.table.cursor_row + offset * step) % size
            if any(
                self.search.value.casefold() in cell.plain.casefold()
                for cell in self.table.get_row_at(index)
            ):
                self.table.move_cursor(row=index)
                return
        self.controls.update("No match")

    def turn_page(self, step: int) -> None:
        self.page = max(0, self.page + step)
        self.redraw(keep=False)
