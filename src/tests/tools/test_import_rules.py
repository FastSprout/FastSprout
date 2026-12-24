from pathlib import Path

import pytest

from fastsprout.dev.rules.imports import allowed_import

from .test_pylint import lint


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "import asyncio\nfrom typing import Annotated\nimport fastsprout.core\n",
            [],
        ),
        ("import asyncio, pathlib as p\n", [("disallowed-import", 1)]),
        (
            "from fastapi import UploadFile\n",
            [("disallowed-import", 1)],
        ),
        ("import pydantic as validation\n", [("disallowed-import", 1)]),
        ("from uuid import UUID\n", [("disallowed-import", 1)]),
        (
            "from service_a.facade import ServiceAFacade\n",
            [("disallowed-import", 1)],
        ),
        (
            "from fastsprout.core import PositiveInt\n"
            "from fastsprout.interfaces.rest import UploadFile\n",
            [],
        ),
        ("import fastsprout_other\n", [("disallowed-import", 1)]),
        ("from . import common\n", [("disallowed-import", 1)]),
        ("from ... import common\n", [("disallowed-import", 1)]),
    ],
)
def test_only_supported_modules_are_allowed(
    tmp_path: Path, source: str, expected: list[tuple[str, int]]
) -> None:
    path = tmp_path / "sample.py"
    path.write_text(source)
    assert lint(path, "--disable=all", "--enable=disallowed-import") == expected


def test_relative_import_in_fastsprout(tmp_path: Path) -> None:
    package = tmp_path / "fastsprout"
    package.mkdir()
    (package / "__init__.py").touch()
    path = package / "sample.py"
    path.write_text("from . import core\n")
    assert lint(path, "--disable=all", "--enable=disallowed-import") == []


def test_relative_import_in_application_package(tmp_path: Path) -> None:
    # given
    package = tmp_path / "catalog"
    package.mkdir()
    (package / "__init__.py").touch()
    source = package / "sample.py"
    source.write_text("from . import common\n")

    # when
    messages = lint(source, "--disable=all", "--enable=disallowed-import")

    # then
    assert messages == []


def test_sibling_example_import_is_allowed(tmp_path: Path) -> None:
    (tmp_path / "common.py").write_text("value = 1\n")
    path = tmp_path / "sample.py"
    path.write_text("from common import value\nimport other\n")

    assert lint(path, "--disable=all", "--enable=disallowed-import") == [
        ("disallowed-import", 2)
    ]


def test_project_and_installed_module_imports_are_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'catalog'\n")
    package = tmp_path / "src" / "catalog" / "facade"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    tests = tmp_path / "src" / "tests"
    tests.mkdir()
    source = tests / "sample.py"
    source.write_text(
        "from catalog.facade import Catalog\n"
        "from billing.facade import Billing\n"
        "from fastapi import Request\n"
    )
    metadata = tmp_path / "installed" / "billing-0.1.0.dist-info"
    metadata.mkdir(parents=True)
    (metadata / "METADATA").write_text("Name: billing\nVersion: 0.1.0\n")
    (metadata / "entry_points.txt").write_text(
        "[fastsprout.modules]\nbilling = billing.facade:Billing\n"
    )
    monkeypatch.syspath_prepend(str(metadata.parent))

    # when
    messages = lint(source, "--disable=all", "--enable=disallowed-import")

    # then
    assert messages == [("disallowed-import", 3)]


def test_native_rest_dependency_is_allowed_only_in_its_layer(
    tmp_path: Path,
) -> None:
    package = tmp_path
    for part in ("fastsprout", "interfaces", "rest"):
        package = package / part
        package.mkdir()
        (package / "__init__.py").touch()
    path = package / "route.py"
    path.write_text(
        "from fastapi import APIRouter\nfrom inspect import signature\n"
        "import requests\n"
    )
    assert lint(path, "--disable=all", "--enable=disallowed-import") == [
        ("disallowed-import", 3)
    ]


@pytest.mark.parametrize(
    ("module", "allowed"),
    [
        ("fastsprout.interfaces.rest.implementation.execution", False),
        ("fastsprout.interfaces.rest.implementation.routes", False),
        ("examples.interfaces.rest.request", False),
    ],
)
def test_settings_import_is_forbidden_in_rest_implementation_and_examples(
    module: str, allowed: bool
) -> None:
    assert allowed_import(module, "pydantic_settings") is allowed


def test_settings_export_dependencies_are_local_to_the_exporter() -> None:
    for dependency in ("pydantic", "pydantic_settings_export"):
        assert allowed_import(
            "fastsprout.boot.implementation.settings_export", dependency
        )
        assert not allowed_import(
            "fastsprout.boot.implementation.runtime", dependency
        )
        assert not allowed_import("examples.modular.main", dependency)


def test_source_graph_dependency_is_local_to_the_analyzer() -> None:
    assert allowed_import(
        "fastsprout.boot.implementation.source_graph", "grimp"
    )
    assert allowed_import(
        "fastsprout.boot.implementation.single_module_graph", "grimp"
    )
    assert not allowed_import("fastsprout.boot.implementation.runtime", "grimp")
    assert not allowed_import("examples.modular.main", "grimp")


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from typing import Any\n", [("explicit-any", 1)]),
        (
            "from typing_extensions import Any as Unknown\n",
            [("explicit-any", 1)],
        ),
        ("import typing as t\nx: list[t.Any]\n", [("explicit-any", 2)]),
        (
            "import typing_extensions\nx: typing_extensions.Any\n",
            [("explicit-any", 2)],
        ),
        ("import typing\nis_untyped = object is typing.Any\n", []),
        ("class Example:\n    Any = object\nx: Example.Any\n", []),
    ],
)
def test_any_is_rejected(
    tmp_path: Path, source: str, expected: list[tuple[str, int]]
) -> None:
    path = tmp_path / "sample.py"
    path.write_text(source)
    assert lint(path, "--disable=all", "--enable=explicit-any") == expected


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("if True:\n    import os\n", "local-import"),
        ("def load():\n    from os import path\n", "local-import"),
        (
            "import importlib\nimportlib.import_module('os')\n",
            "lazy-import",
        ),
        ("__import__('os')\n", "lazy-import"),
        (
            "from importlib import import_module as load\nload('fastapi')\n",
            "lazy-import",
        ),
    ],
)
def test_local_and_lazy_imports_are_rejected(
    tmp_path: Path, source: str, message: str
) -> None:
    path = tmp_path / "sample.py"
    path.write_text(source)
    assert [
        symbol
        for symbol, _ in lint(path, "--disable=all", f"--enable={message}")
    ] == [message]


def test_type_import_is_allowed_at_module_level(tmp_path: Path) -> None:
    path = tmp_path / "sample.py"
    path.write_text(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    from fastsprout.core import Schema\n"
        "else:\n    from fastsprout.core import Depends\n"
    )

    assert lint(path, "--disable=all", "--enable=local-import") == [
        ("local-import", 5)
    ]


def test_pylint_implementation_imports_its_dependencies(tmp_path: Path) -> None:
    package = tmp_path / "fastsprout" / "dev" / "rules"
    package.mkdir(parents=True)
    (package.parent.parent / "__init__.py").touch()
    (package.parent / "__init__.py").touch()
    (package / "__init__.py").touch()
    path = package / "checker.py"
    path.write_text(
        "from pathlib import Path\n"
        "import astroid.nodes as nodes\n"
        "from pylint.checkers import BaseChecker\n"
        "import requests\n"
    )

    assert lint(path, "--disable=all", "--enable=disallowed-import") == [
        ("disallowed-import", 4)
    ]
