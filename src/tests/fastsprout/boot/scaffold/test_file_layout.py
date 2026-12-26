"""Check file layout diagnostics in a generated project."""

from pathlib import Path

from .conftest import ModuleCase
from .test_quality import lint


def test_generated_project_checks_related_files(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    package = project / "src" / module_case.package / "domain"
    for suffix in ("schemas", "entities", "service"):
        (package / f"orders_{suffix}.py").write_text("")

    # when
    checked = lint(project, package / "orders_service.py")

    # then
    assert checked.returncode != 0
    assert "related-file-prefix" in checked.stdout


def test_generated_project_checks_declaration_files(
    project: Path, module_case: ModuleCase
) -> None:
    # given
    target = project / "src" / module_case.package / "domain" / "wrong.py"
    target.write_text(
        "from typing import TypeVar\n"
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.data.entity import BaseEntity\n"
        "LIMIT = 5\n"
        "T = TypeVar('T')\n"
        "class ItemSchema(BaseSchema): pass\n"
        "class ItemEntity(BaseEntity[int]): pass\n"
        "class ItemsService: pass\n"
    )

    # when
    checked = lint(project, target)

    # then
    assert checked.returncode != 0
    for symbol in (
        "constant-file",
        "type-file",
        "schema-file",
        "entity-file",
        "service-file",
    ):
        assert symbol in checked.stdout
