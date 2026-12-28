"""Generate the implementation files for an OpenAPI-backed module."""

from pathlib import Path
from textwrap import indent

from fastsprout.core import FastSproutError, TypeAdapter, ValidationError

from ..service import ServiceSource
from .models import Document, Operation, Parameter
from .render import Renderer

__all__ = ["openapi_service"]


def render(document: Document) -> Renderer:
    schemas = TypeAdapter(dict[str, object]).validate_python(
        document.components.get("schemas", {})
    )
    renderer = Renderer(schemas)
    render_paths(document, renderer)
    if not renderer.actions:
        raise FastSproutError("No OpenAPI operations found")
    return renderer


def render_paths(document: Document, renderer: Renderer) -> None:
    for path, methods in document.paths.items():
        params = TypeAdapter(list[Parameter]).validate_python(
            methods.get("parameters", [])
        )
        for method, operation in methods.items():
            if isinstance(operation, Operation):
                renderer.action(method, path, operation, params)
            elif method not in {"parameters", "summary", "description"}:
                raise FastSproutError(f"Invalid operation {method} {path}")


def openapi_service(source: Path, name: str) -> ServiceSource:
    try:
        renderer = render(Document.model_validate_json(source.read_bytes()))
    except ValidationError as error:
        raise FastSproutError(f"Invalid OpenAPI document: {error}") from error
    schemas = "\n\n".join(renderer.models.values())
    rebuild = "\n".join(f"{key}.model_rebuild()" for key in renderer.models)
    actions = indent("\n\n".join(renderer.actions.values()), "    ")
    return ServiceSource(
        "rest",
        f"""from typing import Annotated
from fastsprout.core import BaseSchema, PydanticField
from fastsprout.interfaces.rest import Body, Path, Query
__all__ = {list(renderer.models)!r}
{schemas}
{rebuild}
""",
        f"""from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.rest import rest, HTTPException
from ..contracts import schemas
__all__ = ["{name}Service"]
@all_in
class {name}Service:
{actions}
""",
        f"""from pytest import raises
from fastsprout.interfaces.rest import HTTPException
from {{package}}.actions.service import {name}Service
from {{package}}.contracts import schemas

async def test_unimplemented_operations() -> None:
    service = {name}Service()
{"\n".join(renderer.tests)}
""",
    )
