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
