"""Generate service packages and modules from published contracts."""

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot
from fastsprout.boot.scaffold import generate_module
from fastsprout.boot.scaffold.generator import generate_service
from fastsprout.core import FastSproutError

CONTRACT = """syntax = "proto3";
package warehouse.v1;
message StockRequest { int32 id = 7; }
message Stock { int32 amount = 3; }
service Inventory {
  rpc GetStock(StockRequest) returns (Stock);
  rpc WatchStock(StockRequest) returns (stream Stock);
}
"""


def test_import_service(tmp_path: Path) -> None:
    source = tmp_path / "stock.proto"
    source.write_text(CONTRACT)
    target = tmp_path / "stock"
    runner = CliRunner()
    command = [
        "boot",
        "generate",
        "service",
        str(source),
        "--output",
        str(target),
    ]
    result = runner.invoke(boot, command)
    assert result.exit_code == 0, result.output
    service = target / "actions/service.py"
    assert "@all_in" in service.read_text()
    assert not (target / "pyproject.toml").exists()
    service.write_text("# existing implementation")
    assert runner.invoke(boot, command).exit_code != 0
    assert service.read_text() == "# existing implementation"


def test_openapi_service(tmp_path: Path) -> None:
    source = tmp_path / "openapi.json"
    source.write_text(
        '{"openapi":"3.1.0","paths":{"/cache":{"delete":{"responses":{"204":{}}}}}}'
    )
    target = tmp_path / "cache"
    generate_service(source, target)
    assert "class CacheService:" in (target / "actions/service.py").read_text()


def test_proto_module(tmp_path: Path) -> None:
    source = tmp_path / "inventory.proto"
    source.write_text(CONTRACT)
    target = tmp_path / "warehouse"
    result = CliRunner().invoke(
        boot,
        [
            "boot",
            "new",
            "warehouse",
            "--proto",
            str(source),
            "--destination",
            str(target),
            "--no-git",
            "--no-lock",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "fastsprout[grpc]" in (target / "pyproject.toml").read_text()
    assert "Network(GRPC())" in (target / "src/warehouse/boot.py").read_text()
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q"], cwd=target, check=True
    )


@pytest.mark.parametrize(
    ("declaration", "reason"),
    [
        ("", "No RPC methods"),
        (
            "service Books {rpc Read(stream Item) returns (Item);}",
            "Client streaming",
        ),
        (
            "service Books {rpc Read(Item) returns (Item);rpc read(Item) returns (Item);}",
            "duplicate RPC",
        ),
        (
            "service Books {rpc Read(Item) returns (Item);} service BooksService {rpc Save(Item) returns (Item);}",
            "Duplicate service",
        ),
    ],
)
def test_bad_service(tmp_path: Path, declaration: str, reason: str) -> None:
    source = tmp_path / "inventory.proto"
    source.write_text('syntax="proto3"; message Item {} ' + declaration)
    with pytest.raises(FastSproutError, match=reason):
        generate_service(source, tmp_path / "stock")
    assert not (tmp_path / "stock").exists()


def test_bad_options(tmp_path: Path) -> None:
    source = tmp_path / "inventory.proto"
    target = tmp_path / "stock"
    source.write_text(CONTRACT)
    with pytest.raises(FastSproutError, match="own boot mode"):
        generate_module("stock", target, proto=source, standalone=True)
    with pytest.raises(FastSproutError, match="either"):
        generate_module("stock", target, proto=source, openapi=source)
    with pytest.raises(FastSproutError, match="Expected"):
        generate_service(tmp_path / "data.yaml", target)
    with (
        patch(
            "fastsprout.boot.scaffold.protobuf.grpc_interface.generate_service",
            side_effect=ModuleNotFoundError,
        ),
        pytest.raises(FastSproutError, match="Install"),
    ):
        generate_service(source, target)
    assert not target.exists()
