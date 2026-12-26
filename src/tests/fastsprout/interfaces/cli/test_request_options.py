"""CLI request validation at the Typer and Pydantic boundary."""

from collections.abc import Mapping

import pytest

from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.cli import Cli
from fastsprout.interfaces.cli.declaration import CliUsageError, command
from fastsprout.interfaces.common import BoundAction


class AddressSchema(BaseSchema):
    number: int


class RequestSchema(BaseSchema):
    value: str | int
    metadata: dict[str, str]
    records: list[dict[str, int]] | None = None
    labels: Mapping[str, int] | None = None
    address: AddressSchema | None = AddressSchema(number=1)


def echo(request: RequestSchema) -> RequestSchema:
    return request


commands = (
    BoundAction(echo, "echo", (), (command,)),
    BoundAction(lambda: AddressSchema(number=3), "other", (), (command,)),
)


@pytest.mark.parametrize("args", [[], ["other"]])
async def test_union_does_not_block_other_commands(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    await Cli(args=args).run_actions(commands)
    assert ("3" if args else "echo") in capsys.readouterr().out


@pytest.mark.parametrize(
    ("raw", "expected"), [("12", 12), ('"12"', "12"), ("blue", "blue")]
)
async def test_union_and_mapping(
    raw: str, expected: str | int, capsys: pytest.CaptureFixture[str]
) -> None:
    await Cli(
        args=[
            "echo",
            "--value",
            raw,
            "--metadata",
            '{"key":"value"}',
            "--labels",
            '{"a":2}',
            "--records",
            '[{"b":3}]',
        ]
    ).run_actions(commands)
    result = RequestSchema.model_validate_json(capsys.readouterr().out)
    assert result.value == expected
    assert result.metadata == {"key": "value"}
    assert result.labels == {"a": 2}
    assert result.records == [{"b": 3}]
    assert result.address == AddressSchema(number=1)


@pytest.mark.parametrize("explicit", [True, False])
async def test_explicit_null_clears_default(explicit: bool) -> None:
    received: list[RequestSchema] = []

    def record(request: RequestSchema) -> None:
        received.append(request)

    extra = ["--address", "null"] if explicit else []
    await Cli(
        args=["record", "--value", "1", "--metadata", "{}", *extra]
    ).run_actions([BoundAction(record, "record", (), (command,))])
    (request,) = received
    assert ("address" in request.model_fields_set) is explicit
    assert request.address == (None if explicit else AddressSchema(number=1))


@pytest.mark.parametrize("raw", ["null", "not-json", '{"key":42}'])
async def test_mapping_validation(raw: str) -> None:
    with pytest.raises(CliUsageError, match="--metadata"):
        await Cli(args=["echo", "--value", "1", "--metadata", raw]).run_actions(
            commands
        )


@pytest.mark.parametrize("reverse", [False, True])
async def test_boolean_collision(reverse: bool) -> None:
    class ConflictSchema(BaseSchema):
        notify: bool = True
        no_notify: bool = False

    class ReverseSchema(BaseSchema):
        no_notify: bool = False
        notify: bool | None = None

    def send(request: ConflictSchema) -> None:
        pytest.fail("Ambiguous flags must not reach the action")

    def resend(request: ReverseSchema) -> None:
        pytest.fail("Ambiguous flags must not reach the action")

    with pytest.raises(FastSproutError, match="--no-notify") as caught:
        await Cli(args=["send", "--no-notify"]).run_actions(
            [BoundAction(resend if reverse else send, "send", (), (command,))]
        )
    assert "no_notify" in str(caught.value) and "notify" in str(caught.value)
