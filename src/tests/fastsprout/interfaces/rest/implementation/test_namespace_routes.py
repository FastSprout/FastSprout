"""Publish the actions declared by a module without requiring a facade."""

import sys
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class ItemSchema(BaseSchema):
    name: str


@rest.get("/foreign")
async def foreign_action() -> ItemSchema:
    return ItemSchema(name="foreign")


async def test_namespace_uses_package_name_and_only_its_actions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    namespace = ModuleType("__main__")
    namespace.__spec__ = ModuleSpec("catalog.__main__", loader=None)
    namespace.__file__ = str(tmp_path / "__main__.py")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    vars(namespace).update(foreign_action=foreign_action, ItemSchema=ItemSchema)
    exec(
        "from fastsprout.actions import Action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.get('/items')\n"
        "def items() -> ItemSchema:\n"
        "    return ItemSchema(name='catalog')\n"
        "class Echo(Action[ItemSchema, ItemSchema]):\n"
        "    async def __call__(self, request: ItemSchema) -> ItemSchema:\n"
        "        return request\n"
        "echo = rest.post('/echo')(Echo())\n"
        "@rest\n"
        "class LabelsService:\n"
        "    __slots__ = ()\n"
        "    @rest.query\n"
        "    async def read(self) -> ItemSchema:\n"
        "        return ItemSchema(name='label')\n",
        vars(namespace),
    )
    monkeypatch.setitem(sys.modules, "__main__", namespace)

    api = Rest()
    api.include(Module.from_namespace("__main__"))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/items")
        assert response.json() == {"name": "catalog"}
        payload = {"name": "book"}
        assert (
            await client.post("/api/catalog/v0/echo", json=payload)
        ).json() == payload
        assert (await client.get("/api/catalog/v0/foreign")).status_code == 404
        assert (await client.get("/api/catalog/v0/labels")).json() == {
            "name": "label"
        }


@rest
class ItemsService:
    @rest.query
    async def items(self) -> ItemSchema:
        return ItemSchema(name="items")


async def test_namespace_rejects_an_incompatible_group_provider() -> None:
    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[ItemsService] = lambda: "wrong type"

    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match="ItemsService returned str"):
        async with app.router.lifespan_context(app):
            pass


async def test_main_namespace_uses_its_script_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    namespace = ModuleType("__main__")
    namespace.__file__ = str(tmp_path / "catalog.py")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    exec(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.get('/status')\n"
        "async def status() -> int: return 1\n",
        vars(namespace),
    )
    monkeypatch.setitem(sys.modules, "__main__", namespace)
    api = Rest()
    api.include(Module.from_namespace("__main__"))
    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/catalog/v0/status")).json() == 1
