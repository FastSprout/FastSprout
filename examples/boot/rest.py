"""Run REST with `fastsprout boot run --application examples.boot.rest:boot`."""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.rest import REST, FastAPI, rest
from fastsprout.modular import Module


class GreetingSchema(BaseSchema):
    message: str


@rest.query
async def greeting() -> GreetingSchema:
    return GreetingSchema(message="Hello, FastSprout!")


async def health() -> dict[str, str]:
    return {"status": "ok"}


def configure(app: FastAPI) -> None:
    app.add_api_route("/health", health)


api = REST(configure=configure)
network = Network(api)
boot = Boot(network, modules=(Module.from_namespace(__name__),))
