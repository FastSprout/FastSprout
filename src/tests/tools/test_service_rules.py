from pathlib import Path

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
