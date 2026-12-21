"""Detect service annotations that cannot be resolved during activation."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("future", "annotation"),
    [
        ("from __future__ import annotations\n", "PricesService"),
        ("", '"PricesService"'),
    ],
)
def test_local_service_annotation_is_reported(
    package: Path, future: str, annotation: str
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        future + "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "def make_catalog():\n"
        "    @rest\n"
        "    class PricesService: pass\n"
        "    class Catalog(Facade):\n"
        f"        prices: {annotation}\n"
        "    return Catalog\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=local-facade-service")

    # then
    assert messages == [("local-facade-service", 7 + bool(future))]


def test_module_level_and_existing_facade_fields_are_allowed(
    package: Path,
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from __future__ import annotations\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "@rest\n"
        "class GlobalService: pass\n"
        "def make_catalog():\n"
        "    @rest\n"
        "    class LocalService: pass\n"
        "    class Catalog(Facade):\n"
        "        global_service: GlobalService\n"
        "        local_service: LocalService = LocalService()\n"
        "    return Catalog\n"
        "def make_another_catalog():\n"
        "    @rest\n"
        "    class LocalService: pass\n"
        "    class Catalog(Facade):\n"
        "        local_service: LocalService\n"
        "        def __init__(self):\n"
        "            self.local_service = LocalService()\n"
        "    return Catalog\n"
        "def make_typing_catalog():\n"
        "    class LocalData: pass\n"
        "    class Catalog(Facade):\n"
        "        data: LocalData\n"
        "        tags: list[str]\n"
        "    return Catalog\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=local-facade-service")

    # then
    assert not messages


@pytest.mark.parametrize("decorator", ["property", "cached_property"])
def test_structural_facade_cannot_construct_a_service_in_a_property(
    package: Path,
    decorator: str,
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from functools import cached_property\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Catalog:\n"
        f"    @{decorator}\n"
        "    def pricing(self) -> PricingService:\n"
        "        return PricingService()\n"
        "async def main():\n"
        "    async with Module(Catalog): pass\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")

    # then
    assert messages == [("fresh-facade-service", 8)]


def test_fresh_service_returned_through_local_aliases(package: Path) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "shared = PricingService()\n"
        "class Catalog:\n"
        "    @property\n"
        "    def pricing(self):\n"
        "        service = PricingService()\n"
        "        alias = service\n"
        "        return alias\n"
        "class Stored:\n"
        "    @property\n"
        "    def pricing(self): return shared\n"
        "class Reassigned:\n"
        "    @property\n"
        "    def pricing(self):\n"
        "        service = PricingService()\n"
        "        service = self._pricing\n"
        "        return service\n"
        "class Cycle:\n"
        "    @property\n"
        "    def pricing(self):\n"
        "        first = second\n"
        "        second = first\n"
        "        return first\n"
        "Module(Catalog)\n"
        "Module(Stored)\n"
        "Module(Reassigned)\n"
        "Module(Cycle)\n"
    )

    assert lint(source, "--disable=all", "--enable=fresh-facade-service") == [
        ("fresh-facade-service", 8)
    ]


def test_fresh_service_returned_from_conditional_expression(
    package: Path,
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Catalog:\n"
        "    @property\n"
        "    def first(self):\n"
        "        return PricingService() if self.enabled else self._pricing\n"
        "    @property\n"
        "    def second(self):\n"
        "        value = self._pricing if self.enabled else (service := PricingService())\n"
        "        return value\n"
        "    @property\n"
        "    def stored(self):\n"
        "        return self._pricing if self.enabled else self._fallback\n"
        "    @property\n"
        "    def unreachable(self):\n"
        "        return PricingService() if False else self._pricing\n"
        "    @property\n"
        "    def always(self):\n"
        "        return self._pricing if False else PricingService()\n"
        "    @property\n"
        "    def cycle(self):\n"
        "        first = second if self.enabled else first\n"
        "        second = first\n"
        "        return first\n"
        "Module(Catalog)\n"
    )

    assert lint(source, "--disable=all", "--enable=fresh-facade-service") == [
        ("fresh-facade-service", 7),
        ("fresh-facade-service", 10),
        ("fresh-facade-service", 20),
    ]


def test_fresh_service_rule_respects_facade_and_property_boundaries(
    package: Path,
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from functools import cached_property\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module as UseModule\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Stored:\n"
        "    @property\n"
        "    def pricing(self): return self._pricing\n"
        "class Managed(Facade):\n"
        "    @property\n"
        "    def pricing(self): return PricingService()\n"
        "class Base:\n"
        "    @property\n"
        "    def pricing(self): return PricingService()\n"
        "class Overridden(Base):\n"
        "    @property\n"
        "    def pricing(self): return self._pricing\n"
        "class Cached:\n"
        "    @cached_property\n"
        "    def pricing(self): return PricingService()\n"
        "class Nested:\n"
        "    @property\n"
        "    def pricing(self):\n"
        "        def factory(): return PricingService()\n"
        "        return self._pricing\n"
        "class Data:\n"
        "    @property\n"
        "    def name(self): return str()\n"
        "UseModule(Stored)\n"
        "UseModule(Managed)\n"
        "UseModule(Overridden)\n"
        "UseModule(Base)\n"
        "UseModule(Cached)\n"
        "UseModule(Nested)\n"
        "UseModule(Data)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")

    # then
    assert messages == [
        ("fresh-facade-service", 14),
        ("fresh-facade-service", 20),
    ]


def test_imported_structural_facade_is_reported_at_module_declaration(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package))
    (package / "foreign_catalog.py").write_text(
        "from fastsprout.actions import action\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Catalog:\n"
        "    @property\n"
        "    def pricing(self): return PricingService()\n"
    )
    source = package / "catalog_module.py"
    source.write_text(
        "from fastsprout.modular import Module\n"
        "from foreign_catalog import Catalog\n"
        "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")

    # then
    assert messages == [("fresh-facade-service", 3)]
