"""Generate client code without executing the selected application."""

from pathlib import Path
from runpy import run_path
from unittest.mock import patch

import pytest
from pytest import MonkeyPatch
from typer.testing import CliRunner

from fastsprout.boot import Boot
from fastsprout.boot.cli import boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.grpc import GRPC, generate_schemas, grpc
from fastsprout.interfaces.grpc.implementation.schema import Contract
from fastsprout.modular import Module


class ResultSchema(BaseSchema):
    value: int


@grpc
async def read() -> ResultSchema:
    return ResultSchema(value=1)


modes = {
    "api": Boot(Network(GRPC()), modules=(Module.from_namespace(__name__),)),
    "other": Boot(),
}


def test_command(tmp_path: Path) -> None:
    runner = CliRunner()
    command = [
        "boot",
        "generate",
        "grpc",
        "--application",
        f"{__name__}:modes",
        "--output",
        str(tmp_path),
        "--mode",
    ]
    result = runner.invoke(boot, [*command, "api"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "test_grpc_v0.proto").exists()
    assert runner.invoke(boot, [*command, "api", "--check"]).exit_code == 0
    invalid = runner.invoke(boot, [*command, "other"])
    assert invalid.exit_code == 2
    assert "one gRPC listener" in invalid.output


def test_missing_application(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv("FASTSPROUT_BOOT_APPLICATION", raising=False)
    result = CliRunner().invoke(boot, ["boot", "generate", "grpc"])
    assert result.exit_code == 2
    assert "application" in result.output.lower()


def test_import_proto(tmp_path: Path) -> None:
    proto = tmp_path / "book.proto"
    (tmp_path / "author.proto").write_text(
        'syntax="proto3"; message Author { string name=1; }'
    )
    proto.write_text("""syntax="proto3";
    import "author.proto";
    enum State { NEW=0; USED=1; }
    message Book {
        enum Kind { PAPER=0; AUDIO=1; }
        message EmptySchema {}
        bytes cover=8;
        double price=9;
        bool available=10;
        int32 id=7;
        optional string title=2;
        repeated string tags=3;
        State state=4;
        map<string, uint64> sales=5;
        Author author=6;
    }""")
    output = tmp_path / "book_schemas.py"
    command = [
        "boot",
        "generate",
        "schema",
        str(proto),
        "--output",
        str(output),
    ]
    runner = CliRunner()
    result = runner.invoke(boot, command)
    assert result.exit_code == 0, result.output
    model = run_path(str(output))["BookSchema"]
    assert issubclass(model, BaseSchema)
    book = model.model_validate({"author": {"name": "Ada"}})
    assert book.model_dump()["title"] is None
    assert book.model_dump()["id"] == 0
    contract = Contract("books")
    assert contract.message(model) == "Book"
    assert "int32 id = 7;" in contract.source()
    assert "map<string, uint64> sales = 5;" in contract.source()
    assert "enum State" in contract.source()
    assert runner.invoke(boot, command).exit_code != 0


def test_oneof_is_not_flattened(tmp_path: Path) -> None:
    source = tmp_path / "choice.proto"
    source.write_text(
        'syntax="proto3"; message Choice { oneof pick { string a=1; int32 b=2; } }'
    )
    output = tmp_path / "choice.py"
    result = CliRunner().invoke(
        boot,
        ["boot", "generate", "schema", str(source), "--output", str(output)],
    )
    assert result.exit_code != 0
    assert "oneof" in result.output
    assert not output.exists()


@pytest.mark.parametrize(
    ("declaration", "reason"),
    [
        ('syntax="proto2"; message Book {}', "proto3"),
        ('syntax="proto3"; message class {}', "Invalid Python name"),
        ('syntax="proto3"; message A {} message ASchema {}', "Ambiguous"),
        ('syntax="proto3"; message A { int32 model_dump=1; }', "shadows"),
        (
            'syntax="proto3"; enum E { option allow_alias=true; A=0; B=0; }',
            "aliases",
        ),
    ],
)
def test_bad_protobuf_names(
    tmp_path: Path, declaration: str, reason: str
) -> None:
    source = tmp_path / "invalid.proto"
    source.write_text(declaration)
    with pytest.raises(FastSproutError, match=reason):
        generate_schemas(source)


def test_missing_compiler(tmp_path: Path) -> None:
    source = tmp_path / "missing.proto"
    source.touch()
    with patch(
        "fastsprout.boot.generation.grpc_interface.generate_schemas",
        side_effect=ModuleNotFoundError,
    ):
        result = CliRunner().invoke(
            boot, ["boot", "generate", "schema", str(source)]
        )
    assert "fastsprout[grpc]" in result.output
