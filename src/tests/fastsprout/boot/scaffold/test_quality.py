"""Check facade diagnostics through a generated project's own configuration."""

import os
import subprocess
import sys
from pathlib import Path

from .conftest import ModuleCase


def lint(project: Path, target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pylint", "--persistent=n", str(target)],
        cwd=project,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(map(str, (project, project / "src"))),
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_facade_and_naming_checks(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    metadata = project / f"{module_case.package}-0.1.0.dist-info"
    metadata.mkdir()
    (metadata / "entry_points.txt").write_text(
        "[fastsprout.modules]\n"
        f"module = {module_case.package}.facade:{module_case.facade}\n"
    )
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        f"    from {module_case.package}.facade import PriceRequest\n"
        f"    from {module_case.package}.facade import Depends\n"
        "from typing import Protocol\n"
        "from fastsprout.core import BaseSchema\n"
        "class Pricing(Protocol): pass\n"
        "class Price(BaseSchema): pass\n"
        "from typing import Any\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert checked.returncode == 18, checked.stdout + checked.stderr
    assert ":4:4: C9503: Depends is not exported" in checked.stdout
    assert "PriceRequest is not exported" not in checked.stdout
    assert ":7:0: C9523:" in checked.stdout
    assert ":8:0: C9524:" in checked.stdout
    assert ":9:0: E9526:" in checked.stdout


def test_datas_declaration_check(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/services.py"
    target.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.actions import DataS\n"
        "@rest.datas(operations={'list'})\n"
        "class BooksService(DataS[BookEntity]): pass\n"
        "@rest.datas\n"
        "class InvalidService: pass\n"
        "@rest.datas(operations={'get'})\n"
        "@rest.datas(operations={'list'})\n"
        "class DuplicateService(DataS[BookEntity]): pass\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert checked.returncode == 16, checked.stdout + checked.stderr
    assert ":6:0: C9526:" in checked.stdout
    assert ":9:0: C9526:" in checked.stdout
    assert "once per interface on 'DuplicateService'" in checked.stdout
    assert "BooksService" not in checked.stdout


def test_generated_project_checks_reserved_bulk_routes(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "@rest\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    @rest.post('/books/bulk')\n"
        "    async def duplicate(self): pass\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":7:4: E9528:" in checked.stdout


def test_generated_project_checks_datas_chunk_size(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "DataS.options(chunk_size=0)\n"
        "DataS.options(chunk_size=500)\n"
        "DataS.options(chunk_size=-1)\n"
        "class BooksService: pass\n"
        "class ConfiguredService(DataS[BookEntity]):\n"
        "    chunk_size = 0\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":4:25: E9529:" in checked.stdout
    assert ":6:25: E9529:" in checked.stdout
    assert ":9:17: E9529:" in checked.stdout
    assert ":5:" not in checked.stdout


def test_generated_project_checks_rest_selection_target(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.datas(operations={'get'})\n"
        "class PricesService: pass\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":2:1: E9535:" in checked.stdout


def test_generated_project_checks_datas_operations(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "class BookEntity: pass\n"
        "DataS.options(operations={'wrong'})\n"
        "DataS.options(operations={'get'})\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    operations = {'wrong'}\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":3:25: E9530:" in checked.stdout
    assert ":6:17: E9530:" in checked.stdout
    assert ":4:" not in checked.stdout


def test_generated_project_checks_datas_dependencies(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.core import Depends\n"
        "class BookEntity: pass\n"
        "def check(): pass\n"
        "DataS.options(dependencies=[check])\n"
        "DataS.options(dependencies=[Depends(check)])\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    dependencies = [check]\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":5:27: E9531:" in checked.stdout
    assert ":8:19: E9531:" in checked.stdout
    assert ":6:" not in checked.stdout


def test_generated_project_checks_datas_page_schema(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS, Page\n"
        "class BookEntity: pass\n"
        "DataS.options(page=str)\n"
        "DataS.options(page=Page[BookEntity])\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    page_schema = str\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert ":3:19: E9532:" in checked.stdout
    assert ":6:18: E9532:" in checked.stdout
    assert ":4:" not in checked.stdout


def test_generated_project_checks_datas_joins(
    project: Path, module_case: ModuleCase
) -> None:
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "class BookEntity: pass\n"
        "DataS.options(joins=[42])\n"
        "DataS.options(joins=())\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    joins = [42]\n"
    )

    checked = lint(project, target)

    assert ":3:20: E9533:" in checked.stdout
    assert ":6:12: E9533:" in checked.stdout
    assert ":4:" not in checked.stdout


def test_generated_project_accepts_dependency_markers(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.core import Context, Depends\n"
        "def valid(context=Context(), dependency=Depends()): pass\n"
        "def invalid(value=build()): pass\n"
    )

    # when
    checked = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--select=B008",
            "--output-format=concise",
            str(target),
        ],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
    )

    # then
    assert checked.returncode == 1, checked.stdout + checked.stderr
    assert ":3:19: B008" in checked.stdout
    assert checked.stdout.count("B008") == 1


def test_generated_project_checks_datas_schemas(
    project: Path, module_case: ModuleCase
) -> None:
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.core import BaseSchema\n"
        "class BookEntity: pass\n"
        "class BookInput(BaseSchema): pass\n"
        "DataS.options(patch_schema=str)\n"
        "DataS.options(patch_schema=BookInput)\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    create_schema = int\n"
    )

    checked = lint(project, target)

    assert ":5:27: E9534:" in checked.stdout
    assert ":8:20: E9534:" in checked.stdout
    assert ":6:" not in checked.stdout
