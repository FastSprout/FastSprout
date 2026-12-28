"""Browse an active DataS group and submit its enabled operations."""

from collections.abc import Callable
from functools import partial
from typing import ClassVar, cast

from pydantic import BaseModel
from rich.console import RenderableType
from rich.text import Text
from textual import on
from textual.events import Key
from textual.widgets import DataTable, Input

from fastsprout.core import BaseSchema
from fastsprout.core.dto.conversion import field_names
from fastsprout.core.types.protocols.identificable import Identificatable

from ...common.implementation.result import result_view
from .dialogs import Choices, Confirm, Detail
from .form import RequestForm
from .grid import Grid
from .navigation import move
from .records import write_model, write_records

__all__ = ["Records"]


class Records(Grid):
    render_detail: Callable[[object], RenderableType] = staticmethod(
        result_view
    )
    rows: list[BaseModel]
    prefix: str
    filters: BaseSchema | None
    busy: bool
    DEFAULT_CSS: ClassVar[str] = """
    Records { border: round $panel; }
    Records:focus-within { border: round $accent; }
    Records DataTable { height: 1fr; }
    Records .details { height: auto; max-height: 6; }
    Records .controls { color: $text-muted; }
    """

    async def on_mount(self) -> None:
        await self.load()

    async def load(self) -> None:
        if "list" not in self.operations:
            self.hints()
            return
        self.controls.update("Loading...")
        try:
            page = await self.service.list(filters=self.filters)
        except Exception as error:
            self.controls.update(Text(f"{error}   F5 Retry"))
            return
        self.rows = list(page.items)
        self.marked.clear()
        self.redraw()

    @on(DataTable.RowHighlighted)
    @on(DataTable.CellHighlighted)
    def highlight(self) -> None:
        self.hints()
        if not self.details.display:
            return
        self.run_worker(
            self.show_detail(self.selected), exclusive=True, group="details"
        )

    async def show_detail(self, key: object) -> None:
        if key is None or "get" not in self.operations:
            return
        if not isinstance(key, Identificatable):
            self.details.update("Invalid record identifier")
            return
        self.details.update("Loading...")
        try:
            value = await self.service.get(key)
            content = (
                self.render_detail(
                    value.model_dump(
                        include=set(field_names(self.service.entity, "read"))
                    )
                )
                if isinstance(value, BaseModel)
                else Text("")
            )
        except Exception as error:
            content = Text(str(error))
        if key == self.selected and self.is_mounted:
            self.details.update(content)

    @on(DataTable.RowSelected)
    @on(DataTable.CellSelected)
    async def open_detail(self) -> None:
        if self.selected is not None and "get" in self.operations:
            if not self.details.display:
                await self.show_detail(self.selected)
            self.app.push_screen(Detail(self.details.content))

    @on(Input.Submitted)
    def searched(self, event: Input.Submitted) -> None:
        event.stop()
        self.search.display = False
        self.table.focus()
        self.find(1)

    async def on_key(self, event: Key) -> None:
        if self.search.has_focus:
            if event.key == "escape":
                self.search.display = False
                self.table.focus()
                event.stop()
            return
        key = event.character if event.is_printable else event.key
        key = key or event.key
        if self.prefix and key == self.prefix:
            key += key
        self.prefix = ""
        if await self.handle(key):
            event.stop()
            event.prevent_default()

    async def handle(self, key: str) -> bool:
        if key in self.choices():
            await self.invoke(self.choices()[key][0])
        elif key == "?":
            self.app.push_screen(Choices(self.choices()), self.choose)
        elif key == "/":
            self.search.display = True
            self.search.focus()
        elif key == "f" and self.service.filter_schema:
            self.app.push_screen(
                RequestForm("Filter", self.service.filter_schema),
                self.apply_filter,
            )
        else:
            return self.navigate(key)
        return True

    def navigate(self, key: str) -> bool:
        if key == "v" and self.selected is not None:
            self.marked.symmetric_difference_update({self.selected})
            self.redraw()
        elif key in ("[", "]"):
            self.turn_page(1 if key == "]" else -1)
        elif key in ("n", "N"):
            self.find(1 if key == "n" else -1)
        elif key in ("d", "g") and (self.vim or key * 2 in self.custom):
            self.prefix = key
        else:
            return self.vim and move(self.table, key)
        return True

    async def choose(self, operation: str | None) -> None:
        if operation:
            await self.invoke(operation)

    async def apply_filter(self, data: BaseModel | None) -> None:
        if data is not None:
            self.filters = cast(BaseSchema, data)
            self.page = 0
            await self.load()

    async def invoke(self, operation: str) -> None:
        if self.busy or operation not in self.operations:
            return
        if operation == "list":
            await self.load()
        elif operation == "get":
            await self.open_detail()
        else:
            self.request_write(operation)

    def request_write(self, operation: str) -> None:
        keys = (
            list(self.marked)
            if operation.startswith("bulk_")
            else [self.selected]
        )
        if not operation.endswith(("create", "upsert")) and (
            not keys or None in keys
        ):
            self.controls.update("Select records first")
            return
        if operation.endswith("delete"):
            self.app.push_screen(
                Confirm(len(keys)), partial(self.delete, operation, keys)
            )
        else:
            self.app.push_screen(
                RequestForm(operation, write_model(self.service, operation)),
                partial(self.save, operation, keys),
            )

    async def delete(
        self, operation: str, keys: list[object], confirmed: bool | None
    ) -> None:
        if confirmed:
            await self.write(operation, keys, None)

    async def save(
        self, operation: str, keys: list[object], data: BaseModel | None
    ) -> None:
        if data is not None:
            await self.write(operation, keys, data)

    async def write(
        self, operation: str, keys: list[object], data: BaseModel | None
    ) -> None:
        self.busy = True
        try:
            await write_records(self.service, operation, keys, data)
        except Exception as error:
            self.controls.update(Text(str(error)))
            if data is not None:
                self.app.push_screen(
                    RequestForm(
                        operation,
                        type(data),
                        data.model_dump(exclude_unset=True),
                    ),
                    partial(self.save, operation, keys),
                )
        else:
            await self.load()
        finally:
            self.busy = False
