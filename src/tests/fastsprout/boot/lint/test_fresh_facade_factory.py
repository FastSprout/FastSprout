"""Detect properties that create services through a plain factory."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("factory", "reported"),
    [
        ("def make(): return PricingService()\n", True),
        (
            "def make():\n    result = PricingService()\n    return result\n",
            True,
        ),
        ("@cache\ndef make(): return PricingService()\n", False),
        ("def make(): return shared\n", False),
        ("async def make(): return PricingService()\n", False),
        ("def make(): return make()\n", False),
        (
            "def make():\n    if condition: return PricingService()\n    return shared\n",
            False,
        ),
        (
            "def make(): return PricingService() if condition else shared\n",
            False,
        ),
        ("def make(): return PricingService() if True else shared\n", True),
        ("def make(): return (service := PricingService())\n", True),
        (
            "def make():\n    service = PricingService()\n    return service if condition else service\n",
            True,
        ),
        ("def make(): pass\n", False),
        ("def make():\n    yield None\n    return PricingService()\n", False),
        (
            "class Builder:\n    def make(self): return PricingService()\nmake = Builder().make\n",
            False,
        ),
    ],
)
def test_fresh_service_from_factory(
    package: Path, factory: str, reported: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from functools import cache\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "shared = PricingService()\n" + factory + "class Catalog:\n"
        "    @property\n"
        "    def pricing(self): return make()\n"
        "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")

    # then
    assert [symbol for symbol, _ in messages] == (
        ["fresh-facade-service"] if reported else []
    )


@pytest.mark.parametrize(
    ("method", "receiver", "reported"),
    [
        (
            "@staticmethod\n    def make(): return PricingService()",
            "PricingFactory",
            True,
        ),
        (
            "@classmethod\n    def make(cls): return PricingService()",
            "PricingFactory",
            True,
        ),
        (
            "@staticmethod\n    @cache\n    def make(): return PricingService()",
            "PricingFactory",
            False,
        ),
        (
            "@staticmethod\n    def make(): return PricingService()",
            "factory",
            False,
        ),
        (
            "@classmethod\n    def make(cls): return PricingService()",
            "factory",
            False,
        ),
    ],
)
def test_fresh_service_from_factory_method(
    package: Path, method: str, receiver: str, reported: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from functools import cache\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "class PricingFactory:\n"
        f"    {method}\n"
        "factory = PricingFactory()\n"
        "class Catalog:\n"
        "    @property\n"
        f"    def pricing(self): return {receiver}.make()\n"
        "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")

    # then
    assert [symbol for symbol, _ in messages] == (
        ["fresh-facade-service"] if reported else []
    )


@pytest.mark.parametrize(
    ("body", "reported"),
    [
        ("@property\n    def read(self): return Read()", True),
        ("@cached_property\n    def read(self): return Read()", True),
        ("@property\n    def read(self): return make()", True),
        ("@property\n    def read(self): return self._read", False),
        ("@property\n    def read(self): return Singleton()", False),
        ("@property\n    def read(self): return object()", False),
    ],
)
def test_fresh_action_in_structural_facade_property(
    package: Path, body: str, reported: bool
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from functools import cached_property\n"
        "from fastsprout.actions import Action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Singleton(Read):\n"
        "    def __new__(cls): return shared\n"
        "def make(): return Read()\n"
        "class Catalog:\n"
        f"    {body}\n"
        "Module(Catalog)\n"
    )
    messages = lint(source, "--disable=all", "--enable=fresh-facade-service")
    assert [symbol for symbol, _ in messages] == (
        ["fresh-facade-service"] if reported else []
    )
