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


class Public(Facade):
    fallback: Callable[..., Awaitable[str]] = exposed_fallback

    item: Callable[..., Awaitable[dict[str, int | str]]] = exposed_item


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
