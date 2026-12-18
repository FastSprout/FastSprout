"""Discover interface declarations without exposing them through a facade."""

import json
import sys
from collections.abc import Iterable
from pathlib import Path
from textwrap import dedent
from types import ModuleType

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction, ModuleSelection
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


def load_example(monkeypatch: pytest.MonkeyPatch, path: Path) -> ModuleType:
    namespace = ModuleType(path.stem)
    namespace.__file__ = str(path)
    monkeypatch.setitem(sys.modules, namespace.__name__, namespace)
    exec(
        compile(path.read_text(encoding="utf-8"), str(path), "exec"),
        vars(namespace),
    )
    return namespace


async def test_facade_module_exposes_private_actions_with_its_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "catalog_example.py").write_text(
        dedent("""
            from pydantic_settings import BaseSettings
            from typing import AsyncIterator
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            class Settings(BaseSettings):
                label: str = "default"

            class LabelSchema(BaseSchema):
                label: str

            @rest.get("/public")
            async def public(settings: Settings = Depends()) -> LabelSchema:
                return LabelSchema(label=settings.label)

            @rest.get("/private")
            async def private(settings: Settings = Depends()) -> LabelSchema:
                return LabelSchema(label=settings.label)

            @rest.get("/stream")
            async def stream(settings: Settings = Depends()) -> AsyncIterator[LabelSchema]:
                yield LabelSchema(label=settings.label)

            @rest.get("/public-stream")
            async def public_stream(settings: Settings = Depends()) -> AsyncIterator[LabelSchema]:
                yield LabelSchema(label=settings.label)

            @rest
            class PricesService:
                @rest.query
                async def label(self, settings: Settings = Depends()) -> LabelSchema:
                    return LabelSchema(label=settings.label)

            class CatalogFacade(Facade):
                label = staticmethod(public)
                streamed = staticmethod(public_stream)

                @property
                def optional(self) -> "Unavailable":
                    return None

            module = Module(CatalogFacade, Settings(label="catalog"))
        """),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    catalog = load_example(monkeypatch, tmp_path / "catalog_example.py")
    api = Rest()
    api.include(catalog.module)

    async with TestRest(api.asgi(Boot(api))) as client:
        for path in ("/public", "/private", "/prices"):
            response = await client.get(f"/api/catalog/v0{path}")
            assert response.status_code == 200
            assert response.json() == {"label": "catalog"}
        response = await client.get("/api/catalog/v0/stream")
        assert json.loads(response.text) == {"label": "catalog"}
        response = await client.get("/api/catalog/v0/public-stream")
        assert json.loads(response.text) == {"label": "catalog"}

    assert not hasattr(catalog.CatalogFacade, "private")
    assert not hasattr(catalog.CatalogFacade, "prices")


async def test_empty_facade_still_exposes_its_module_actions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "private_example.py").write_text(
        dedent("""
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            @rest.get("/status")
            async def status() -> int:
                return 1

            class CatalogFacade(Facade): ...
            catalog = Module(CatalogFacade)
        """),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    example = load_example(monkeypatch, tmp_path / "private_example.py")
    api = Rest()
    api.include(example.catalog)
    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/catalog/v0/status")).json() == 1


async def test_discovery_ignores_unrelated_dynamic_attributes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "dynamic_example.py").write_text(
        dedent("""
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            class Unrelated:
                def __init__(self):
                    self.__wrapped__ = self

                def __call__(self):
                    return None

                def __getattr__(self, name):
                    raise RuntimeError(f"unexpected lookup: {name}")

            unrelated = Unrelated()

            @rest.get("/status")
            async def status() -> int:
                return 1

            class CatalogFacade(Facade): ...
            catalog = Module(CatalogFacade)
        """),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    example = load_example(monkeypatch, tmp_path / "dynamic_example.py")
    api = Rest()
    api.include(example.catalog)
    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/catalog/v0/status")).json() == 1


async def test_facade_from_an_unloaded_python_module_still_activates() -> None:
    facade = type("OrphanFacade", (Facade,), {"__module__": "missing_module"})
    api = Rest()
    api.include(Module(facade))
    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/orphan/v0/status")).status_code == 404


async def test_adapters_share_private_services_and_one_activation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "shared_example.py").write_text(
        dedent("""
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            starts = []

            @rest
            class PricesService:
                @rest.query
                async def price(self) -> int:
                    return 12

            class CatalogFacade(Facade): ...

            def configure(injector):
                starts.append(injector)

            catalog = Module(CatalogFacade, configure=configure)
        """),
        encoding="utf-8",
    )
    example = load_example(monkeypatch, tmp_path / "shared_example.py")

    class Capture(ModuleSelection):
        actions: tuple[BoundAction, ...] = ()

        async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
            self.actions = tuple(actions)

    first, second = Capture(), Capture()
    first.include(example.catalog)
    second.include(example.catalog)
    await Boot(first, second).run()

    assert len(example.starts) == 1
    assert len(first.actions) == len(second.actions) == 1
    assert (
        first.actions[0].groups[0].identity
        == second.actions[0].groups[0].identity
    )


@pytest.mark.parametrize("custom_module", [False, True])
async def test_facade_module_rejects_an_ambiguous_action(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, custom_module: bool
) -> None:
    (tmp_path / "ambiguous_example.py").write_text(
        dedent("""
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module
            @rest.get("/stats")
            async def stats() -> int:
                return 1

            class CatalogFacade(Facade): ...
            class OrdersFacade(Facade): ...
            catalog = Module(CatalogFacade)

            class CustomModule:
                settings = None
                configure = None

                @property
                def facade(self):
                    return OrdersFacade

                def __help__(self):
                    return "Orders"

            orders = CustomModule() if {custom_module} else Module(OrdersFacade)
        """).replace("{custom_module}", str(custom_module)),
        encoding="utf-8",
    )
    example = load_example(monkeypatch, tmp_path / "ambiguous_example.py")
    api = Rest()
    api.include(example.catalog)
    app = api.asgi(Boot(api))

    with pytest.raises(FastSproutError, match=r"ambiguous.*stats"):
        async with app.router.lifespan_context(app):
            pass


async def test_facade_module_does_not_expose_another_modules_action(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "separate_example.py").write_text(
        dedent("""
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            @rest.get("/catalog")
            async def catalogue() -> int:
                return 1

            @rest.get("/orders")
            async def orders() -> int:
                return 2

            class CatalogFacade(Facade):
                catalogue = staticmethod(catalogue)

            class OrdersFacade(Facade):
                orders = staticmethod(orders)

            catalog = Module(CatalogFacade)
            orders_module = Module(OrdersFacade)
        """),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nversion = "0.1.0"\n', encoding="utf-8"
    )
    example = load_example(monkeypatch, tmp_path / "separate_example.py")
    api = Rest()
    api.include(example.catalog)

    async with TestRest(api.asgi(Boot(api))) as client:
        assert (await client.get("/api/catalog/v0/catalog")).json() == 1
        assert (await client.get("/api/catalog/v0/orders")).status_code == 404
