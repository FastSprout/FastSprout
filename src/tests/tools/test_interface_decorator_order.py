from pathlib import Path

import pytest

from .test_pylint import lint


def test_native_router_is_allowed_at_root_only(package: Path) -> None:
    path = package / "native_router.py"
    path.write_text(
        "from fastsprout.actions import Service\n"
        "from fastsprout.interfaces.rest import APIRouter as Router, rest as api\n"
        "router = Router()\n"
        "@router.patch('/root')\n"
        "async def root(): pass\n"
        "@api.datas(BookEntity)\n"
        "class BooksService:\n"
        "    custom = Router()\n"
        "    @router.patch('/mixed')\n"
        "    async def mixed(self): pass\n"
        "    @api.patch('/books')\n"
        "    async def books(self): pass\n"
        "class InventoryService(Service):\n"
        "    custom = router\n"
        "    def __init__(self):\n"
        "        self.extra = Router()\n"
        "        router.include_router(self.extra)\n"
        "    mounted: Router\n"
    )

    assert lint(path, "--disable=all", "--enable=api-router-in-service") == [
        ("api-router-in-service", line) for line in (8, 9, 14, 16, 17, 18)
    ]


def test_rest_datas_settings_belong_in_decorator(package: Path) -> None:
    path = package / "datas_declarations.py"
    path.write_text(
        "from fastsprout.actions import DataS as Base\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "@api.datas(BookEntity)\n"
        "class BooksService: pass\n"
        "@api.datas(BookEntity)\n"
        "class InheritedService(Base[BookEntity]): pass\n"
        "@api.datas(BookEntity)\n"
        "class DuplicateService:\n"
        "    patch_schema = BookPatchSchema\n"
        "@api.datas\n"
        "class NoEntityService: pass\n"
        "@api.datas(entity=BookEntity)\n"
        "class KeywordEntityService: pass\n"
    )

    assert lint(path, "--disable=all", "--enable=rest-datas-declaration") == [
        ("rest-datas-declaration", 6),
        ("rest-datas-declaration", 8),
        ("rest-datas-declaration", 11),
        ("rest-datas-declaration", 13),
    ]


@pytest.mark.parametrize(
    ("stack", "definition", "expected"),
    [
        (
            "@all_in\n@api.query\n@view\n@command",
            "class Prices: pass",
            [],
        ),
        (
            "@api.get('/prices')\n@all_in('all')",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@command\n@api.query",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@view\n@api",
            "class Prices: pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@tool.mcp\n@command",
            "def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@command\n@interfaces.rest.query",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@api\n@unrelated\n@command",
            "def prices(): pass",
            [],
        ),
    ],
)
def test_interface_decorator_order(
    package: Path,
    stack: str,
    definition: str,
    expected: list[tuple[str, int]],
) -> None:
    # given
    path = package / "interface_order_case.py"
    path.write_text(
        "from fastsprout.interfaces.common import all_in\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "from fastsprout.interfaces import web as view\n"
        "from fastsprout.interfaces.cli import cli as command\n"
        "import fastsprout.interfaces.mcp as tool\n"
        "from application import rest as unrelated\n"
        "import fastsprout.interfaces as interfaces\n"
        f"{stack}\n{definition}\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=interface-decorator-order"
    )

    # then
    assert diagnostics == expected


@pytest.mark.parametrize(
    ("stack", "valid"),
    [
        ("@api.get('/prices')\n@api.query", True),
        ("@api.query\n@api.get('/prices')", True),
        ("@api.patch()\n@api.put('/prices')", False),
        ("@api.put('/prices')\n@api.patch()", False),
        ("@api.get('/prices')\n@api.post('/prices')", False),
        ("@api.delete()\n@api.patch()", False),
        ("@api.head()\n@api.get()", False),
        ("@api.options()\n@api.trace()", False),
        ("@api.connect()", True),
        ("@api.connect()\n@api.get()", False),
        ("@api.websocket()", True),
        ("@api.websocket()\n@api.get()", False),
        ("@api.query\n@api.post()", False),
        ("@api.get()\n@api.query\n@api.patch()", False),
    ],
)
def test_incompatible_rest_decorators(
    package: Path, stack: str, valid: bool
) -> None:
    # given
    path = package / "rest_stack_case.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        f"{stack}\n"
        "async def prices(): pass\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=incompatible-rest-decorators"
    )

    # then
    assert diagnostics == (
        []
        if valid
        else [("incompatible-rest-decorators", 2 + stack.count("\n") + 1)]
    )


def test_shadowed_rest_alias_is_not_reported(package: Path) -> None:
    path = package / "shadowed_interface.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        "api = custom_api\n"
        "@api.get()\n"
        "@api.post()\n"
        "def action(): pass\n"
    )

    assert (
        lint(
            path,
            "--disable=all",
            "--enable=interface-decorator-order,incompatible-rest-decorators",
        )
        == []
    )


@pytest.mark.parametrize(
    ("assignments", "stack", "expected"),
    [
        (
            "read = api.get\nwrite = api.post",
            "@read()\n@write()",
            [("incompatible-rest-decorators", 7)],
        ),
        (
            "query = api.query\nterminal = command",
            "@terminal\n@query",
            [("interface-decorator-order", 5)],
        ),
        (
            "first = api\nsecond = first",
            "@second.get()\n@second.post()",
            [("incompatible-rest-decorators", 7)],
        ),
        (
            "read: object = api.get\nwrite: object = api.post",
            "@read()\n@write()",
            [("incompatible-rest-decorators", 7)],
        ),
        (
            "read = api.get('/items')\nwrite = api.post('/items')",
            "@read\n@write",
            [("incompatible-rest-decorators", 7)],
        ),
        (
            "query = api.query(summary='List')\nwrite = api.post()",
            "@query\n@write",
            [("incompatible-rest-decorators", 7)],
        ),
        (
            "read = api.query(existing_action)\nwrite = api.post()",
            "@read\n@write",
            [],
        ),
        (
            "read = api.get('/items')(existing_action)\nwrite = api.post()",
            "@read\n@write",
            [],
        ),
        (
            "route = api.get('/items')\nread = route(existing_action)",
            "@read\n@api.post()",
            [],
        ),
        ("read = api.get\nread = custom", "@read\n@api.post()", []),
        ("first = second\nsecond = first", "@first\n@api.post()", []),
    ],
)
def test_assigned_interface_aliases(
    package: Path,
    assignments: str,
    stack: str,
    expected: list[tuple[str, int]],
) -> None:
    path = package / "assigned_interface.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        "from fastsprout.interfaces.cli import cli as command\n"
        f"{assignments}\n{stack}\ndef action(): pass\n"
    )

    assert (
        lint(
            path,
            "--disable=all",
            "--enable=interface-decorator-order,incompatible-rest-decorators",
        )
        == expected
    )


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
