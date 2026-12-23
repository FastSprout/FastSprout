import inspect
import sys
from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from starlette.background import BackgroundTask

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
@pytest.mark.parametrize("cycle", [False, True])
async def test_uninspectable_response_does_not_block_runtime(
    cycle: bool,
) -> None:
    class CustomResponse(JSONResponse):
        def __init__(
            self,
            content: object,
            status_code: int = 200,
            background: BackgroundTask | None = None,
        ) -> None:
            super().__init__(
                content, status_code=status_code, background=background
            )

    if cycle:
        CustomResponse.__init__.__wrapped__ = CustomResponse.__init__  # type: ignore[attr-defined]
    else:
        CustomResponse.__init__.__signature__ = "invalid"  # type: ignore[attr-defined]

    @rest.query(response_class=CustomResponse)
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 200
    assert response.json() == 1


@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
def test_method_annotation_uses_python_class_scope() -> None:
    # given
    class Catalog:
        def list(self) -> list[int]:
            return [1]

    # when
    with pytest.raises(TypeError, match="not subscriptable") as native:
        inspect.signature(Catalog.list)
    with pytest.raises(TypeError, match="not subscriptable") as declared:
        rest(Catalog)

    # then
    assert str(declared.value) == str(native.value)


@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
def test_annotation_error_is_not_retried_or_replaced() -> None:
    calls: list[str] = []

    def invalid() -> type[int]:
        calls.append("evaluated")
        raise TypeError("annotation failed")

    @rest
    class CatalogService:
        @action
        async def list(self, value: Annotated[int, invalid()]) -> list[int]:
            return [value]

    assert calls == []
    with pytest.raises(TypeError, match="annotation failed"):
        inspect.signature(CatalogService.list)

    assert calls == ["evaluated"]


@pytest.mark.asyncio
@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
@pytest.mark.parametrize("docs", [False, True])
async def test_startup_does_not_evaluate_response_annotations(
    docs: bool,
) -> None:
    calls: list[str] = []

    def invalid() -> type[object]:
        calls.append("evaluated")
        raise TypeError("response annotation evaluated")

    class CustomResponse(JSONResponse):
        def __init__(
            self,
            content: Annotated[object, invalid()],
            status_code: int = 200,
            background: BackgroundTask | None = None,
        ) -> None:
            super().__init__(
                content, status_code=status_code, background=background
            )

    @rest.query(response_class=CustomResponse)
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.openapi_url = "/openapi.json" if docs else None
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/item")

    assert response.json() == 1
    assert calls == []
    with pytest.raises(TypeError, match="response annotation evaluated"):
        inspect.signature(CustomResponse.__init__)
    assert calls == ["evaluated"]
