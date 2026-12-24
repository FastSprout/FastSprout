"""Check calls to services supplied by dependency fields."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("prices: PricesService = Depends()", True),
        ('prices: "PricesService" = Depends()', True),
        ("prices: PricesService = Depends(dependency=PricesService)", True),
        ("prices = Depends(PricesService)", True),
        ("prices: PricesService = Depends(None)", True),
        ("prices: PricesService = Depends(factory)", False),
        ('prices: "PricesService" = Depends(factory)', False),
        ('prices: "SafeService" = Depends(PricesService)', True),
        ('prices: "MissingService" = Depends()', False),
        ('prices: "PricesService | None" = Depends()', False),
        ("prices: PricesService = Depends(SafeService)", False),
        ("prices: PricesService", False),
        ("prices = Depends()", False),
        ("prices = Depends(None)", False),
        (
            "prices: PricesService = Depends(); prices = Depends(SafeService)",
            False,
        ),
    ],
)
def test_dependency_field_service_is_inferred(
    package: Path, field: str, expected: bool
) -> None:
    # given
    source = package / "dependency_field.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "@rest\n"
        "class SafeService:\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return 1\n"
        "def factory(): return SafeService()\n"
        "@rest\n"
        "class OrdersService:\n"
        f"    {field}\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.prices.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == (
        [("sync-action-async-dependency", 18)] if expected else []
    )


def test_inherited_nested_dependency_fields(package: Path) -> None:
    # given
    source = package / "nested_fields.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "class Base:\n"
        "    prices: PricesService = Depends()\n"
        "class ShippingService(Base): pass\n"
        "@rest\n"
        "class OrdersService:\n"
        "    shipping: ShippingService = Depends()\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.shipping.prices.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == [("sync-action-async-dependency", 16)]


def test_forward_reference_to_later_service(package: Path) -> None:
    # given
    source = package / "forward_reference.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class OrdersService:\n"
        '    prices: "PricesService" = Depends()\n'
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.prices.inner()\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == [("sync-action-async-dependency", 8)]
