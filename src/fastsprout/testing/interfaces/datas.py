"""Reusable REST contract tests for data services."""

from collections.abc import AsyncIterator
from http import HTTPStatus

from httpx import AsyncClient

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import TypeAdapter, ValidationError
from fastsprout.data.entity import Entitieable
from fastsprout.interfaces.common import bindings
from fastsprout.interfaces.common.datas import selected_operations
from fastsprout.interfaces.rest import REST, rest
from fastsprout.modular import Module
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.actions.operations import operation_for_test
from fastsprout.testing.core import given, pytest

from .datas_helpers import (
    body_for,
    check_boundaries,
    check_bulk_changes,
    check_filters,
    check_invalid_bodies,
    find_resource,
)
from .rest import TestREST
from .schemas import (
    IdentifierSchema,
    IdentifiersPageSchema,
)

__all__ = ["BaseTestRESTDataS"]


class BaseTestRESTDataS[E: Entitieable](BaseTestDataS[E]):
    """Check a DataS service through Python and its automatically mounted REST API."""

    @pytest.fixture(autouse=True)
    def enabled_rest_operation(
        self, request: pytest.FixtureRequest, data_service: DataS[E]
    ) -> None:
        name = request.node.name.partition("[")[0]
        if name not in vars(BaseTestRESTDataS):
            return
        operation = operation_for_test(name)
        if operation is not None and operation not in data_service.operations:
            pytest.skip(f"DataS operation {operation!r} is disabled")
        selected = selected_operations(
            bindings(type(data_service)), "rest", rest
        )
        if (
            operation is not None
            and selected is not None
            and operation not in selected
        ):
            pytest.skip(f"REST operation {operation!r} is disabled")
        if (
            operation == "patch"
            and data_service.patch_schema is data_service.entity
        ):
            pytest.skip("REST PATCH requires a configured patch schema")

    @given("the service exposed through REST")
    async def rest_api(self) -> AsyncIterator[tuple[AsyncClient, str]]:
        api = REST()
        api.include(Module.from_namespace(self.service.__module__))
        app = api.asgi(Boot(api))
        async with TestREST(app) as client:
            yield client, find_resource(app, self.service)

    async def test_create_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        entity: E,
    ) -> None:
        client, path = rest_api
        response = await client.post(
            path, json=body_for(entity, data_service.create_schema)
        )
        assert response.status_code == HTTPStatus.CREATED
        IdentifierSchema.model_validate_json(response.content)

    async def test_get_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        client, path = rest_api
        assert (
            await client.get(f"{path}/{entity.id}")
        ).status_code == HTTPStatus.NOT_FOUND
        await reference_service.create(entity)
        response = await client.get(f"{path}/{entity.id}")
        assert response.status_code == HTTPStatus.OK
        assert str(
            IdentifierSchema.model_validate_json(response.content).id
        ) == str(entity.id)

    async def test_get_rest_invalid_id(
        self, rest_api: tuple[AsyncClient, str], entity: E
    ) -> None:
        invalid = "invalid-identifier"
        try:
            TypeAdapter(type(entity.id)).validate_python(invalid)
        except ValidationError:
            client, path = rest_api
            assert (
                await client.get(f"{path}/{invalid}")
            ).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        else:
            pytest.skip("The identifier type accepts arbitrary strings")

    async def test_create_rest_invalid_fields(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        entity: E,
    ) -> None:
        client, path = rest_api
        await check_invalid_bodies(
            client, path, entity, data_service.create_schema
        )

    async def test_create_rest_valid_boundaries(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        client, path = rest_api
        await check_boundaries(
            client, path, entity, data_service.create_schema, reference_service
        )

    async def test_list_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[E],
        entity: E,
        data_service: DataS[E],
    ) -> None:
        client, path = rest_api
        if data_service.filter_schema is not None:
            await check_filters(client, path, data_service, reference_service)
            return
        await reference_service.create(entity)
        response = await client.get(path)
        assert response.status_code == HTTPStatus.OK
        page = IdentifiersPageSchema.model_validate_json(response.content)
        assert str(entity.id) in {str(item.id) for item in page.items}
        assert page.total >= 1

    async def test_update_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        entity: E,
        updated_entity: E,
    ) -> None:
        client, path = rest_api
        await reference_service.create(entity)
        response = await client.put(
            f"{path}/{entity.id}",
            json=body_for(updated_entity, data_service.update_schema),
        )
        assert response.status_code == HTTPStatus.OK
        assert await reference_service.get(entity.id) == updated_entity

    async def test_patch_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        entity: E,
        updated_entity: E,
    ) -> None:
        client, path = rest_api
        await reference_service.create(entity)
        response = await client.patch(
            f"{path}/{entity.id}",
            json=body_for(updated_entity, data_service.patch_schema),
        )
        assert response.status_code == HTTPStatus.OK
        assert await reference_service.get(entity.id) == updated_entity

    async def test_delete_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[E],
        entity: E,
    ) -> None:
        client, path = rest_api
        await reference_service.create(entity)
        response = await client.delete(f"{path}/{entity.id}")
        assert response.status_code == HTTPStatus.NO_CONTENT
        assert await reference_service.get(entity.id) is None

    async def test_bulk_create_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
    ) -> None:
        client, path = rest_api
        response = await client.post(
            f"{path}/bulk",
            json=[
                body_for(item, data_service.create_schema)
                for item in bulk_entities
            ],
        )
        assert response.status_code == HTTPStatus.CREATED
        created = TypeAdapter(list[IdentifierSchema]).validate_json(
            response.content
        )
        assert len(created) == len(bulk_entities)
        assert await reference_service.count() == len(bulk_entities)

    async def test_bulk_delete_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[E],
        bulk_entities: list[E],
    ) -> None:
        client, path = rest_api
        await reference_service.bulk_create(bulk_entities).to_list()
        response = await client.request(
            "DELETE",
            f"{path}/bulk",
            json=[str(item.id) for item in bulk_entities],
        )
        assert response.status_code == HTTPStatus.OK
        assert response.json() == len(bulk_entities)
        assert await reference_service.count() == 0

    async def test_bulk_update_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        await check_bulk_changes(
            rest_api,
            data_service,
            reference_service,
            bulk_entities,
            bulk_updated_entities,
            "PUT",
        )

    async def test_bulk_patch_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        data_service: DataS[E],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        await check_bulk_changes(
            rest_api,
            data_service,
            reference_service,
            bulk_entities,
            bulk_updated_entities,
            "PATCH",
        )

    async def test_bulk_upsert_rest(
        self,
        rest_api: tuple[AsyncClient, str],
        reference_service: DataS[E],
        bulk_entities: list[E],
        bulk_updated_entities: list[E],
    ) -> None:
        client, path = rest_api
        for items in (bulk_entities, bulk_updated_entities):
            response = await client.post(
                f"{path}/bulk/upsert",
                json=[
                    {"id": str(item.id), **body_for(item, type(item))}
                    for item in items
                ],
            )
            assert response.status_code == HTTPStatus.OK
            assert len(
                TypeAdapter(list[IdentifierSchema]).validate_json(
                    response.content
                )
            ) == len(items)
            for item in items:
                assert await reference_service.get(item.id) == item
