"""Check static conflicts with generated bulk REST routes."""

from pathlib import Path

from .test_pylint import lint


def test_repository_configuration_enables_reserved_bulk_route(
    package: Path,
) -> None:
    path = package / "routes.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ProductEntity: pass\n"
        "@rest\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    @rest.post('/products/bulk')\n"
        "    async def duplicate(self): pass\n"
    )

    assert ("reserved-bulk-route", 7) in lint(path)


def test_reserved_bulk_routes_are_reported_without_false_positives(
    package: Path,
) -> None:
    # given
    path = package / "routes.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "class ProductEntity: pass\n"
        "@api\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    config = DataS.options(chunk_size=2)\n"
        "    @api.post('/products/bulk')\n"
        "    async def duplicate(self): pass\n"
        "    @api.post('/products/bulk/upsert')\n"
        "    async def another(self): pass\n"
        "    @api.get('/products/bulk')\n"
        "    async def allowed(self): pass\n"
        "@api\n"
        "class LimitedService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations=frozenset({'get'}))\n"
        "    @api.post('/limited/bulk')\n"
        "    async def permitted(self): pass\n"
        "@api\n"
        "class OverriddenService(DataS[ProductEntity]):\n"
        "    @api.post\n"
        "    async def bulk_create(self): pass\n"
        "    @api.post('/overridden/bulk')\n"
        "    async def other(self): pass\n"
        "@api\n"
        "class UnrelatedService:\n"
        "    @api.post('/unrelated/bulk')\n"
        "    async def permitted(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [
        ("reserved-bulk-route", 8),
        ("reserved-bulk-route", 10),
    ]


def test_bulk_route_lint_handles_dynamic_and_inherited_declarations(
    package: Path,
) -> None:
    # given
    path = package / "inherited_routes.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "class ProductEntity: pass\n"
        "def selected(): return {'get'}\n"
        "@api\n"
        "class DynamicService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations=selected())\n"
        "    @api.post('/dynamic/bulk')\n"
        "    async def permitted(self): pass\n"
        "class Base:\n"
        "    @api.put(path='/inherited/bulk')\n"
        "    async def duplicate(self): pass\n"
        "@api\n"
        "class InheritedService(Base, DataS[ProductEntity]):\n"
        "    config = DataS.options(operations={'bulk_update'})\n"
        "@api\n"
        "class EmptyService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations=[])\n"
        "    @api.delete('/empty/bulk')\n"
        "    async def permitted(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [("reserved-bulk-route", 12)]


def test_bulk_route_lint_checks_existing_datas_declarations(
    package: Path,
) -> None:
    # given
    path = package / "datas_routes.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.actions import DataS\n"
        "@rest\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    @rest.delete('/products/bulk')\n"
        "    async def duplicate(self): pass\n"
        "@rest.datas(operations=frozenset({'get'}))\n"
        "class LimitedService(DataS[ProductEntity]):\n"
        "    @rest.post('/limited/bulk')\n"
        "    async def permitted(self): pass\n"
        "@rest\n"
        "class DisabledService(DataS[ProductEntity]):\n"
        "    config = DataS.options(create_schema=None)\n"
        "    @rest.post('/disabled/bulk')\n"
        "    async def permitted(self): pass\n"
        "    @rest.post('/disabled/bulk/upsert')\n"
        "    async def permitted_upsert(self): pass\n"
        "no_schema = None\n"
        "@rest\n"
        "class AliasDisabledService(DataS[ProductEntity]):\n"
        "    config = DataS.options(create_schema=no_schema)\n"
        "    @rest.post('/alias-disabled/bulk')\n"
        "    async def permitted(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [("reserved-bulk-route", 6)]


