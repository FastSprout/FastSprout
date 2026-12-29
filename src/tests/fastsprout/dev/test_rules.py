from pathlib import Path

import astroid
import pytest
from pylint.lint import PyLinter, Run
from pylint.reporters import CollectingReporter

import fastsprout.dev.rules.imports as imports
import fastsprout.dev.rules.testing as testing_rules
from fastsprout.dev.rules.ascii_source import AsciiSourceChecker
from fastsprout.dev.rules.names import NamesChecker


def test_standalone_rules(tmp_path: Path) -> None:
    # given
    source = tmp_path / "sample.py"
    source.write_text(
        "from typing import Protocol\n"
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.actions import DataS\n"
        "class Storage(Protocol): pass\n"
        "class Request(BaseSchema): pass\n"
        "@rest\n"
        "class Prices:\n"
        "    async def calculate(self, quantity: int) -> int: return quantity\n"
        "class ProductEntity: pass\n"
        "@rest\n"
        "class ProductsService(DataS[ProductEntity]):\n"
        "    config = DataS.options(chunk_size=0)\n"
        "    @rest.post('/products/bulk')\n"
        "    async def duplicate(self): pass\n"
        "    def _helper(self): pass\n"
        "from dataclasses import dataclass\n"
        "from typing import Any\n"
        "def helper():\n"
        "    import asyncio\n"
    )
    config = tmp_path / "pylintrc"
    config.write_text("")
    reporter = CollectingReporter()

    # when
    Run(
        [
            f"--rcfile={config}",
            "--load-plugins=fastsprout.dev.rules",
            "--disable=all",
            "--enable=protocol-name,schema-class-name,service-class-name,missing-action-decorator,invalid-datas-chunk-size,reserved-bulk-route,stdlib-dataclass,explicit-any,local-import",
            str(source),
        ],
        reporter=reporter,
        exit=False,
    )

    # then
    assert {(item.symbol, item.line) for item in reporter.messages} == {
        ("protocol-name", 5),
        ("schema-class-name", 6),
        ("service-class-name", 8),
        ("missing-action-decorator", 9),
        ("invalid-datas-chunk-size", 13),
        ("reserved-bulk-route", 15),
        ("stdlib-dataclass", 17),
        ("explicit-any", 18),
        ("local-import", 20),
    }


def test_module_without_a_file() -> None:
    # given
    module = astroid.parse("import external")
    module.file = None
    checker = NamesChecker(PyLinter())
    imported = module.body[0]
    assert isinstance(imported, astroid.nodes.Import)

    # when
    checker.visit_module(module)
    local = imports.is_local_module(imported, "external")

    # then
    assert module.file is None
    assert not local


def test_rules_skip_a_module_without_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = astroid.parse("value = 1")
    monkeypatch.setattr(module, "stream", lambda: None)
    checker = testing_rules.TestingPhasesChecker(PyLinter())
    ascii_checker = AsciiSourceChecker(PyLinter())

    # when
    checker.visit_module(module)
    ascii_checker.process_module(module)

    # then
    assert not checker.phase_comments
