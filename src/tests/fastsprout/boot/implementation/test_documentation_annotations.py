"""Document annotations without executing application code."""

import sys
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_annotations import (
    resolve_annotation,
)
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade
from fastsprout.modular.implementation.namespace import facade_members

from .conftest import load_installed_module


def test_annotation_resolution_does_not_read_custom_class_hooks() -> None:
    # given
    class Guarded:
        def __getattribute__(self, name: str) -> object:
            if name == "__class__":
                raise AssertionError("class hook executed")
            return super().__getattribute__(name)

    # when
    result = resolve_annotation("guarded", {"guarded": Guarded()})

    # then
    assert result == "guarded"


def test_facade_discovery_retains_unresolved_runtime_annotations() -> None:
    # given
    class Public(Facade): ...

    Public.__annotations__["unknown"] = "NotInstalled"

    # when
    members = facade_members({Public})

    # then
    assert id(Public) in members


def test_documentation_does_not_evaluate_forward_annotations(
    installed_modules: Path,
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nfrom typing import Annotated, Callable, List, Literal, Protocol\n"
        + "from fastsprout.core import BaseSchema\n"
        + "class RequestSchema(BaseSchema):\n    value: str\n"
        + "class ResultSchema(BaseSchema):\n    value: str\n"
        + "class AliasSchema(BaseSchema):\n    value: str\n"
        + "class QuotedSchema(BaseSchema):\n    value: str\n"
        + "class AttributeSchema(BaseSchema):\n    value: str\n"
        + "class CallableInputSchema(BaseSchema):\n    value: str\n"
        + "class CallableResultSchema(BaseSchema):\n    value: str\n"
        + "class HiddenSchema(BaseSchema):\n    value: str\n"
        + "class GuardedMeta(type):\n"
        + "    def __getattribute__(cls, name):\n"
        + "        if name == 'schema': raise AssertionError('attribute hook executed')\n"
        + "        return super().__getattribute__(name)\n"
        + "class Container(metaclass=GuardedMeta):\n    schema = AttributeSchema\n"
        + "import example_a as current\n"
        + "RequestAlias = List['AliasSchema']\n"
        + "RecursiveAlias = List['RecursiveAlias']\n"
        + "CallableAlias = Callable[['CallableInputSchema'], CallableResultSchema]\n"
        + "class DangerousType:\n"
        + "    @classmethod\n"
        + "    def __class_getitem__(cls, item):\n"
        + "        raise AssertionError('type expression executed')\n"
        + "def dangerous(): raise AssertionError('annotation executed')\n"
        + "class Pricingable(Protocol):\n"
        + "    async def price(self, request: 'DangerousType[RequestSchema]', "
        + "extra: 'dangerous()', alias: 'RequestAlias', recursive: 'RecursiveAlias', "
        + "callback: 'CallableAlias', "
        + "attribute: 'current.AttributeSchema', guarded: 'Container.schema', "
        + "annotation: 'Annotated[ResultSchema, dangerous()]', "
        + "hidden: 'Literal[\"HiddenSchema\"]') -> "
        + "'Callable[[RequestSchema], ResultSchema]': ...\n"
        + "Public.__annotations__ = {'pricing': 'Pricingable', 'unknown': 'dangerous()', "
        + "'quoted': '\"QuotedSchema\"', 'bad': '\"not valid!\"', "
        + "'broken': '[', 'unknown_attr': 'missing.name'}\n"
    )
    module = load_installed_module("example_a")
    api = Rest()
    api.include(module.module)

    # when
    reference = documentation(Boot(api))

    # then
    assert "::: example_a.Pricingable\n" in reference
    assert "::: example_a.RequestSchema\n" in reference
    assert "::: example_a.ResultSchema\n" in reference
    assert "::: example_a.AliasSchema\n" in reference
    assert "::: example_a.QuotedSchema\n" in reference
    assert "::: example_a.AttributeSchema\n" in reference
    assert "::: example_a.CallableResultSchema\n" in reference
    assert "::: example_a.CallableInputSchema\n" in reference
    assert "::: example_a.HiddenSchema\n" not in reference
    assert module.events == []


def test_documentation_resolves_class_local_forward_types(
    installed_modules: Path,
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nfrom typing import Protocol\n"
        + "class LocalFacade(Facade):\n"
        + "    class Pricingable(Protocol):\n"
        + "        async def price(self) -> int: ...\n"
        + "    pricing: 'Pricingable'\n"
        + "module = Module(LocalFacade)\n"
    )
    module = load_installed_module("example_a")
    api = Rest()
    api.include(module.module)

    # when
    reference = documentation(Boot(api))

    # then
    assert "::: example_a.LocalFacade.Pricingable\n" in reference
    assert module.events == []


@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
def test_documentation_does_not_evaluate_native_deferred_annotations(
    installed_modules: Path,
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nfrom typing import Protocol\n"
        + "from fastsprout.core import BaseSchema\n"
        + "class RequestSchema(BaseSchema):\n    value: str\n"
        + "class ResultSchema(BaseSchema):\n    value: str\n"
        + "class DangerousType:\n"
        + "    @classmethod\n"
        + "    def __class_getitem__(cls, item):\n"
        + "        raise AssertionError('type expression executed')\n"
        + "class Pricingable(Protocol):\n"
        + "    async def price(self, request: DangerousType[RequestSchema]) -> ResultSchema: ...\n"
        + "Public.__annotations__ = {'pricing': 'Pricingable'}\n"
    )
    module = load_installed_module("example_a")
    api = Rest()
    api.include(module.module)

    # when
    reference = documentation(Boot(api))

    # then
    assert "::: example_a.RequestSchema\n" in reference
    assert "::: example_a.ResultSchema\n" in reference
    assert module.events == []


@pytest.mark.parametrize("services", [True, False])
def test_public_schema_aliases_are_not_repeated_as_internal_paths(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    services: bool,
) -> None:
    # given
    monkeypatch.delitem(sys.modules, "example_contracts", raising=False)
    (installed_modules / "example_contracts.py").write_text(
        "from fastsprout.core import BaseSchema\n"
        "class ResultSchema(BaseSchema):\n    value: str\n"
        "class RequestSchema(BaseSchema):\n    value: str\n"
        "class ExtraSchema(BaseSchema):\n    value: str\n"
    )
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nfrom example_contracts import ResultSchema, RequestSchema, ExtraSchema\n"
        + "from fastsprout.interfaces.rest import rest\n"
        + "Result = ResultSchema\n"
        + "OtherResult = ResultSchema\n"
        + "__all__ = ['Public', 'Result', 'OtherResult', 'PricesService']\n"
        + "@rest.query\n"
        + "async def lookup(request: RequestSchema) -> ResultSchema:\n"
        + "    raise AssertionError('action must not run')\n"
        + "@rest\nclass PricesService:\n"
        + "    @rest.query\n"
        + "    async def price(self) -> ExtraSchema:\n"
        + "        raise AssertionError('service must not run')\n"
    )
    selected = load_installed_module("example_a")
    api = Rest()
    api.include(selected.module)

    # when
    reference = documentation(Boot(api), services=services)

    # then
    assert "::: example_a.Result\n" in reference
    assert "::: example_a.OtherResult\n" in reference
    assert "::: example_contracts.ResultSchema\n" not in reference
    assert "::: example_contracts.RequestSchema\n" in reference
    assert "::: example_contracts.ExtraSchema\n" in reference
    assert ("::: example_a.PricesService\n" in reference) is services
    assert selected.events == []
