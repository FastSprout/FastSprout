"""Query errors retain their owning schema when dependencies are rebuilt."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import (
    Depends,
    Query,
    Security,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade
from fastsprout.testing.interfaces import TestRest

from .query_override_support import (
    DefaultSchema,
    OtherSchema,
    ResultSchema,
    annotation_evaluations,
    app_for,
    default,
    pause,
    plain_marker,
    query_marker,
)


class TestQueryOverrideDependencies:
    async def test_parallel_requests_keep_their_own_query_errors(self) -> None:
        # given
        async def first_filter(
            _: Annotated[None, Depends(pause)],
            value: Annotated[DefaultSchema, Query()],
        ) -> DefaultSchema:
            return value

        async def second_filter(
            _: Annotated[None, Depends(pause)],
            value: Annotated[OtherSchema, Query()],
        ) -> OtherSchema:
            return value

        @rest.query
        async def first_action(
            value: Annotated[DefaultSchema, Depends(first_filter)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        @rest.query
        async def second_action(
            value: Annotated[OtherSchema, Depends(second_filter)],
        ) -> ResultSchema:
            return ResultSchema(value=value.order_limit)

        class Catalog(Facade):
            first: Callable[..., Awaitable[ResultSchema]] = first_action
            second: Callable[..., Awaitable[ResultSchema]] = second_action

        app = app_for(Catalog)

        # when
        async with TestRest(app) as client:
            urls = [
                "/api/catalog/v0/first?price-limit=0",
                "/api/catalog/v0/second?order-limit=0",
            ] * 10
            responses = await asyncio.gather(*(client.get(url) for url in urls))

        # then
        assert all(response.status_code == 422 for response in responses)
        assert [
            response.json()["detail"][0]["loc"] for response in responses
        ] == [["query", "price-limit"], ["query", "order-limit"]] * 10

    async def test_dependency_annotations_are_evaluated_once_per_rebuild(
        self,
    ) -> None:
        # given
        async def filters(value: DefaultSchema) -> DefaultSchema:
            return value

        filters.__annotations__["value"] = (
            f"Annotated[DefaultSchema, {query_marker.__name__}()]"
        )

        async def find_items(
            value: Annotated[DefaultSchema, Depends(filters)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = rest.query(
                find_items
            )

        app = app_for(Catalog)
        app.get("/native")(find_items)
        # when
        async with TestRest(app) as client:
            annotation_evaluations.clear()
            native = await client.get("/native?priceLimit=2")
            expected = len(annotation_evaluations)
            annotation_evaluations.clear()
            response = await client.get("/api/catalog/v0/find?price-limit=2")

        # then
        assert native.status_code == response.status_code == 200
        assert len(annotation_evaluations) == expected == 1

    async def test_callable_security_and_generator_dependencies_survive_rebuild(
        self,
    ) -> None:
        # given
        events: list[str] = []

        class Gate:
            async def __call__(self) -> int:
                return 2

        async def resource() -> AsyncIterator[int]:
            events.append("open")
            try:
                yield 3
            finally:
                events.append("close")

        bearer = HTTPBearer()
        gate = Gate()

        async def combined(
            value: Annotated[DefaultSchema, Depends(default)],
            token: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
            amount: Annotated[int, Depends(gate)],
            extra: Annotated[int, Depends(resource)],
        ) -> ResultSchema:
            assert token.credentials == "secret"
            return ResultSchema(value=value.price_limit + amount + extra)

        @rest.query
        async def find_items(
            result: Annotated[ResultSchema, Depends(combined)],
        ) -> ResultSchema:
            return result

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)
        # when
        async with TestRest(app) as client:
            response = await client.get(
                "/api/catalog/v0/find?price-limit=2",
                headers={"Authorization": "Bearer secret"},
            )

        # then
        assert response.status_code == 200
        assert response.json()["value"] == 7
        assert events == ["open", "close"]

    async def test_unprojected_dependency_annotations_are_not_repeated(
        self,
    ) -> None:
        # given
        async def plain(value: int) -> int:
            return value

        plain.__annotations__["value"] = (
            f"Annotated[int, {plain_marker.__name__}()]"
        )

        async def find_items(
            filters: Annotated[DefaultSchema, Depends(default)],
            value: Annotated[int, Depends(plain)],
        ) -> ResultSchema:
            return ResultSchema(value=filters.price_limit + value)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = rest.query(
                find_items
            )

        app = app_for(Catalog)
        app.get("/native")(find_items)
        # when
        async with TestRest(app) as client:
            annotation_evaluations.clear()
            native = await client.get("/native?priceLimit=2&value=3")
            expected = len(annotation_evaluations)
            annotation_evaluations.clear()
            response = await client.get(
                "/api/catalog/v0/find?price-limit=2&value=3"
            )

        # then
        assert native.status_code == response.status_code == 200
        assert len(annotation_evaluations) == expected == 1
