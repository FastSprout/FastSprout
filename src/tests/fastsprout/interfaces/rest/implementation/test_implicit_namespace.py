"""REST modules can use standard Python namespace packages."""

import importlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


@pytest.fixture(autouse=True)
def clear_namespace() -> Iterator[None]:
    yield
    for name in tuple(sys.modules):
        if name == "catalog_implicit" or name.startswith("catalog_implicit."):
            sys.modules.pop(name, None)


def load_actions() -> None:
    # The package is created in the test's temporary directory.
    importlib.import_module("catalog_implicit.actions")  # pylint: disable=lazy-import


def included_api() -> Rest:
    load_actions()
    api = Rest()
    api.include(Module.from_namespace("catalog_implicit"))
    return api


async def assert_items() -> None:
    api = included_api()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog-implicit/v3/items")
    assert response.json() == {"quantity": 42}


async def test_namespace_package_uses_project_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    make_package(tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "3.0"\n')

    monkeypatch.syspath_prepend(str(tmp_path))
    await assert_items()


def make_package(root: Path) -> Path:
    package = root / "catalog_implicit"
    package.mkdir()
    (package / "actions.py").write_text(
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ResultSchema(BaseSchema):\n    quantity: int\n"
        "@rest.get('/items')\n"
        "async def items() -> ResultSchema:\n"
        "    return ResultSchema(quantity=42)\n"
    )
    return package


def install_distribution(root: Path, distribution: str, file: str) -> None:
    info = root / f"{distribution}-3.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {distribution}\nVersion: 3.0\n"
    )
    (info / "RECORD").write_text(f"catalog_implicit/{file},,\n")


async def test_installed_namespace_uses_distribution_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    make_package(tmp_path)
    install_distribution(tmp_path, "catalog_implicit_project", "actions.py")
    monkeypatch.syspath_prepend(str(tmp_path))
    await assert_items()


async def test_unrelated_invalid_record_does_not_block_namespace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    make_package(tmp_path)
    install_distribution(tmp_path, "unrelated_package", "other.py")
    info = tmp_path / "unrelated_package-3.0.dist-info"
    (info / "RECORD").write_bytes(b"\xff")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "3.0"\n')
    monkeypatch.syspath_prepend(str(tmp_path))
    await assert_items()


async def test_shared_namespace_rejects_multiple_distributions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    package = make_package(tmp_path)
    (package / "other.py").write_text("")
    install_distribution(tmp_path, "catalog_implicit_first", "actions.py")
    install_distribution(tmp_path, "catalog_implicit_second", "other.py")
    monkeypatch.syspath_prepend(str(tmp_path))
    api = included_api()

    with pytest.raises(FastSproutError, match="Ambiguous distribution"):
        async with TestRest(api.asgi(Boot(api))):
            pass


async def test_editable_namespace_uses_distribution_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    make_package(tmp_path)
    install_distribution(tmp_path, "catalog_implicit_project", "actions.py")
    info = tmp_path / "catalog_implicit_project-3.0.dist-info"
    (info / "RECORD").write_text("")
    (info / "direct_url.json").write_text(
        json.dumps({"url": tmp_path.as_uri(), "dir_info": {"editable": True}})
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    await assert_items()


@pytest.mark.parametrize("owner", ["project", "missing", "distribution"])
async def test_namespace_rejects_roots_with_different_owners(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, owner: str
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    make_package(first)
    (second / "catalog_implicit").mkdir()
    if owner == "distribution":
        install_distribution(first, "catalog_implicit_project", "actions.py")
    else:
        (first / "pyproject.toml").write_text('[project]\nversion = "3.0"\n')
        if owner == "project":
            (second / "pyproject.toml").write_text(
                '[project]\nversion = "3.0"\n'
            )
    for root in (first, second):
        monkeypatch.syspath_prepend(str(root))
    api = included_api()

    message = (
        "Ambiguous distribution"
        if owner == "distribution"
        else "Ambiguous project"
    )
    with pytest.raises(FastSproutError, match=message):
        async with TestRest(api.asgi(Boot(api))):
            pass
