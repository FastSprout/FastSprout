"""Select DataS operations exposed through REST."""

from http import HTTPMethod
from typing import cast

import pytest

from fastsprout.actions import DataS
from fastsprout.actions.service.datas.types import DataSOperation
from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.binding import RouteBinding
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import configure
from .test_datas_declaration import CountSchema, ProductEntity


async def test_rest_selects_datas_operations_without_changing_service() -> None:
    # given
    @rest(operations={"get", "list"})
    class ProductsService(DataS[ProductEntity]):
        @rest.query
        async def summary(self) -> CountSchema:
            return CountSchema(count=1)

    class Catalog(Facade):
        products: ProductsService

    module = Module(Catalog, configure=configure)
    api = Rest()
    api.include(module)

    # when
    async with TestSQLite(ProductEntity):
        async with module as catalog:
            created = await catalog.products.create(
                ProductEntity(name="Notebook", price=12, description=None)
            )
            operations = catalog.products.operations
        async with TestRest(api.asgi(Boot(api))) as client:
            base = "/api/catalog/v0/products"
            listed = await client.get(base)
            found = await client.get(f"{base}/{created.id}")
            excluded = await client.post(base, json={})
            custom = await client.get(f"{base}/summary")
            paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
                "paths"
            ]

    # then
    assert {"get", "list", "create", "update"} <= operations
    assert listed.status_code == found.status_code == 200
    assert excluded.status_code == 405
    assert custom.json() == {"count": 1}
    assert set(paths["/products"]) == {"get"}
    assert set(paths["/products/{id}"]) == {"get"}


async def test_rest_selection_hides_overridden_datas_operations() -> None:
    # given
    @rest(operations={"list"})
    @rest.datas(ProductEntity)
    class ProductsService:
        @rest.query
        async def get(self) -> CountSchema:
            return CountSchema(count=1)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert set(paths) == {"/products"}


async def test_rest_selection_hides_static_and_class_overrides() -> None:
    # given
    @rest(operations={"list"})
    @rest.datas(ProductEntity)
    class StaticService:
        @rest.query
        @staticmethod
        async def get() -> CountSchema:
            return CountSchema(count=1)

    @rest(operations={"list"})
    @rest.datas(ProductEntity)
    class ClassService:
        @rest.query
        @classmethod
        async def get(cls) -> CountSchema:
            return CountSchema(count=1)

    class Catalog(Facade):
        static: StaticService
        grouped: ClassService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert set(paths) == {"/static", "/class"}


async def test_rest_selection_overrides_inherited_selection() -> None:
    # given
    @rest(operations={"list"})
    class BaseProductsService(DataS[ProductEntity]): ...

    @rest(operations={"get"})
    class ProductsService(BaseProductsService): ...

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert set(paths) == {"/products/{id}"}


async def test_rest_selection_respects_disabled_datas_operations() -> None:
    # given
    @rest(operations={"get", "list", "create"})
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(operations=frozenset({"get"}))

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert set(paths) == {"/products/{id}"}


async def test_empty_rest_selection_preserves_custom_actions() -> None:
    # given
    @rest(operations=set())
    class ProductsService(DataS[ProductEntity]):
        @rest.query
        async def summary(self) -> CountSchema:
            return CountSchema(count=1)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        paths = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]

    # then
    assert len(paths) == 1
    assert set(next(iter(paths.values()))) == {"get"}


async def test_excluded_bulk_route_can_be_used_by_a_custom_action() -> None:
    # given
    @rest(operations={"get"})
    class ProductsService(DataS[ProductEntity]):
        @rest.post("/products/bulk")
        async def custom(self) -> CountSchema:
            return CountSchema(count=1)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post("/api/catalog/v0/products/bulk")

    # then
    assert response.status_code == 200
    assert response.json() == {"count": 1}


def test_rest_selection_requires_datas_service() -> None:
    # when
    class InvalidService: ...

    with pytest.raises(FastSproutError) as group_error:
        rest(operations={"get"})(InvalidService)

    async def not_a_group() -> CountSchema:
        return CountSchema(count=1)

    with pytest.raises(FastSproutError) as action_error:
        rest(operations={"get"})(not_a_group)

    # then
    assert "require a DataS service" in str(group_error.value)
    assert "only configure a REST service" in str(action_error.value)


@pytest.mark.parametrize("value", [{"unknown"}, ["get"], {"get": True}])
def test_rest_selection_rejects_invalid_operations(value: object) -> None:
    # when
    with pytest.raises(FastSproutError) as error:
        rest(operations=cast(set[DataSOperation], value))

    # then
    assert "operations" in str(error.value)


def test_rest_selection_rejects_operation_on_a_route() -> None:
    # when
    with pytest.raises(FastSproutError) as error:
        RouteBinding(method=HTTPMethod.GET, operations={"get"})

    # then
    assert "only configure a REST service" in str(error.value)
