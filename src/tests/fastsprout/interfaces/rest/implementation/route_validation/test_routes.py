from collections.abc import Awaitable, Callable, Coroutine
from http import HTTPMethod
from typing import Annotated

import pytest
from fastapi import Request, Response
from fastapi.exceptions import FastAPIError
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient

import fastsprout.interfaces.rest as rest_package
from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.common import BoundAction, bindings, declare_action
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.declaration import RouteBinding
from fastsprout.interfaces.rest.implementation.routes import route_for
from fastsprout.modular import Facade, Module

from .cases import (
    AmbiguousOpenAPI,
    AmbiguousPaths,
    DuplicateQuery,
    HeaderInHttpPath,
    HeaderInWebSocketPath,
    InvalidResultType,
    MissingPathParameter,
    NoContentWithBody,
    RelativePath,
    RepeatedParameter,
    ShiftedPosition,
    UnknownConverter,
    VariadicAction,
)


def test_unknown_rest_export_is_not_exposed() -> None:
    assert not hasattr(rest_package, "Nonexistent")


def test_bound_action_metadata_before_later_declaration() -> None:
    # given
    @rest.query
    @action
    async def find() -> int:
        return 1

    assert isinstance(find, FunctionAction)

    bound = find.bind_owner(object())
    rest.get("/item_models")(find)

    # when
    metadata = tuple(bindings(find, bound))
    route = route_for(BoundAction(bound, "find", (), metadata), "")

    # then
    assert route is not None
    assert route.method is HTTPMethod.GET
    assert route.path == "/item_models"


def test_explicit_repeated_route_binding_is_rejected() -> None:
    # given
    async def find() -> int:
        return 1

    binding = RouteBinding(method=HTTPMethod.GET)
    declared = declare_action(declare_action(find, binding), binding)
    exposed = BoundAction(declared, "find", (), tuple(bindings(declared)))

    # when
    with pytest.raises(FastSproutError) as failure:
        route_for(exposed, "")

    # then
    assert "Incompatible REST decorators" in str(failure.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("facade", "message"),
    [
        (AmbiguousPaths, "Duplicate REST route GET"),
        (AmbiguousOpenAPI, "Duplicate REST OpenAPI operation GET"),
        (UnknownConverter, "Invalid REST route"),
        (RepeatedParameter, "Invalid REST route"),
        (DuplicateQuery, "Incompatible REST decorators"),
        (ShiftedPosition, "positional-only input after a dependency"),
        (RelativePath, "REST route must start with"),
        (MissingPathParameter, "unknown parameters: item_id"),
        (VariadicAction, "cannot take VAR_POSITIONAL input"),
        (NoContentWithBody, "204.*response body"),
        (
            HeaderInHttpPath,
            r"GET /items/.*Cannot use .*Header.* for path param",
        ),
        (
            HeaderInWebSocketPath,
            r"WebSocket /items/.*Cannot use .*Header.* for path param",
        ),
        (InvalidResultType, "Invalid args for response field"),
    ],
)
async def test_invalid_routes_fail_startup(
    facade: type[Facade], message: str
) -> None:
    # given
    api = Rest()
    api.include(Module(facade))
    app = api.asgi(Boot(api))

    # when
    with pytest.raises(FastSproutError, match=message) as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert not app.routes
    assert error.type is FastSproutError
    if facade in (NoContentWithBody, HeaderInHttpPath, HeaderInWebSocketPath):
        assert isinstance(error.value.__cause__, AssertionError)
    if facade is InvalidResultType:
        assert isinstance(error.value.__cause__, FastAPIError)
        assert "GET /item" in str(error.value)


@pytest.mark.asyncio
async def test_positional_input_with_keyword_only_dependency() -> None:
    def key() -> int:
        return 2

    @rest.query
    async def find_item(
        item_id: int, /, *, offset: Annotated[int, Depends(key)]
    ) -> int:
        return item_id + offset

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = find_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item/3")

    assert response.status_code == 200
    assert response.json() == 5


@pytest.mark.asyncio
async def test_unknown_status_fails_startup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    binding = rest.get(status_code="HTTP_200_OK")
    monkeypatch.setattr(binding, "status_code", "HTTP_299_UNKNOWN")

    @binding
    async def check_health() -> bool:
        return True

    class InvalidStatus(Facade):
        health: Callable[[], Awaitable[bool]] = check_health

    api = Rest()
    api.include(Module(InvalidStatus))
    app = api.asgi(Boot(api))

    # when
    with pytest.raises(FastSproutError, match="HTTP_299_UNKNOWN") as error:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert error.type is FastSproutError


@pytest.mark.asyncio
@pytest.mark.parametrize("unique_id_hook", [False, True])
@pytest.mark.parametrize(
    ("error_type", "message"),
    [
        (AssertionError, "custom route failure"),
        (AssertionError, "Status code None must not have a response body"),
        (ValueError, "custom route failure"),
        (FastAPIError, "custom route failure"),
    ],
)
async def test_custom_registration_errors_are_not_rewritten(
    error_type: type[Exception], message: str, unique_id_hook: bool
) -> None:
    # given
    failure = error_type(message)

    def operation_id(_: APIRoute) -> str:
        raise failure

    class CustomRoute(APIRoute):
        def get_route_handler(
            self,
        ) -> Callable[[Request], Coroutine[None, None, Response]]:
            raise failure

    @rest.query
    async def check_health() -> bool:
        return True

    class Public(Facade):
        health: Callable[[], Awaitable[bool]] = check_health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    if unique_id_hook:
        app.router.generate_unique_id_function = operation_id
    else:
        app.router.route_class = CustomRoute

    # when
    with pytest.raises(error_type, match=message) as caught:
        async with app.router.lifespan_context(app):
            pass

    # then
    assert caught.value is failure


@pytest.mark.asyncio
async def test_rest_requires_a_server_for_boot_run() -> None:
    @rest.query
    async def check_health() -> bool:
        return True

    class Public(Facade):
        health: Callable[[], Awaitable[bool]] = check_health

    api = Rest()
    api.include(Module(Public))

    with pytest.RaisesGroup(
        pytest.RaisesExc(FastSproutError, match="Use Rest.asgi")
    ):
        await Boot(api).run()
