"""Render selected actions as NiceGUI forms."""

from functools import cache

from fastapi import FastAPI, Request
from nicegui import ui
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from fastsprout.core import SecretStr, ValidationError
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.endpoint import (
    Endpoint,
    endpoints,
)
from fastsprout.interfaces.common.implementation.inputs import (
    decode,
    needs_json,
    option_type,
)

from .. import web

__all__ = ["Web"]


def editors(endpoint: Endpoint) -> dict[str, ui.input]:
    model = endpoint.model
    fields: dict[str, ui.input] = {}
    if model:
        for name, field in model.model_fields.items():
            annotation = option_type(field.annotation)
            label = field.title or name.replace("_", " ").capitalize()
            if field.is_required():
                label += " *"
            fields[name] = ui.input(
                label,
                password=annotation is SecretStr,
                placeholder="JSON"
                if needs_json(annotation)
                else field.description,
            ).classes("w-full")

    return fields


async def run(endpoint: Endpoint, fields: dict[str, ui.input]) -> str:
    model = endpoint.model
    request = None
    if model:
        values = {
            name: decode(widget.value)
            if needs_json(model.model_fields[name].annotation)
            else widget.value
            for name, widget in fields.items()
            if widget.value
        }
        try:
            request = model.model_validate(values, by_name=True)
        except ValidationError as error:
            issue = error.errors()[0]
            location = ".".join(map(str, issue["loc"]))
            return f"{location}: {issue['msg']}" if location else issue["msg"]
    try:
        return (await endpoint.call(request)).decode()
    except Exception:
        return "Action failed"


def form(endpoint: Endpoint) -> None:
    with ui.card().classes("w-full max-w-xl"):
        ui.label(" / ".join(endpoint.path)).classes("text-lg font-medium")
        if endpoint.description:
            ui.label(endpoint.description)
        fields = editors(endpoint)

        async def submit() -> None:
            result.set_text(await run(endpoint, fields))

        ui.button("Run", on_click=submit)
        result = ui.label().classes("whitespace-pre-wrap")


def page(request: Request) -> None:
    for endpoint in request.state.fastsprout_endpoints:
        form(endpoint)


@cache
def host() -> FastAPI:
    # NiceGUI installs process-wide middleware. Keep module actions out of it.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    ui.run_with(app, root=page, title="FastSprout", show_welcome_message=False)
    return app


class Web:
    """Mount a NiceGUI page for @web actions."""

    def __init__(self, *, prefix: str = "/web") -> None:
        self.prefix = prefix

    def build_asgi(self, actions: tuple[BoundAction, ...]) -> FastAPI:
        selected = tuple(endpoints(actions, web, "web"))
        child = host()
        app = FastAPI(
            lifespan=child.router.lifespan_context,
            docs_url=None,
            redoc_url=None,
            openapi_url=None,
        )

        @app.middleware("http")
        async def attach(
            request: Request, call_next: RequestResponseEndpoint
        ) -> Response:
            request.state.fastsprout_endpoints = selected
            return await call_next(request)

        app.mount("/", child)
        return app
