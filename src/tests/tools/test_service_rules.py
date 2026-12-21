from pathlib import Path

import pytest

from .test_pylint import lint


def test_service_class_names(package: Path) -> None:
    # given
    path = package / "service_names.py"
    path.write_text(
        "from fastsprout.actions import Action, DataS as Crud, Service as Base, action as group\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "from fastsprout.modular import Facade\n"
        "from application import rest\n"
        "public_api = api(tags=['prices'])\n"
        "@public_api\n"
        "class Prices: pass\n"
        "@group\n"
        "class QuotesService: pass\n"
        "class RegionalQuotes(QuotesService): pass\n"
        "class Catalog(Base): pass\n"
        "class Records(Crud[int]): pass\n"
        "@api\n"
        "class ItemsService: pass\n"
        "@group\n"
        "class Calculate(Action[int, int]): pass\n"
        "@api\n"
        "class Public(Facade): pass\n"
        "@rest\n"
        "class ThirdParty: pass\n"
        "@api\n"
        "async def lookup(): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=service-class-name")

    # then
    assert diagnostics == [
        ("service-class-name", 7),
        ("service-class-name", 10),
        ("service-class-name", 11),
        ("service-class-name", 12),
    ]


def test_public_actions_need_a_method_decorator(package: Path) -> None:
    path = package / "methods.py"
    path.write_text(
        "from fastsprout.actions import action as act, Service\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "from other import action\n"
        "@api\n"
        "class PricesService:\n"
        "    async def calculate(self, quantity: int) -> int: return quantity * 12\n"
        "    @act\n"
        "    async def quote(self): pass\n"
        "    @api.get('/prices')\n"
        "    async def read(self): pass\n"
        "    @property\n"
        "    def currency(self): return 'USD'\n"
        "    async def _helper(self): pass\n"
        "@act\n"
        "class OrdersService:\n"
        "    @action\n"
        "    async def submit(self): pass\n"
        "class ChildService(OrdersService):\n"
        "    def cancel(self): pass\n"
        "class ItemsService(Service):\n"
        "    async def list(self): pass\n"
        "class OtherService:\n"
        "    def calculate(self): pass\n"
    )
    assert [
        item for item in lint(path) if item[0] == "missing-action-decorator"
    ] == [("missing-action-decorator", line) for line in (6, 17, 19, 21)]


def test_datas_service_accepts_inherited_crud_and_checks_new_actions(
    package: Path,
) -> None:
    # given
    path = package / "datas_methods.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.data.backend.sql import SQLEntity\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ItemEntity(SQLEntity[int]): pass\n"
        "@rest\n"
        "class ItemsService(DataS[ItemEntity]):\n"
        "    async def missing(self): pass\n"
        "    @rest.query\n"
        "    async def selected(self): pass\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=missing-action-decorator"
    )

    # then
    assert diagnostics == [("missing-action-decorator", 7)]


def test_inherited_public_actions_need_a_method_decorator(
    package: Path,
) -> None:
    path = package / "inherited_methods.py"
    path.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Base:\n"
        "    async def inherited(self): pass\n"
        "    async def replaced(self): pass\n"
        "    @action\n"
        "    async def permitted(self): pass\n"
        "    @property\n"
        "    def title(self): return 'title'\n"
        "    async def _hidden(self): pass\n"
        "@rest\n"
        "class PricesService(Base):\n"
        "    @action\n"
        "    async def replaced(self): pass\n"
    )

    diagnostics = lint(
        path, "--disable=all", "--enable=missing-action-decorator"
    )

    assert diagnostics == [("missing-action-decorator", 12)]


def test_inherited_actions_follow_python_mro(package: Path) -> None:
    path = package / "method_resolution.py"
    path.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class First:\n"
        "    @action\n"
        "    async def resolved(self): pass\n"
        "    hidden = None\n"
        "class Second:\n"
        "    async def resolved(self): pass\n"
        "    async def hidden(self): pass\n"
        "    async def missing(self): pass\n"
        "@rest\n"
        "class InventoryService(First, Second): pass\n"
    )

    assert lint(path, "--disable=all", "--enable=missing-action-decorator") == [
        ("missing-action-decorator", 12)
    ]


def test_inherited_actions_from_another_file(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package))
    (package / "external_service.py").write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest\n"
        "class ExternalService:\n"
        "    async def missing(self): pass\n"
    )
    path = package / "child_service.py"
    path.write_text(
        "from external_service import ExternalService\n"
        "class ChildService(ExternalService): pass\n"
    )

    assert lint(path, "--disable=all", "--enable=missing-action-decorator") == [
        ("missing-action-decorator", 2)
    ]


def test_service_actions_require_a_result_annotation(package: Path) -> None:
    path = package / "result_annotations.py"
    path.write_text(
        "from fastsprout.actions import action as act\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Base:\n"
        "    @act\n"
        "    async def inherited(self): pass\n"
        "@rest\n"
        "class PricesService(Base):\n"
        "    @act\n"
        "    async def missing(self): pass\n"
        "    @act()\n"
        "    async def present(self) -> None: pass\n"
    )

    assert lint(path, "--disable=all", "--enable=missing-action-result") == [
        ("missing-action-result", 9),
        ("missing-action-result", 7),
    ]
