"""Generate the implementation files for an OpenAPI-backed module."""

from pathlib import Path
from textwrap import indent

from fastsprout.core import FastSproutError, TypeAdapter, ValidationError

from .models import Document, Operation, Parameter
from .render import Renderer

__all__ = ["openapi_files"]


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


def openapi_files(source: Path, package: str, name: str) -> dict[str, str]:
    try:
        renderer = render(Document.model_validate_json(source.read_bytes()))
    except ValidationError as error:
        raise FastSproutError(f"Invalid OpenAPI document: {error}") from error
    root = f"src/{package}"
    schemas = "\n\n".join(renderer.models.values())
    rebuild = "\n".join(f"{key}.model_rebuild()" for key in renderer.models)
    actions = indent("\n\n".join(renderer.actions.values()), "    ")
    return {
        "README.md": f"# {name}\n\nRun `fastsprout boot run --application {package}.boot:boot` after installing the runtime extra. Replace the HTTP 501 stubs in `actions/service.py`.\n",
        f"{root}/__init__.py": f"from .facade import {name}Facade\n__all__ = ['{name}Facade']\n",
        f"{root}/py.typed": "",
        f"{root}/domain/__init__.py": "",
        f"{root}/settings/__init__.py": f"""from fastsprout.modular import BaseSettings
__all__ = ["{name}Settings"]
class {name}Settings(BaseSettings): pass
""",
        f"{root}/facade/__init__.py": f"""from fastsprout.modular import Facade
from ..settings import {name}Settings
__all__ = ["{name}Facade","{name}Settings"]
class {name}Facade(Facade): pass
""",
        f"{root}/contracts/__init__.py": "",
        f"{root}/contracts/schemas.py": f"""from typing import Annotated
from fastsprout.core import BaseSchema, PydanticField
from fastsprout.interfaces.rest import Body, Path, Query
__all__ = {list(renderer.models)!r}
{schemas}
{rebuild}
""",
        f"{root}/actions/__init__.py": "",
        f"{root}/actions/service.py": f"""from fastsprout.interfaces.common import all_in
from fastsprout.interfaces.rest import rest, HTTPException
from ..contracts import schemas
__all__ = ["{name}Service"]
@all_in
class {name}Service:
{actions}
""",
        f"{root}/module.py": f"""from fastsprout.modular import Module
from .actions import service as service
from .facade import {name}Facade
from .settings import {name}Settings
__all__ = ["module"]
module: Module[{name}Facade, type[{name}Settings]] = Module({name}Facade, {name}Settings)
""",
        f"{root}/boot.py": """from fastsprout.boot import Boot
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.rest import REST
from .module import module
__all__ = ["boot"]
boot: Boot = Boot(Network(REST()), modules=(module,))
""",
        "src/tests/__init__.py": "",
        "src/tests/test_operations.py": f"""from pytest import raises
from fastsprout.interfaces.rest import HTTPException
from {package}.boot import boot
from {package}.actions.service import {name}Service
from {package}.contracts import schemas

async def test_unimplemented_operations() -> None:
    assert boot.adapters
    service = {name}Service()
{"\n".join(renderer.tests)}
""",
    }
