"""Check generated dependency diagnostics."""

from pathlib import Path

from .conftest import ModuleCase
from .test_quality import lint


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
