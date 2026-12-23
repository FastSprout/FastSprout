from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def mounted_links(request: Request) -> dict[str, str]:
    return {
        "root": str(request.url_for("landing")),
        "item": str(
            request.url_for(
                "tenant:item", tenant=request.path_params["tenant"], item_id=42
            )
        ),
    }


async def landing_link(request: Request, tenant: str) -> str:
    return str(request.url_for("tenant:links", tenant=tenant))


def named_mount(child: FastAPI) -> FastAPI:
    app = FastAPI()
    app.get("/landing", name="landing")(landing_link)
    app.mount("/tenants/{tenant}", child, name="tenant")
    return app


@rest.get("/items/{item_id:int}")
async def exposed_item(item_id: int) -> int:
    return item_id


@rest.get("/links")
async def exposed_links(request: Request) -> dict[str, str]:
    return await mounted_links(request)


class LinkedCatalog(Facade):
    item: Callable[..., Awaitable[int]] = exposed_item

    links: Callable[..., Awaitable[dict[str, str]]] = exposed_links


@pytest.mark.asyncio
@pytest.mark.parametrize("root_path", ["", "/proxy"])
async def test_named_mount_links_match_native_fastapi(root_path: str) -> None:
    # given
    version = FastAPI()
    version.get("/items/{item_id:int}", name="item")(LinkedCatalog().item)
    version.get("/links", name="links")(mounted_links)
    native = FastAPI()
    native.mount("/custom/linked-catalog/v0", version)
    api = Rest(prefix="/custom")
    api.include(Module(LinkedCatalog))
    child = api.asgi(Boot(api))
    origin = "https://api.example.test"
    expected_item = (
        f"{origin}{root_path}/tenants/books/custom/linked-catalog/v0/items/42"
    )
    expected_links = (
        f"{origin}{root_path}/tenants/books/custom/linked-catalog/v0/links"
    )

    # when
    async with (
        child.router.lifespan_context(child),
        AsyncClient(
            transport=ASGITransport(
                app=named_mount(native), root_path=root_path
            ),
            base_url=origin,
        ) as native_client,
        AsyncClient(
            transport=ASGITransport(
                app=named_mount(child), root_path=root_path
            ),
            base_url=origin,
        ) as client,
    ):
        native_links = await native_client.get(expected_links)
        generated_links = await client.get(expected_links)
        native_landing = await native_client.get(
            f"{root_path}/landing?tenant=books"
        )
        generated_landing = await client.get(
            f"{root_path}/landing?tenant=books"
        )
        item = await client.get(expected_item)

    # then
    assert (
        generated_links.json()
        == native_links.json()
        == {
            "root": f"{origin}{root_path}/landing",
            "item": expected_item,
        }
    )
    assert generated_landing.json() == native_landing.json() == expected_links
    assert item.json() == 42


@pytest.mark.asyncio
@pytest.mark.parametrize("root_path", ["", "/proxy"])
async def test_request_url_for_finds_versioned_route(root_path: str) -> None:
    @rest.query
    async def exposed_item(item_id: int) -> int:
        return item_id

    @rest.query
    async def exposed_link(request: Request) -> str:
        return str(request.url_for("item", item_id=42))

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

        link: Callable[..., Awaitable[str]] = exposed_link

    api = Rest(prefix="/custom")
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, root_path=root_path),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get(f"{root_path}/custom/public/v0/link")
    assert response.json() == f"http://test{root_path}/custom/public/v0/item/42"


@pytest.mark.asyncio
async def test_duplicate_route_names_follow_fastapi_first_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @rest.query
    async def first_item(item_id: int) -> int:
        return item_id

    @rest.query
    async def first_link(request: Request) -> str:
        return str(request.url_for("item", item_id=42))

    class First(Facade):
        item: Callable[..., Awaitable[int]] = first_item

        link: Callable[..., Awaitable[str]] = first_link

    @rest.query
    async def exposed_item(item_id: int) -> int:
        return item_id

    @rest.query
    async def exposed_link(request: Request) -> str:
        return str(request.url_for("item", item_id=42))

    class Second(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

        link: Callable[..., Awaitable[str]] = exposed_link

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.module_major",
        lambda facade, _: 1 if facade is First else 2,
    )
    api = Rest()
    api.include(Module(First), Module(Second))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/first/v1/link")
        second = await client.get("/api/second/v2/link")
    assert first.json() == "http://test/api/first/v1/item/42"
    assert second.json() == "http://test/api/first/v1/item/42"
