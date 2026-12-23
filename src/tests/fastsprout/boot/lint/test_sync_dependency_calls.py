"""Check calls that cannot resolve a service's async dependency."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("receiver", "field"),
    [
        ("self", "Depends(audit)"),
        ("service", "Depends(dependency=audit)"),
        ("self", "Middleware(audit, on_result=print)"),
    ],
)
def test_nested_sync_action_with_async_field_is_reported(
    package: Path, receiver: str, field: str
) -> None:
    # given
    source = package / "service.py"
    source.write_text(
        "from fastsprout.core import Depends, Middleware\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        f"    audit = {field}\n"
        "    @rest.query\n"
        f"    def inner({receiver}) -> int: return {receiver}.audit\n"
        "    @rest.query\n"
        f"    async def outer({receiver}) -> int: return {receiver}.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == [("sync-action-async-dependency", 10)]


def test_sync_endpoint_and_async_nested_action_are_allowed(
    package: Path,
) -> None:
    # given
    source = package / "valid_service.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    label = 1\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def sync(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return await self.inner()\n"
        "    def ordinary(self) -> int: return self.sync()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == []


def test_synchronous_dependency_and_ordinary_class_are_allowed(
    package: Path,
) -> None:
    # given
    source = package / "ordinary.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def audit(): return 1\n"
        "def replacement(): return 1\n"
        "async def async_audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    label = 1\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
        "@rest\n"
        "class ReassignedService:\n"
        "    audit = Depends(async_audit)\n"
        "    audit = Depends(replacement)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
        "class Ordinary:\n"
        "    audit = Depends(async_audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == []


def test_inherited_dependency_and_overrides(package: Path) -> None:
    # given
    source = package / "inherited.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "def sync_audit(): return 1\n"
        "@rest\n"
        "class BaseService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "@rest\n"
        "class InheritedService(BaseService):\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
        "@rest\n"
        "class OverrideService(BaseService):\n"
        "    audit = Depends(sync_audit)\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == [("sync-action-async-dependency", 13)]


def test_static_and_class_methods_are_not_instance_actions(
    package: Path,
) -> None:
    # given
    source = package / "static_service.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    @staticmethod\n"
        "    def static() -> int: return 1\n"
        "    @rest.query\n"
        "    @classmethod\n"
        "    def class_method(cls) -> int: return 1\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.static() + self.class_method()\n"
        "    @rest.query\n"
        "    @staticmethod\n"
        "    async def static_outer(service) -> int: return service.instance()\n"
        "    @rest.query\n"
        "    def instance(self) -> int: return self.audit\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == []


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("AsyncProvider()", True),
        ("AsyncProvider().provide", True),
        ("SyncProvider()", False),
        ("SyncProvider().provide", False),
        ("AsyncProvider", False),
        ("InheritedProvider()", True),
        ("OverrideProvider()", False),
        ("NotCallable()", False),
    ],
)
def test_callable_dependency_providers(
    package: Path, provider: str, expected: bool
) -> None:
    # given
    source = package / "callable_dependency.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class AsyncProvider:\n"
        "    async def __call__(self) -> int: return 1\n"
        "    async def provide(self) -> int: return 1\n"
        "class SyncProvider:\n"
        "    def __call__(self) -> int: return 1\n"
        "    def provide(self) -> int: return 1\n"
        "class InheritedProvider(AsyncProvider): pass\n"
        "class OverrideProvider(AsyncProvider):\n"
        "    def __call__(self) -> int: return 1\n"
        "class NotCallable: pass\n"
        "@rest\n"
        "class PricesService:\n"
        f"    audit = Depends({provider})\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == (
        [("sync-action-async-dependency", 19)] if expected else []
    )


def test_external_service_calls_are_reported(package: Path) -> None:
    # given
    source = package / "external_service.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.actions import action\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "class Ordinary:\n"
        "    def inner(self) -> int: return 1\n"
        "async def standalone():\n"
        "    prices = PricesService()\n"
        "    return prices.inner(), Ordinary().inner()\n"
        "@action\n"
        "async def other():\n"
        "    service = PricesService()\n"
        "    return service.inner()\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=sync-action-async-dependency"
    )

    # then
    assert messages == [
        ("sync-action-async-dependency", 14),
        ("sync-action-async-dependency", 18),
    ]
