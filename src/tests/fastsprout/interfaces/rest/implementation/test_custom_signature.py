import sys
from collections.abc import Awaitable, Callable
from functools import wraps
from inspect import Parameter, Signature, signature
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import RootModel

from fastsprout.boot import Boot
from fastsprout.core import Schema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class TokenSchema(RootModel[str], Schema):
    pass


async def deny_token() -> str:
    raise HTTPException(status_code=403, detail="denied")


@pytest.mark.asyncio
async def test_custom_signature_security_matches_fastapi() -> None:
    async def deny() -> str:
        raise HTTPException(status_code=403, detail="denied")

    async def item(token: str) -> str:
        return token

    @wraps(item)
    async def secured(token: str) -> str:
        return await item(token)

    original = signature(secured)
    token = original.parameters["token"].replace(
        annotation=Annotated[str, Depends(deny)]
    )
    vars(secured)["__signature__"] = original.replace(parameters=[token])

    class Public(Facade):
        read = rest.get("/secure")(secured)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.get("/secure")(secured)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.get("/api/public/v0/secure?token=forged")
        expected = await reference.get("/secure?token=forged")

    assert expected.status_code == 403
    assert actual.status_code == expected.status_code
    assert actual.json() == expected.json()


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapped", [False, True])
async def test_custom_signature_security_on_service_method(
    wrapped: bool,
) -> None:
    def secure(
        function: Callable[..., Awaitable[TokenSchema]],
    ) -> Callable[..., Awaitable[TokenSchema]]:
        native = signature(function)
        token = native.parameters["token"].replace(
            annotation=Annotated[str, Depends(deny_token)]
        )

        @wraps(function)
        async def wrapper(*args: object, **kwargs: object) -> TokenSchema:
            return await function(*args, **kwargs)

        target = {False: function, True: wrapper}[wrapped]
        vars(target)["__signature__"] = native.replace(
            parameters=[native.parameters["self"], token]
        )
        return target

    @rest
    class Service:
        @rest.get("/secure")
        @secure
        async def read(self, token: str) -> TokenSchema:
            return TokenSchema(token)

    class Public(Facade):
        service: Service

        def __init__(self) -> None:
            self.service = Service()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/secure?token=forged")
    assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
async def test_custom_signature_does_not_evaluate_replaced_annotations() -> (
    None
):
    calls: list[str] = []

    def invalid() -> type[int]:
        calls.append("evaluated")
        raise TypeError("replaced annotation")

    async def item(value: invalid()) -> int:  # type: ignore[valid-type]
        return value

    @wraps(item)
    async def secured(value: int) -> int:
        return value

    vars(secured)["__signature__"] = Signature(
        [Parameter("value", Parameter.POSITIONAL_OR_KEYWORD, annotation=int)],
        return_annotation=int,
    )

    class Public(Facade):
        read = rest.get("/value")(secured)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/value?value=7")
    assert response.json() == 7
    assert calls == []


@pytest.mark.asyncio
async def test_custom_signature_return_type_matches_fastapi() -> None:
    async def item() -> object:
        return 7

    @wraps(item)
    async def renamed() -> object:
        return await item()

    vars(renamed)["__signature__"] = signature(renamed).replace(
        return_annotation="int"
    )

    class Public(Facade):
        read = rest.get("/value")(renamed)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    native = FastAPI()
    native.get("/value")(renamed)

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
        AsyncClient(
            transport=ASGITransport(app=native), base_url="http://test"
        ) as reference,
    ):
        actual = await client.get("/api/public/v0/value")
        expected = await reference.get("/value")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert actual.json() == expected.json() == 7
    result = schema["paths"]["/value"]["get"]["responses"]["200"]
    assert result["content"]["application/json"]["schema"]["type"] == "integer"
