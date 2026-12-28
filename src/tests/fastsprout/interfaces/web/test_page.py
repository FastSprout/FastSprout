"""Serve NiceGUI through the same HTTP lifespan as other mounts."""

import pytest
from httpx import ASGITransport, AsyncClient
from nicegui.testing import User

import fastsprout.interfaces.web as web_package
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError, PositiveInt
from fastsprout.interfaces.common import BoundAction, Network
from fastsprout.interfaces.web import Web, web
from fastsprout.modular import Module


class OrderSchema(BaseSchema):
    quantity: PositiveInt
    tags: list[str]


@web
async def quote(request: OrderSchema) -> OrderSchema:
    """Check stock."""
    if request.quantity == 9:
        raise FastSproutError("private details")
    return request


async def test_page() -> None:
    network = Network(Web(prefix="/shop"))
    boot = Boot(network, modules=(Module.from_namespace(__name__),))
    app = network.asgi(boot)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client,
    ):
        user = User(client)
        await user.open("/shop/")
        await user.should_see("Check stock.")
        user.find("Run").click()
        await user.should_see("quantity: Field required")
        user.find("Quantity *").type("2")
        user.find("Tags *").type('["blue","small"]')
        user.find("Run").click()
        await user.should_see('{"quantity":2,"tags":["blue","small"]}')

        user.find("Quantity *").clear().type("9")
        user.find("Run").click()
        await user.should_see("Action failed")
        await user.should_not_see("private details")


def test_registration() -> None:
    assert not hasattr(web_package, "unknown")
    item = BoundAction(quote, "quote", (), (web,))
    private = BoundAction(quote, "quote", (), ())
    with pytest.raises(FastSproutError, match="Duplicate action path"):
        Web().build_asgi((private, item, item))
