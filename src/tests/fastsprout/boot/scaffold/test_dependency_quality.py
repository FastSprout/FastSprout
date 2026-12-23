"""Check generated dependency diagnostics."""

from pathlib import Path

from .conftest import ModuleCase
from .test_quality import lint


def test_generated_project_checks_fresh_facade_services(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Module\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Catalog:\n"
        "    @property\n"
        "    def pricing(self): return PricingService()\n"
        "Module(Catalog)\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":7:4: E9542:" in checked.stdout


def test_generated_project_checks_shared_facade_actions(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import Action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Catalog:\n"
        "    _read = Read()\n"
        "    @property\n"
        "    def read(self): return self._read\n"
        "Module(Catalog)\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":7:4: E9543:" in checked.stdout


def test_generated_project_rejects_dataclass_action(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from dataclasses import dataclass\n"
        "from fastsprout.actions import action\n"
        "@dataclass(slots=True)\n"
        "@action\n"
        "class PricesService: pass\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":3:1: E9541:" in checked.stdout


def test_generated_project_checks_unmanaged_streams(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from typing import Annotated, AsyncIterator\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource():\n"
        "    yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)) -> Annotated[AsyncIterator[int], 'data']:\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":10:10: E9537:" in checked.stdout


def test_generated_project_checks_local_facade_services(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from __future__ import annotations\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade\n"
        "def make_catalog():\n"
        "    @action\n"
        "    class PricesService: pass\n"
        "    class Catalog(Facade):\n"
        "        prices: PricesService\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":8:8: E9540:" in checked.stdout


def test_generated_project_checks_nested_sync_dependency(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "async def audit(): return 1\n"
        "@rest\n"
        "class PricesService:\n"
        "    audit = Depends(audit)\n"
        "    @rest.query\n"
        "    def inner(self) -> int: return self.audit\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.inner()\n"
        "async def standalone() -> int:\n"
        "    prices = PricesService()\n"
        "    return prices.inner()\n"
        "@rest\n"
        "class OrdersService:\n"
        "    prices: PricesService = Depends()\n"
        "    @rest.query\n"
        "    async def outer(self) -> int: return self.prices.inner()\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":10:41: E9536:" in checked.stdout
    assert ":13:11: E9536:" in checked.stdout
    assert ":18:41: E9536:" in checked.stdout
