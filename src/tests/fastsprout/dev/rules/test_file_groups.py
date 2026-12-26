"""Check related module names through the packaged Pylint plugin."""

from pathlib import Path
from unittest.mock import patch

import astroid.nodes as nodes
import pytest
from pylint.lint import PyLinter

from fastsprout.dev.rules.file_groups import FileGroupsChecker
from tests.tools.test_pylint import lint


@pytest.mark.parametrize("test_prefix", ["", "test_", "base_test_"])
def test_related_files_are_grouped(package: Path, test_prefix: str) -> None:
    # given
    for suffix in ("schemas", "entities", "service"):
        (package / f"{test_prefix}orders_{suffix}.py").write_text("")
    target = package / f"{test_prefix}orders_service.py"

    # when
    diagnostics = lint(target, "--disable=all", "--enable=related-file-prefix")

    # then
    assert diagnostics == [("related-file-prefix", 1)]


def test_unrelated_files_are_not_grouped(package: Path) -> None:
    # given
    target = package / "orders_service.py"
    target.write_text("")
    (package / "orders_schemas.py").write_text("")
    (package / "customers_service.py").write_text("")

    # when
    diagnostics = lint(target, "--disable=all", "--enable=related-file-prefix")

    # then
    assert diagnostics == []


def test_base_test_prefix_is_not_a_component(package: Path) -> None:
    for filename in (
        "base_test_value_consumers.py",
        "base_test_simple_value_stream.py",
        "base_test_entity_operations.py",
        "base_test_simple_entity_stream.py",
        "base_test_value_operations.py",
    ):
        path = package / filename
        path.write_text("")
    assert lint(path, "--disable=all", "--enable=related-file-prefix") == []


def test_module_without_file_is_ignored() -> None:
    # given
    checker = FileGroupsChecker(PyLinter())
    module = nodes.Module(name="example", file=None)

    with patch.object(checker, "add_message") as report:
        # when
        checker.visit_module(module)

        # then
        report.assert_not_called()


def test_single_word_module_is_ignored(package: Path) -> None:
    # given
    target = package / "orders.py"
    target.write_text("")

    # when
    diagnostics = lint(target, "--disable=all", "--enable=related-file-prefix")

    # then
    assert diagnostics == []
