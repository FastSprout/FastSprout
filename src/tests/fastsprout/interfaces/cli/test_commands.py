"""Parse real Typer commands and completion requests."""

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from typing import Annotated, Literal

import pytest

import fastsprout.interfaces.cli as interface
from fastsprout.core import (
    BaseSchema,
    Depends,
    FastSproutError,
    PydanticField,
    StrEnum,
)
from fastsprout.interfaces.cli import CLI
from fastsprout.interfaces.cli.declaration import CLIUsageError, command
from fastsprout.interfaces.common import ActionGroup, BoundAction


class Region(StrEnum):
    NORTH = "north"
    SOUTH = "south"


class AddressSchema(BaseSchema):
    number: int


class OrderSchema(BaseSchema):
    item_count: int = PydanticField(gt=0, description="Units to ship")
    currency: Literal["PLN", "EUR"] = "PLN"
    region: Region = Region.NORTH
    address: AddressSchema | None = None
    notify: bool = True


def order(*, request: OrderSchema) -> OrderSchema:
    return request


async def events() -> AsyncIterator[AddressSchema]:
    yield AddressSchema(number=2)
    yield AddressSchema(number=3)


group = (ActionGroup("ShopService", 2, 1),)
commands = (
    BoundAction(order, "place_order", group, (), (command,)),
    BoundAction(events, "events", group, (command,)),
    BoundAction(events, "hidden", (), ()),
)


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("--output r", "rich"),
        ("sh", "shop"),
        ("shop pl", "place-order"),
        ("shop place-order --it", "--item-count"),
        ("shop place-order --currency E", "EUR"),
        ("shop place-order --region n", "north"),
    ],
)
async def test_bash_completion(
    words: str,
    expected: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("_STORE_COMPLETE", "complete_bash")
    monkeypatch.setenv("COMP_WORDS", f"store {words}")
    monkeypatch.setenv("COMP_CWORD", str(len(words.split())))
    await CLI(name="store").run_actions(commands)
    assert capsys.readouterr().out.strip() == expected


async def test_help(capsys: pytest.CaptureFixture[str]) -> None:
    await CLI(args=["shop", "place-order", "--help"]).run_actions(commands)
    assert "Units to ship" in capsys.readouterr().out
    await CLI(args=[]).run_actions(commands)
    assert "hidden" not in capsys.readouterr().out


async def test_help_consumer_closes_pipe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reader, writer = os.pipe()
    os.close(reader)
    with (
        os.fdopen(writer, "w", buffering=1) as output,
        monkeypatch.context() as patch,
    ):
        patch.setattr(sys, "stdout", output)
        patch.setattr(sys, "stderr", sys.stderr)
        await CLI(args=["--help"]).run_actions(commands)


async def test_nested_request(capsys: pytest.CaptureFixture[str]) -> None:
    await CLI(
        args=[
            "shop",
            "place-order",
            "--item-count",
            "4",
            "--no-notify",
            "--address",
            '{"number":9}',
        ]
    ).run_actions(commands)
    assert OrderSchema.model_validate_json(
        capsys.readouterr().out
    ) == OrderSchema(
        item_count=4, address=AddressSchema(number=9), notify=False
    )


async def test_stream(capsys: pytest.CaptureFixture[str]) -> None:
    await CLI(args=["shop", "events"]).run_actions(commands)
    assert capsys.readouterr().out.splitlines() == [
        '{"number":2}',
        '{"number":3}',
    ]


@pytest.mark.parametrize(
    "args",
    [
        ["--item-count", "0"],
        ["--item-count", "ten"],
        [],
        ["--item-count", "1", "--address", "bad"],
        ["--item-count", "1", "--currency", "GBP"],
    ],
)
async def test_invalid_input(args: list[str]) -> None:
    with pytest.raises(CLIUsageError):
        await CLI(args=["shop", "place-order", *args]).run_actions(commands)


async def test_conflicts() -> None:
    with pytest.raises(FastSproutError, match="shop place-order"):
        await CLI().run_actions((*commands, commands[0]))


async def test_input_contract() -> None:
    with pytest.raises(FastSproutError, match="Pydantic"):
        await CLI().run_actions(
            [BoundAction(lambda value: value, "broken", (), (command,))]
        )


async def test_bad_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("_STORE_COMPLETE", "complete_unknown")
    with pytest.raises(CLIUsageError):
        await CLI(name="store").run_actions(commands)


def test_passive_import() -> None:
    script = """
import sys
import fastsprout.interfaces.cli as interface
assert 'typer' not in sys.modules
"""
    assert not hasattr(interface, "missing")
    subprocess.run([sys.executable, "-c", script], check=True)


async def test_positional_request(capsys: pytest.CaptureFixture[str]) -> None:
    def show(request: AddressSchema, /) -> AddressSchema:
        return request

    await CLI(args=["show", "--number", "1"]).run_actions(
        [BoundAction(show, "show", (), (command,))]
    )
    assert capsys.readouterr().out.strip() == '{"number":1}'


async def test_positional_dependency_before_request() -> None:
    def show(
        context: Annotated[None, Depends()], request: AddressSchema, /
    ) -> AddressSchema:
        return request

    with pytest.raises(FastSproutError, match="positional-only"):
        await CLI().run_actions([BoundAction(show, "show", (), (command,))])


async def test_rich_stream(capsys: pytest.CaptureFixture[str]) -> None:
    await CLI(args=["--output", "rich", "shop", "events"]).run_actions(commands)
    text = capsys.readouterr().out
    assert text.count("Number") == 2
    assert text.index("2") < text.index("3")


async def test_rich_uses_serialized_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class LabelSchema(BaseSchema):
        title: str
        secret: str = PydanticField(exclude=True)

    def label() -> LabelSchema:
        return LabelSchema(title="[bold]Offer[/bold]", secret="hidden")

    await CLI(args=["--output", "rich", "label"]).run_actions(
        [BoundAction(label, "label", (), (command,))]
    )
    text = capsys.readouterr().out
    assert "[bold]Offer[/bold]" in text
    assert "hidden" not in text and "secret" not in text


async def test_rich_list(capsys: pytest.CaptureFixture[str]) -> None:
    def addresses() -> list[AddressSchema]:
        return [AddressSchema(number=2), AddressSchema(number=3)]

    await CLI(args=["--output", "rich", "addresses"]).run_actions(
        [BoundAction(addresses, "addresses", (), (command,))]
    )
    text = capsys.readouterr().out
    assert text.count("Number") == 1
    assert text.index("2") < text.index("3")


@pytest.mark.parametrize(
    ("tty", "args", "rich"),
    [
        (True, [], True),
        (False, [], False),
        (True, ["--output", "json"], False),
        (False, ["--output", "rich"], True),
    ],
)
async def test_list_output(
    tty: bool,
    args: list[str],
    rich: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys.stdout, "isatty", lambda: tty)

    def results() -> list[dict[str, int]]:
        return [{"item_id": 1}, {"item_id": 2, "stock": 14}]

    await CLI(args=[*args, "results"]).run_actions(
        [BoundAction(results, "results", (), (command,))]
    )
    text = capsys.readouterr().out
    if rich:
        assert text.count("Item Id") == 1 and text.count("Stock") == 1
        assert "14" in text
    else:
        assert text.strip() == '[{"item_id":1},{"item_id":2,"stock":14}]'


async def test_empty_list(capsys: pytest.CaptureFixture[str]) -> None:
    await CLI(args=["--output", "rich", "empty"]).run_actions(
        [BoundAction(lambda: [], "empty", (), (command,))]
    )
    assert capsys.readouterr().out.strip() == "[]"


async def test_invalid_output() -> None:
    with pytest.raises(CLIUsageError, match="--output"):
        await CLI(args=["--output", "xml", "shop", "events"]).run_actions(
            commands
        )
