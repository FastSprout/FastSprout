"""A catch-all must not shadow a more specific generated route."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.get("/{remaining:path}")
async def exposed_fallback(remaining: str) -> str:
    return remaining


@rest.get("/catalog/{category}/{item_id:int}")
async def exposed_item(category: str, item_id: int) -> dict[str, int | str]:
    return {"category": category, "item_id": item_id}


@rest.get("/priority/{value}", include_in_schema=False)
async def generic_value(value: str) -> str:
    return f"text:{value}"


@rest.get("/priority/{value:int}")
async def integer_value(value: int) -> str:
    return f"integer:{value}"


@rest.get("/numbers/{value:float}", include_in_schema=False)
async def float_value(value: float) -> str:
    return f"float:{value}"


@rest.get("/numbers/{value:int}")
async def integer_number(value: int) -> str:
    return f"integer:{value}"


class Public(Facade):
    fallback: Callable[..., Awaitable[str]] = exposed_fallback

    item: Callable[..., Awaitable[dict[str, int | str]]] = exposed_item
    generic = staticmethod(generic_value)
    integer = staticmethod(integer_value)
    floating = staticmethod(float_value)
    number = staticmethod(integer_number)


def test_narrow_route_precedes_fallback_like_fastapi() -> None:
    native = FastAPI()
    public = Public()
    native.get("/catalog/{category}/{item_id:int}")(public.item)
    native.get("/{remaining:path}")(public.fallback)
    api = Rest()
    api.include(Module(Public))

    with (
        TestClient(native) as reference,
        TestClient(api.asgi(Boot(api))) as client,
    ):
        for path in ("/catalog/books/5", "/catalog/books/other", "/pages/help"):
            expected = reference.get(path)
            actual = client.get(f"/api/public/v0{path}")
            assert (actual.status_code, actual.json()) == (
                expected.status_code,
                expected.json(),
            )


def test_narrow_converter_precedes_wider_converter() -> None:
    native = FastAPI()
    public = Public()
    native.get("/priority/{value:int}")(public.integer)
    native.get("/priority/{value}")(public.generic)
    native.get("/numbers/{value:int}")(public.number)
    native.get("/numbers/{value:float}")(public.floating)
    api = Rest()
    api.include(Module(Public))

    with (
        TestClient(native) as reference,
        TestClient(api.asgi(Boot(api))) as client,
    ):
        for path in (
            "/priority/42",
            "/priority/not-a-number",
            "/numbers/42",
            "/numbers/42.5",
        ):
            expected = reference.get(path)
            actual = client.get(f"/api/public/v0{path}")
            assert (actual.status_code, actual.json()) == (
                expected.status_code,
                expected.json(),
            )
