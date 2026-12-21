"""Run REST with `fastsprout boot run --application examples.boot.rest:modes --mode rest`."""

from fastsprout.boot.server import RestBoot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import FastAPI, Rest, rest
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


api = Rest(configure=configure)
api.include(Module.from_namespace(__name__))
modes = {"rest": RestBoot(api)}
