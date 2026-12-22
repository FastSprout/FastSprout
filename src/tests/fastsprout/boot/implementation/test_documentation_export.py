"""Document public facade contracts without starting modules."""

import sys
from pathlib import Path
from typing import Protocol

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class Inline(Facade): ...


class TestDocumentationExport:
    def test_selected_facades_and_dependencies_include_public_exports(
        self, installed_modules: Path
    ) -> None:
        # given
        first_source = installed_modules / "example_a.py"
        first_source.write_text(
            first_source.read_text()
            + "\nfrom typing import Protocol\n"
            + "class Pricingable(Protocol):\n"
            + "    async def calculate(self, quantity: int) -> str: ...\n"
            + "Public.__annotations__ = {'pricing': Pricingable}\n"
            + "TAGS = ['one']\n"
            + "__all__ = ['Public', 'Pricingable', 'TAGS']\n"
        )
        first = load_installed_module("example_a")
        second = load_installed_module("example_b")
        api = Rest()
        api.include(second.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        assert reference.index("## example-a") < reference.index("## example-b")
        assert "::: example_a.Public" in reference
        assert "::: example_a.Pricingable" in reference
        assert "::: example_a.TAGS" in reference
        assert "::: example_b.Public" in reference
        assert "show_if_no_docstring: true" in reference
        assert "show_signature_annotations: true" in reference
        assert "::: example_a.Pricingable" not in without_services
        assert "::: example_a.Public" in without_services
        assert "::: example_a.TAGS" in without_services
        assert first.events == second.events == []

    def test_reexported_facade_uses_the_installed_public_path(
        self, installed_modules: Path
    ) -> None:
        # given
        (installed_modules / "public_alias.py").write_text(
            "from example_a import Public as API\n__all__ = ['API']\n"
        )
        (
            installed_modules / "example_a-1.0.dist-info/entry_points.txt"
        ).write_text(
            "[fastsprout.modules]\na = public_alias:API\n"
            "[fastsprout.implementations]\na = example_a:module\n"
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        # when
        reference = documentation(Boot(api))

        # then
        assert "::: public_alias.API" in reference
        assert "::: example_a.Public" not in reference
        assert selected.events == []

    def test_inline_facade_is_documented_without_an_export_list(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.setattr(
            sys.modules[__name__], "__all__", None, raising=False
        )
        api = Rest()
        api.include(Module(Inline))

        # when
        reference = documentation(Boot(api))

        # then
        assert f"::: {Inline.__module__}.Inline" in reference

    def test_namespace_documents_actions_without_starting_them(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (tmp_path / "example_namespace.py").write_text(
            "from collections.abc import AsyncIterator\n"
            "from fastsprout.core import BaseSchema, StrEnum\n"
            "from fastsprout.interfaces.rest import rest\n"
            "class ResultSchema(BaseSchema):\n    value: int\n"
            "class Currency(StrEnum):\n    USD = 'USD'\n"
            "class PriceRequestSchema(BaseSchema):\n    quantity: int\n    currency: Currency\n"
            "class StreamSchema(BaseSchema):\n    item: str\n"
            "class SyncSchema(BaseSchema):\n    item: int\n"
            "@rest.query\nasync def greeting() -> ResultSchema:\n"
            "    raise AssertionError('action must not run')\n"
            "@rest.query\ndef sync() -> SyncSchema:\n"
            "    raise AssertionError('action must not run')\n"
            "@rest.query\nasync def stream() -> AsyncIterator[StreamSchema]:\n"
            "    raise AssertionError('stream must not run')\n"
            "    yield StreamSchema(item='unused')\n"
            "@rest\nclass PricesService:\n"
            "    @rest.query\n    async def price(self, request: PriceRequestSchema) -> ResultSchema:\n"
            "        raise AssertionError('action must not run')\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        api = Rest()
        api.include(Module.from_namespace("example_namespace"))

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        assert "::: example_namespace.greeting" in reference
        assert "::: example_namespace.PricesService" in reference
        assert "::: example_namespace.ResultSchema" in reference
        assert "::: example_namespace.PriceRequestSchema" in reference
        assert "::: example_namespace.Currency\n" in reference
        assert "::: example_namespace.StreamSchema" in reference
        assert "::: example_namespace.SyncSchema" in reference
        assert reference.count("::: example_namespace.ResultSchema\n") == 1
        assert "::: example_namespace.PricesService" not in without_services
        assert "::: example_namespace.greeting" in without_services
        assert "::: example_namespace.ResultSchema" in without_services
        assert "::: example_namespace.PriceRequestSchema" in without_services
        assert "::: example_namespace.Currency\n" in without_services
        assert "::: example_namespace.StreamSchema" in without_services
        assert "::: example_namespace.SyncSchema" in without_services

    def test_service_property_and_unresolved_annotation_can_be_excluded(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom typing import Protocol\n"
            + "class Pricingable(Protocol):\n    async def price(self) -> int: ...\n"
            + "Public.__annotations__ = {'unknown': 'NotInstalled'}\n"
            + "Public.pricing = property(lambda self: None)\n"
            + "Public.pricing.fget.__annotations__ = {'return': Pricingable}\n"
            + "__all__ = ['Public']\n"
        )
        module = load_installed_module("example_a")
        api = Rest()
        api.include(module.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        assert "::: example_a.Public" in reference
        assert "::: example_a.Pricingable" in reference
        assert "::: example_a.Pricingable" not in without_services

    def test_facade_service_does_not_need_a_separate_export(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom typing import Protocol\n"
            + "from fastsprout.core import BaseSchema, StrEnum\n"
            + "from fastsprout.interfaces.rest import rest\n"
            + "class LegacySchema(BaseSchema):\n    old: int\n"
            + "class BasePricingable(Protocol):\n    async def price(self) -> 'LegacySchema | int': ...\n"
            + "class Pricingable(BasePricingable, Protocol):\n    async def price(self) -> int: ...\n"
            + "    @staticmethod\n    def request() -> 'PriceRequestSchema': ...\n"
            + "    @classmethod\n    def response(cls) -> 'PriceSchema': ...\n"
            + "class Internalable(Protocol):\n    async def secret(self) -> int: ...\n"
            + "class Nested:\n    class Stockable(Protocol):\n        async def count(self) -> int: ...\n"
            + "class CurrencySchema(BaseSchema):\n    code: str\n    next: 'CurrencySchema | None' = None\n"
            + "class HiddenSchema(BaseSchema):\n    secret: str\n"
            + "class Currency(StrEnum):\n    USD = 'USD'\n"
            + "class PriceRequestSchema(BaseSchema):\n    quantity: int\n    currency: Currency\n"
            + "class PriceSchema(BaseSchema):\n    currency: list[CurrencySchema]\n    _internal: HiddenSchema\n"
            + "@rest\nclass PricesService:\n"
            + "    @rest.query\n    async def price(self, request: PriceRequestSchema) -> PriceSchema:\n"
            + "        return PriceSchema(currency=[CurrencySchema(code='USD')])\n"
            + "Public.__annotations__ = {'pricing': Pricingable, '_internal': Internalable, 'stock': Nested.Stockable, 'prices': PricesService}\n"
            + "__all__ = ['Public']\n"
        )
        module = load_installed_module("example_a")
        api = Rest()
        api.include(module.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        assert "::: example_a.Pricingable" in reference
        assert "::: example_a.Nested.Stockable" in reference
        assert "::: example_a.PricesService" in reference
        assert "::: example_a.PriceRequestSchema" in reference
        assert "::: example_a.PriceSchema" in reference
        assert "::: example_a.CurrencySchema" in reference
        assert "::: example_a.Currency\n" in reference
        assert reference.count("::: example_a.CurrencySchema\n") == 1
        assert "::: example_a.HiddenSchema" not in reference
        assert "::: example_a.LegacySchema" not in reference
        assert "::: example_a.Internalable" not in reference
        assert "::: example_a.Pricingable" not in without_services
        assert "::: example_a.Nested.Stockable" not in without_services
        assert "::: example_a.PricesService" not in without_services
        assert "::: example_a.PriceSchema" in without_services
        assert "::: example_a.Currency\n" in without_services
        assert module.events == []

    def test_unresolved_annotation_does_not_hide_optional_service(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom typing import Protocol\n"
            + "class Pricingable(Protocol):\n    async def price(self) -> int: ...\n"
            + "class Searchable(Protocol):\n    async def search(self) -> int: ...\n"
            + "Public.__annotations__ = {'unknown': 'NotInstalled', 'pricing': 'Pricingable | None', 'searches': 'list[Searchable]', 'count': int}\n"
            + "__all__ = ['Public']\n"
        )
        module = load_installed_module("example_a")
        api = Rest()
        api.include(module.module)

        # when
        reference = documentation(Boot(api))

        # then
        assert "::: example_a.Pricingable" in reference
        assert "::: example_a.Searchable" in reference
        assert module.events == []

    def test_local_service_type_is_not_a_broken_import_reference(self) -> None:
        # given
        class LocalServiceable(Protocol): ...

        class LocalFacade(Facade):
            service: LocalServiceable

        api = Rest()
        api.include(Module(LocalFacade))

        # when
        reference = documentation(Boot(api))

        # then
        assert (
            f"::: {LocalServiceable.__module__}.{LocalServiceable.__qualname__}"
            not in reference
        )
