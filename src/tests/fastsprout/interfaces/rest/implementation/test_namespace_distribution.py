"""Use installed package metadata for facade-free modules."""

import json
import sys
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module
from fastsprout.modular.implementation.package_discovery import (
    namespace_distribution,
)
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize("editable", [False, True])
async def test_namespace_uses_its_installed_distribution_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, editable: bool
) -> None:
    package = tmp_path / "inventory_version"
    package.mkdir()
    (package / "__init__.py").write_text(
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ResultSchema(BaseSchema):\n    quantity: int\n"
        "@rest.get('/items')\n"
        "async def items() -> ResultSchema:\n    return ResultSchema(quantity=12)\n"
    )
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "2.0"\n')
    info = tmp_path / "inventory_version-4.2.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: inventory-version\nVersion: 4.2\n"
    )
    if not editable:
        (info / "top_level.txt").write_text("inventory_version\n")
    (info / "RECORD").write_text(
        "inventory_version/__init__.py,,\n" if not editable else "finder.py,,\n"
    )
    if editable:
        (info / "direct_url.json").write_text(
            json.dumps(
                {"url": tmp_path.as_uri(), "dir_info": {"editable": True}}
            )
        )
    else:
        other = tmp_path / "other-9.0.dist-info"
        other.mkdir()
        (other / "METADATA").write_text(
            "Metadata-Version: 2.1\nName: other\nVersion: 9.0\n"
        )
        (other / "top_level.txt").write_bytes(b"\xff")
        (other / "RECORD").write_bytes(b"\xff")
        (other / "direct_url.json").write_text(
            json.dumps(
                {"url": tmp_path.as_uri(), "dir_info": {"editable": True}}
            )
        )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        api = Rest()
        api.include(Module.from_namespace("inventory_version"))
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/inventory-version/v4/items")
        assert response.json() == {"quantity": 12}
    finally:
        sys.modules.pop("inventory_version", None)


def test_namespace_without_a_source_file_has_no_distribution() -> None:
    assert namespace_distribution(ModuleType("no_source")) is None


async def test_installed_module_run_as_main_uses_distribution_version(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    package = tmp_path / "inventory_main"
    package.mkdir()
    script = package / "__main__.py"
    script.write_text("")
    info = tmp_path / "inventory_main-4.2.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: inventory-main\nVersion: 4.2\n"
    )
    (info / "top_level.txt").write_text("inventory_main\n")
    (info / "RECORD").write_text("inventory_main/__main__.py,,\n")
    namespace = ModuleType("__main__")
    namespace.__file__ = str(script)
    namespace.__spec__ = ModuleSpec("inventory_main.__main__", loader=None)
    exec(
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class ResultSchema(BaseSchema):\n    quantity: int\n"
        "@rest.get('/items')\n"
        "async def items() -> ResultSchema:\n    return ResultSchema(quantity=12)\n",
        vars(namespace),
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setitem(sys.modules, "__main__", namespace)
    api = Rest()
    api.include(Module.from_namespace("__main__"))

    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/inventory-main/v4/items")
    assert response.json() == {"quantity": 12}


def test_namespace_ignores_unrelated_distributions_with_bad_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    info = tmp_path / "unrelated-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: unrelated\nVersion: 1.0\n"
    )
    (info / "top_level.txt").write_text("unrelated_namespace\n")
    (info / "direct_url.json").write_text("{")
    namespace = ModuleType("unrelated_namespace")
    namespace.__file__ = str(tmp_path / "unrelated_namespace.py")
    monkeypatch.syspath_prepend(str(tmp_path))

    assert namespace_distribution(namespace) is None


def test_namespace_rejects_multiple_distributions_owning_its_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    namespace = ModuleType("shared_namespace")
    namespace.__file__ = str(tmp_path / "shared_namespace.py")
    (tmp_path / "shared_namespace.py").write_text("")
    for name in ("first", "second"):
        info = tmp_path / f"{name}-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n"
        )
        (info / "top_level.txt").write_text("shared_namespace\n")
        (info / "RECORD").write_text("shared_namespace.py,,\n")
    monkeypatch.syspath_prepend(str(tmp_path))

    with pytest.raises(FastSproutError, match="Ambiguous distribution"):
        namespace_distribution(namespace)
