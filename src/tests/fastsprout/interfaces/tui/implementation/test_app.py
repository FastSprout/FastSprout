"""Drive the real Textual app with its headless keyboard pilot."""

import asyncio
from collections.abc import AsyncIterator
from typing import Literal

import pytest
from rich.text import Text
from textual.widgets import Input, Static

import fastsprout.interfaces.tui as interface
from fastsprout.core import (
    BaseSchema,
    FastSproutError,
    PositiveInt,
    PydanticField,
    StrEnum,
)
from fastsprout.interfaces.common import ActionGroup, BoundAction
from fastsprout.interfaces.tui import TUIApp, tui
from fastsprout.interfaces.tui.implementation.form import RequestForm


class OrderSchema(BaseSchema):
    quantity: PositiveInt
    region: Literal["North", "South"] = "North"


def order(request: OrderSchema) -> OrderSchema:
    return request


async def levels() -> AsyncIterator[OrderSchema]:
    yield OrderSchema(quantity=1)
    yield OrderSchema(quantity=2)


group = (ActionGroup("StockService", 2, 1),)
actions = (
    BoundAction(order, "order", group, (), (tui,)),
    BoundAction(levels, "levels", group, (tui,)),
    BoundAction(order, "hidden", (), ()),
)


class StoreApp(TUIApp):
    TITLE = "Store"

    def render_result(self, value: object) -> Text:
        assert isinstance(value, OrderSchema)
        return Text(f"{value.region} x {value.quantity}")


async def test_form_validation_and_custom_view() -> None:
    app = StoreApp(actions)
    async with app.run_test() as pilot:
        await pilot.press("/", "o", "r", "enter")
        assert isinstance(app.screen, RequestForm)
        assert isinstance(app.focused, Input)
        await pilot.press("0", "enter")
        assert "greater than 0" in str(
            app.screen.query_one(".errors", Static).content
        )
        assert not app.menu.display
        await pilot.press(
            "backspace", "3", "tab", "enter", "down", "down", "enter", "ctrl+r"
        )
        await pilot.pause()
        assert "South x 3" in app.history.lines[-1].text
        await pilot.press("ctrl+l")
        assert not app.history.lines


async def test_menu_navigation_and_stream() -> None:
    app = StoreApp(actions)
    async with app.run_test() as pilot:
        await pilot.press("/", "down", "up", "down")
        assert app.matches == ["/stock order", "/stock levels"]
        assert app.menu.highlighted == 1
        await pilot.press("enter")
        await pilot.pause()
        assert [line.text for line in app.history.lines[-2:]] == [
            "North x 1",
            "North x 2",
        ]


async def test_cancel_form_and_empty_search() -> None:
    app = TUIApp(actions)
    async with app.run_test() as pilot:
        await pilot.press("/", "z", "enter")
        assert not app.menu.display
        await pilot.press("escape", "/", "enter", "escape")
        await pilot.pause()
        assert app.focused is app.prompt
        assert app.pending is None


@pytest.mark.parametrize("quit_app", [True, False])
async def test_running_action_cleanup(quit_app: bool) -> None:
    closed = asyncio.Event()

    async def hold() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            closed.set()

    app = TUIApp([BoundAction(hold, "hold", (), (tui,))])
    async with app.run_test() as pilot:
        await pilot.press("/", "enter")
        assert app.pending is not None
        app.select_command(0)
        if not quit_app:
            await pilot.press("escape")
            assert closed.is_set()
    assert closed.is_set()


def test_duplicate_paths() -> None:
    with pytest.raises(FastSproutError, match="/stock order"):
        TUIApp([*actions, actions[0]])
    assert not hasattr(interface, "missing")


async def test_mouse_selection_and_failure() -> None:
    def fail() -> None:
        raise FastSproutError("Missing stock")

    app = TUIApp([BoundAction(fail, "fail", (), (tui,))])
    async with app.run_test() as pilot:
        await pilot.press("/")
        await pilot.click("#commands", offset=(1, 0))
        await pilot.pause()
        assert "Missing stock" in app.history.lines[-1].text
        assert app.focused is app.prompt


async def test_typed_fields_and_buttons() -> None:
    class Mode(StrEnum):
        DAILY = "daily"
        WEEKLY = "weekly"

    class FilterSchema(BaseSchema):
        labels: dict[str, int] = PydanticField(description="Label weights")
        mode: Mode = Mode.DAILY
        enabled: bool = True

    def filter_rows(request: FilterSchema, /) -> FilterSchema:
        return request

    app = TUIApp([BoundAction(filter_rows, "filter", (), (tui,))])
    async with app.run_test(size=(90, 38)) as pilot:
        await pilot.press("/", "enter")
        await pilot.click("#back")
        await pilot.pause()
        assert app.focused is app.prompt
        await pilot.press("/", "enter")
        assert isinstance(app.focused, Input)
        app.focused.value = '{"a":1}'
        await pilot.click("#run")
        await pilot.pause()
        assert any("daily" in line.text for line in app.history.lines)


async def test_inline_flags_and_help() -> None:
    app = StoreApp(actions)
    async with app.run_test() as pilot:
        for args in ("--help", "--quantity 3 --region South", "--unknown"):
            app.prompt.value = "/stock order " + args
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
        assert any("South x 3" in line.text for line in app.history.lines)
        assert any("--quantity" in line.text for line in app.history.lines)
        assert "unknown" in str(app.status.content)
        app.prompt.value = "/stock order --region South"
        await pilot.pause()
        await pilot.press("enter")
        assert isinstance(app.screen, RequestForm)
        await pilot.press("5", "enter")
        assert any("South x 5" in line.text for line in app.history.lines)


async def test_prompt_completion() -> None:
    app = StoreApp(actions)
    async with app.run_test() as pilot:
        await pilot.press("/", "o", "r", "tab")
        assert app.prompt.value == "/stock order "
        await pilot.press("-", "-", "q", "tab")
        assert app.prompt.value.endswith("--quantity ")
        await pilot.press("3", "tab")
        assert app.prompt.value == "/stock order --quantity 3"
        app.prompt.value = "/stock levels --bad"
        await pilot.pause()
        await pilot.press("enter")
        assert "no options" in str(app.status.content)


def test_generated_crud_operations_are_not_prompt_commands() -> None:
    crud = (ActionGroup("ProductsService", 1, 1, crud=True),)
    assert not TUIApp([BoundAction(order, "create", crud, (tui,))]).commands
