"""Document nested service contracts without instantiating services."""

import sys
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module

from .conftest import load_installed_module


@pytest.fixture
def nested_services(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in ("nested_doc_services", "nested_doc_root"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    (tmp_path / "nested_doc_services.py").write_text(
        "from __future__ import annotations\n"
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class PriceSchema(BaseSchema):\n    amount: int\n"
        "class ExtraSchema(BaseSchema):\n    value: str\n"
        "class HiddenSchema(BaseSchema):\n    value: int\n"
        "class FieldSchema(BaseSchema):\n    value: int\n"
        "class PropertySchema(BaseSchema):\n    value: int\n"
        "class FacadeSchema(BaseSchema):\n    value: int\n"
        "@rest\nclass HiddenService:\n"
        "    @rest.query\n    async def hidden(self) -> HiddenSchema: ...\n"
        "@rest\nclass ItemsService:\n"
        "    def __init__(self): raise AssertionError('must not instantiate')\n"
        "    @rest.query\n    async def price(self) -> PriceSchema:\n"
        "        raise AssertionError('must not execute')\n"
        "@rest\nclass ExtraService:\n"
        "    @rest.query\n    async def label(self) -> ExtraSchema: ...\n"
        "class BaseOrdersService:\n"
        "    items: ItemsService\n"
        "    field: FieldSchema\n"
        "@rest\nclass OrdersService(BaseOrdersService):\n"
        "    _hidden: HiddenService\n"
        "    _secret: HiddenSchema\n"
        "    unknown: MissingType\n"
        "    @property\n    def description(self) -> PropertySchema:\n"
        "        raise AssertionError('must not evaluate')\n"
        "    @property\n    def again(self) -> OrdersService: ...\n"
        "    @property\n    def extra(self: HiddenService) -> ExtraService | None:\n"
        "        raise AssertionError('must not evaluate')\n"
    )
    return tmp_path


def test_facade_documents_nested_service_types_and_schemas(
    nested_services: Path, installed_modules: Path
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nfrom nested_doc_services import OrdersService, FacadeSchema\n"
        + "Public.__annotations__ = {'orders': OrdersService, 'data': FacadeSchema}\n"
    )
    module = load_installed_module("example_a")
    api = Rest()
    api.include(module.module)

    # when
    reference = documentation(Boot(api))
    without_services = documentation(Boot(api), services=False)

    # then
    assert "::: nested_doc_services.OrdersService\n" in reference
    assert "::: nested_doc_services.ItemsService\n" in reference
    assert "::: nested_doc_services.ExtraService\n" in reference
    assert "::: nested_doc_services.PriceSchema\n" in reference
    assert "::: nested_doc_services.ExtraSchema\n" in reference
    assert "::: nested_doc_services.FieldSchema\n" in reference
    assert "::: nested_doc_services.PropertySchema\n" in reference
    assert "::: nested_doc_services.FacadeSchema\n" in reference
    assert "::: nested_doc_services.HiddenService\n" not in reference
    assert "::: nested_doc_services.HiddenSchema\n" not in reference
    assert "::: nested_doc_services.OrdersService\n" not in without_services
    assert "::: nested_doc_services.ItemsService\n" not in without_services
    assert "::: nested_doc_services.ExtraService\n" not in without_services
    assert "::: nested_doc_services.PriceSchema\n" in without_services
    assert "::: nested_doc_services.ExtraSchema\n" in without_services
    assert "::: nested_doc_services.FieldSchema\n" in without_services
    assert "::: nested_doc_services.PropertySchema\n" in without_services
    assert "::: nested_doc_services.FacadeSchema\n" in without_services
    assert module.events == []


def test_namespace_documents_nested_services_once(
    nested_services: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (nested_services / "nested_doc_root.py").write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from nested_doc_services import OrdersService\n"
        "@rest\nclass CatalogService:\n    orders: OrdersService\n"
        "@rest\nclass OtherService:\n    orders: OrdersService\n"
    )
    monkeypatch.syspath_prepend(str(nested_services))
    api = Rest()
    api.include(Module.from_namespace("nested_doc_root"))

    # when
    reference = documentation(Boot(api))
    without_services = documentation(Boot(api), services=False)

    # then
    assert reference.count("::: nested_doc_services.OrdersService\n") == 1
    assert reference.count("::: nested_doc_services.ItemsService\n") == 1
    assert "::: nested_doc_services.PriceSchema\n" in reference
    assert "::: nested_doc_services.FieldSchema\n" in reference
    assert "::: nested_doc_services.PropertySchema\n" in reference
    assert "::: nested_doc_services.HiddenSchema\n" not in reference
    assert "::: nested_doc_services.ItemsService\n" not in without_services
    assert "::: nested_doc_services.PriceSchema\n" in without_services