def test_bulk_route_lint_skips_unresolved_configuration_and_paths(
    package: Path,
) -> None:
    # given
    path = package / "unknown_routes.py"
    path.write_text(
        "from fastsprout.actions import DataS, action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ProductEntity: pass\n"
        "def custom(value): return value\n"
        "@rest\n"
        "class UnknownOptionsService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations='unknown')\n"
        "    @rest.post('/unknown-options/bulk')\n"
        "    async def permitted(self): pass\n"
        "@rest\n"
        "class InvalidItemsService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations={1})\n"
        "    @rest.post('/invalid-items/bulk')\n"
        "    async def permitted(self): pass\n"
        "@rest\n"
        "class UnknownConfigService(DataS[ProductEntity]):\n"
        "    config = custom(None)\n"
        "    @rest.post('/unknown-config/bulk')\n"
        "    async def permitted(self): pass\n"
        "@rest\n"
        "class MethodConfigService(DataS[ProductEntity]):\n"
        "    def config(self): pass\n"
        "    @rest.post('/method-config/bulk')\n"
        "    async def permitted(self): pass\n"
        "@rest\n"
        "class PathsService(DataS[ProductEntity]):\n"
        "    @action\n"
        "    async def ordinary(self): pass\n"
        "    @rest.get()\n"
        "    async def missing_path(self): pass\n"
        "    @rest.get(5)\n"
        "    async def non_string(self): pass\n"
        "    @custom('/paths/bulk')\n"
        "    async def other_decorator(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == []


def test_bulk_route_lint_treats_none_operations_as_defaults(
    package: Path,
) -> None:
    # given
    path = package / "default_routes.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ProductEntity: pass\n"
        "@rest\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    config = DataS.options(operations=None)\n"
        "    @rest.post('/products/bulk')\n"
        "    async def duplicate(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [("reserved-bulk-route", 8)]


def test_bulk_route_lint_respects_rest_operation_selection(
    package: Path,
) -> None:
    # given
    path = package / "rest_selection.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ProductEntity: pass\n"
        "@rest.datas(operations={'get'})\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    @rest.post('/products/bulk')\n"
        "    async def custom(self): pass\n"
        "@rest.datas(operations={'bulk_create'})\n"
        "class OrdersService(DataS[ProductEntity]):\n"
        "    @rest.post('/orders/bulk')\n"
        "    async def duplicate(self): pass\n"
        "@rest.datas(operations=set())\n"
        "class EmptyService(DataS[ProductEntity]):\n"
        "    @rest.post('/empty/bulk')\n"
        "    async def custom(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [("reserved-bulk-route", 11)]


def test_bulk_route_lint_respects_inherited_and_aliased_selection(
    package: Path,
) -> None:
    # given
    path = package / "rest_inheritance.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "alias = rest\n"
        "class ProductEntity: pass\n"
        "@rest.datas(operations={'bulk_create'})\n"
        "class BaseProductsService(DataS[ProductEntity]): pass\n"
        "@alias.datas(operations={'get'})\n"
        "class ProductsService(BaseProductsService):\n"
        "    @rest.post('/products/bulk')\n"
        "    async def custom(self): pass\n"
        "@rest\n"
        "class OrdersService(BaseProductsService):\n"
        "    @rest.post('/orders/bulk')\n"
        "    async def duplicate(self): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=reserved-bulk-route")

    # then
    assert diagnostics == [("reserved-bulk-route", 14)]


def test_bulk_route_lint_respects_group_selection(package: Path) -> None:
    path = package / "group_routes.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.common import all_in\n"
        "from fastsprout.interfaces.rest import rest\n"
        "@all_in.datas('network', operations={'bulk_create'})\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    @rest.post('/books/bulk')\n"
        "    async def duplicate(self): pass\n"
        "@all_in.datas(operations={'bulk_create'})\n"
        "@rest.datas(operations={'get'})\n"
        "class OrdersService(DataS[BookEntity]):\n"
        "    @rest.post('/orders/bulk')\n"
        "    async def custom(self): pass\n"
        "@all_in.datas(operations={'bulk_create'}, exclude={'rest'})\n"
        "class UsersService(DataS[BookEntity]):\n"
        "    @rest.post('/users/bulk')\n"
        "    async def custom(self): pass\n"
    )
    assert lint(path, "--disable=all", "--enable=reserved-bulk-route") == [
        ("reserved-bulk-route", 7)
    ]
