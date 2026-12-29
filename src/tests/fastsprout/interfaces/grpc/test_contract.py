"""Protect published wire numbers and reject ambiguous RPC declarations."""

from pathlib import Path
from unittest.mock import patch

import pytest

import fastsprout.interfaces.grpc.implementation.compiler as compiler
import fastsprout.interfaces.grpc.implementation.schema as schema
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import BoundAction, all_in
from fastsprout.interfaces.common.implementation.endpoint import (
    Endpoint,
    endpoints,
)
from fastsprout.interfaces.grpc import grpc
from fastsprout.interfaces.grpc.implementation.schema import Contract, contracts
from fastsprout.modular.implementation.exposure import actions


class ItemSchema(BaseSchema):
    name: str
    price: int


async def item() -> ItemSchema:
    return ItemSchema(name="book", price=3)


def test_field_numbers() -> None:
    class ExtendedSchema(BaseSchema):
        price: int
        active: bool
        name: str

    contract = Contract("catalog.v1")
    contract.message(ItemSchema)
    contract.message(ExtendedSchema)
    assert set(contract.messages["ItemSchema"]) < set(
        contract.messages["ExtendedSchema"]
    )
    with (
        patch.object(schema, "field_number", return_value=7),
        pytest.raises(FastSproutError, match="collision"),
    ):
        Contract("catalog.v1").message(ItemSchema)


def test_reject_ambiguous_types() -> None:
    contract = Contract("catalog.v1")
    contract.message(ItemSchema)
    with pytest.raises(FastSproutError, match="Conflicting"):
        contract.message(type("ItemSchema", (BaseSchema,), {}))
    with pytest.raises(FastSproutError, match="string keys"):
        contract.field_type(dict[int, str])
    with pytest.raises(FastSproutError, match="Expected a Protobuf schema"):
        contract.field_type(str | float)


def test_method_names() -> None:
    action = BoundAction(
        item, "item", (), (), module_name="01_shop", read_module_major=lambda: 2
    )
    selected = Endpoint(action)
    assert "_01_shop.v2" in contracts((selected,))
    with pytest.raises(FastSproutError, match="Duplicate RPC"):
        contracts((selected, selected))
    with pytest.raises(FastSproutError, match="identifier"):
        contracts((Endpoint(action._replace(module_name="../shop")),))


def test_compiler_errors(tmp_path: Path) -> None:
    with pytest.raises(FastSproutError, match="No @grpc"):
        compiler.generate({}, tmp_path, check=False)
    with (
        patch.object(compiler, "which", return_value=None),
        pytest.raises(FastSproutError, match="protoc-gen"),
    ):
        compiler.client_options(tmp_path)
    source = tmp_path / "broken.proto"
    source.write_text("invalid")
    with pytest.raises(FastSproutError, match="Cannot compile"):
        compiler.compile_contract(source)


def test_imported_rpc_address_survives_python_renaming() -> None:
    @all_in
    class InventoryService:
        @grpc.method("warehouse.v1", "Inventory", "GetSKU")
        async def get_sku(self, request: ItemSchema) -> ItemSchema:
            return request

    selected = tuple(
        endpoints(tuple(actions(InventoryService())), grpc, "grpc")
    )
    generated = contracts(selected)
    assert list(generated) == ["warehouse.v1"]
    source = generated["warehouse.v1"].source()
    assert "service Inventory {" in source
    assert "rpc GetSKU(ItemSchema) returns (ItemSchema);" in source


def test_enum_compatibility(tmp_path: Path) -> None:
    # given
    previous = tmp_path / "original.proto"
    current = tmp_path / "current.proto"
    source = 'syntax="proto3"; enum Status { UNKNOWN=0; READY=1; }'
    previous.write_text(source)
    # when
    current.write_text(source.replace("READY=1;", "READY=1; DONE=2;"))
    compiler.check_contract(previous, compiler.compile_contract(current))
    # then
    for change in ("READY=2;", ""):
        current.write_text(source.replace("READY=1;", change))
        with pytest.raises(FastSproutError, match=r"Status\.READY"):
            compiler.check_contract(
                previous, compiler.compile_contract(current)
            )
