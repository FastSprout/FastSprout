from collections.abc import Callable, Iterator

import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class NumberSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_sync_generator_on_service_is_exposed() -> None:
    @rest
    class CatalogService:
        # Exercise generator discovery through the class declaration.
        # pylint: disable-next=missing-action-decorator
        def values(self) -> Iterator[NumberSchema]:
            yield NumberSchema(value=1)
            yield NumberSchema(value=2)

    class Public(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.post("/api/public/v0/catalog")

    assert response.content == b'{"value":1}\n{"value":2}\n'


@pytest.mark.asyncio
async def test_another_module_cannot_reexport_sync_generator() -> None:
    @rest.query
    def stream_values() -> Iterator[int]:
        yield 3

    class Source(Facade):
        values: Callable[[], Iterator[int]] = stream_values

    async with Module(Source) as source:

        class Consumer(Facade):
            values: Callable[[], Iterator[int]]

            def __init__(self) -> None:
                self.values = source.values

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Consumer):
                pass
