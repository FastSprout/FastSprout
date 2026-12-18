"""Discover already loaded actions in facade-free packages."""

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path
from textwrap import dedent
from types import ModuleType

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


@pytest.fixture(autouse=True)
def clear_catalog() -> Iterator[None]:
    yield
    for name in tuple(sys.modules):
        if name in {
            "catalog_namespace",
            "catalog_external_dependency",
        } or name.startswith(
            ("catalog_namespace.", "catalog_external_dependency.")
        ):
            sys.modules.pop(name, None)


def catalog_package(tmp_path: Path, declaration: str = "") -> None:
    package = tmp_path / "catalog_namespace"
    package.mkdir()
    (package / "__init__.py").write_text(
        "from .settings import Settings\nfrom . import actions\n"
    )
    (package / "settings.py").write_text(
        "from pydantic_settings import BaseSettings\n"
        "class Settings(BaseSettings):\n    quantity: int = 1\n"
    )
    (package / "actions.py").write_text(
        dedent("""
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from .settings import Settings

            class ResultSchema(BaseSchema):
                quantity: int

            @rest.get('/items')
            async def items(settings: Settings = Depends()) -> ResultSchema:
                return ResultSchema(quantity=settings.quantity)

            @rest
            class PricesService:
                @rest.query
                async def price(self, settings: Settings = Depends()) -> ResultSchema:
                    return ResultSchema(quantity=settings.quantity)
        """)
        + declaration
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "3.0"\n')


def load_catalog() -> ModuleType:
    # The package is created in the test's temporary directory.
    return importlib.import_module("catalog_namespace")  # pylint: disable=lazy-import


async def test_package_actions_use_module_settings_and_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    package = load_catalog()
    outsider = ModuleType("catalog_namespace.outside")
    outsider.__file__ = str(tmp_path / "outside.py")
    exec(
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ResultSchema(BaseSchema):\n    quantity: int\n"
        "@rest.get('/outside')\n"
        "async def outside() -> ResultSchema:\n    return ResultSchema(quantity=9)\n",
        vars(outsider),
    )
    monkeypatch.setitem(sys.modules, outsider.__name__, outsider)
    api = Rest()
    api.include(
        Module.from_namespace(package.__name__, package.Settings(quantity=42))
    )

    async with TestRest(api.asgi(Boot(api))) as client:
        items = await client.get("/api/catalog-namespace/v3/items")
        price = await client.get("/api/catalog-namespace/v3/prices")
        outside = await client.get("/api/catalog-namespace/v3/outside")
    assert items.json() == {"quantity": 42}
    assert price.json() == {"quantity": 42}
    assert outside.status_code == 404


@pytest.mark.parametrize(
    "declaration",
    [
        "\nfrom fastsprout.modular import Facade, Module\n"
        "class InternalFacade(Facade): ...\nmodule = Module(InternalFacade)\n",
        "\nfrom fastsprout.modular import Module\n"
        "module = Module.from_namespace(__name__)\n",
    ],
)
async def test_package_does_not_expose_an_independent_child_module(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, declaration: str
) -> None:
    catalog_package(tmp_path, declaration)
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("catalog_namespace"))
    app = api.asgi(Boot(api))

    async with TestRest(app) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.status_code == 404


async def test_package_rejects_overlapping_selected_namespaces(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(
        Module.from_namespace("catalog_namespace"),
        Module.from_namespace("catalog_namespace.actions"),
    )
    app = api.asgi(Boot(api))

    with pytest.raises(FastSproutError, match="Overlapping module namespaces"):
        async with app.router.lifespan_context(app):
            pass


async def test_package_does_not_expose_a_selected_facades_action_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(
        tmp_path,
        "\nfrom fastsprout.modular import Facade\n"
        "class InternalFacade(Facade): ...\n",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    package = load_catalog()
    api = Rest()
    api.include(
        Module.from_namespace("catalog_namespace"),
        Module(package.actions.InternalFacade),
    )
    app = api.asgi(Boot(api))

    async with TestRest(app) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.status_code == 404


@pytest.mark.parametrize("namespace", [False, True])
async def test_package_allows_an_imported_module(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, namespace: bool
) -> None:
    catalog_package(tmp_path)
    (tmp_path / "catalog_external_dependency.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class DependencyFacade(Facade): ...\n"
        + (
            "module = Module.from_namespace(__name__)\n"
            if namespace
            else "module = Module(DependencyFacade)\n"
        )
    )
    with (tmp_path / "catalog_namespace" / "__init__.py").open("a") as source:
        source.write(
            "from catalog_external_dependency import module as dependency\n"
        )
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("catalog_namespace"))

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.json() == {"quantity": 1}


async def test_package_does_not_expose_a_locally_declared_external_facade(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(tmp_path)
    (tmp_path / "catalog_external_dependency.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class DependencyFacade(Facade): ...\n"
        "module = Module(DependencyFacade)\n"
    )
    with (tmp_path / "catalog_namespace" / "__init__.py").open("a") as source:
        source.write(
            "from fastsprout.modular import Module\n"
            "from catalog_external_dependency import DependencyFacade, module\n"
            "other = Module(DependencyFacade)\n"
        )
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("catalog_namespace"))
    app = api.asgi(Boot(api))

    async with TestRest(app) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.status_code == 404


async def test_package_allows_an_imported_module_with_a_separate_facade(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(tmp_path)
    dependency = tmp_path / "catalog_external_dependency"
    dependency.mkdir()
    (dependency / "facade.py").write_text(
        "from fastsprout.modular import Facade\n"
        "class DependencyFacade(Facade): ...\n"
    )
    (dependency / "__init__.py").write_text(
        "from fastsprout.modular import Module\n"
        "from .facade import DependencyFacade\n"
        "module = Module(DependencyFacade)\n"
    )
    with (tmp_path / "catalog_namespace" / "__init__.py").open("a") as source:
        source.write(
            "from catalog_external_dependency import module as dependency\n"
        )
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("catalog_namespace"))

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.json() == {"quantity": 1}


async def test_parent_reexport_does_not_expose_a_local_module(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog_package(
        tmp_path,
        "\nfrom fastsprout.modular import Module\n"
        "from .facade import DependencyFacade\n"
        "other = Module(DependencyFacade)\n",
    )
    package = tmp_path / "catalog_namespace"
    (package / "facade.py").write_text(
        "from fastsprout.modular import Facade\n"
        "class DependencyFacade(Facade): ...\n"
    )
    with (package / "__init__.py").open("a") as source:
        source.write("from .actions import other\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("catalog_namespace.actions"))
    app = api.asgi(Boot(api))

    async with TestRest(app) as client:
        response = await client.get("/api/catalog-namespace-actions/v3/items")
    assert response.status_code == 404


@pytest.mark.parametrize("duplicate", [False, True])
async def test_package_recognizes_its_own_declaration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, duplicate: bool
) -> None:
    catalog_package(tmp_path)
    with (tmp_path / "catalog_namespace" / "__init__.py").open("a") as source:
        source.write(
            "from fastsprout.modular import Module\n"
            "module = Module.from_namespace(__name__)\n"
        )
        if duplicate:
            source.write("other = Module.from_namespace(__name__)\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    package = load_catalog()
    api = Rest()
    api.include(package.module)
    app = api.asgi(Boot(api))

    if duplicate:
        async with TestRest(app) as client:
            response = await client.get("/api/catalog-namespace/v3/items")
        assert response.status_code == 404
        return
    async with TestRest(app) as client:
        response = await client.get("/api/catalog-namespace/v3/items")
    assert response.json() == {"quantity": 1}
