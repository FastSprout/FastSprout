from pathlib import Path

import pytest
from pylint.lint import Run
from pylint.reporters import CollectingReporter

import fastsprout.dev.rules.exceptions as exceptions
import fastsprout.dev.rules.names as names

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def test_dataclass_rule_keeps_its_implementation_exception(
    package: Path,
) -> None:
    # given
    path = package / "models.py"
    path.write_text("import dataclasses\nfrom dataclasses import dataclass\n")
    implementation = (
        PROJECT_ROOT / "src/fastsprout/core/decorators/dataclasses/dataclass.py"
    )

    # when
    messages = lint(path, "--disable=all", "--enable=stdlib-dataclass")
    internal = lint(
        implementation, "--disable=all", "--enable=stdlib-dataclass"
    )

    # then
    assert messages == [
        ("stdlib-dataclass", 1),
        ("stdlib-dataclass", 2),
    ]
    assert internal == []


def lint(path: Path, *options: str) -> list[tuple[str, int]]:
    reporter = CollectingReporter()
    Run(
        [
            "--rcfile",
            str(PROJECT_ROOT / "pyproject.toml"),
            "--persistent=n",
            *options,
            str(path),
        ],
        reporter=reporter,
        exit=False,
    )
    return [(message.symbol, message.line) for message in reporter.messages]


def test_datas_options_reject_misspelled_arguments(package: Path) -> None:
    # given
    path = package / "datas_options.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "DataS.options(chunk_size=500)\n"
        "DataS.options(chunk_siz=500)\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=unexpected-keyword-arg")

    # then
    assert diagnostics == [("unexpected-keyword-arg", 3)]


@pytest.mark.parametrize(
    "code",
    [
        "class _Hidden: pass",
        "class __Hidden: pass",
        "class _: pass",
        "_LIMIT = 10",
        "_value = 1",
        "__value = 1",
        "__ = 1",
        "def function(_value): pass",
        "def _function(): pass",
        "async def _function(): pass",
        "class Visible:\n    _value = 1",
        "class Visible:\n    def __init__(self):\n        self._value = 1",
        "from pathlib import Path as _Path",
        "import pathlib as _pathlib",
    ],
)
def test_private_names_are_rejected(package: Path, code: str) -> None:
    path = package / "names_case.py"
    path.write_text(code + "\n")
    diagnostics = lint(path, "--disable=all", "--enable=private-name")
    assert [symbol for symbol, _ in diagnostics] == ["private-name"]


def test_base_schema_requires_schema_suffix(package: Path) -> None:
    # given
    path = package / "schema_names.py"
    path.write_text(
        "from fastsprout.core import BaseSchema as Model\n"
        "class DocumentUpload(Model): pass\n"
        "class DocumentUploadSchema(Model): pass\n"
        "class Nested(DocumentUploadSchema): pass\nclass NestedSchema(DocumentUploadSchema): pass\n"
        "class BaseSchema: pass\nclass Unrelated(BaseSchema): pass\n"
        "from fastsprout.data.backend.sql import SQLEntity\n"
        "from fastsprout.core.dto import ReadDTO\n"
        "class BookEntity(SQLEntity[int]): pass\n"
        "class BookRead(ReadDTO, BookEntity): pass\n"
        "from fastsprout.interfaces.events import Event\n"
        "from fastsprout.actions.service.datas import Page\n"
        "class Notice(Event): pass\n"
        "class SpecificNotice(Notice): pass\n"
        "class ItemPage(Page[int]): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=schema-class-name")

    # then
    assert diagnostics == [("schema-class-name", 2), ("schema-class-name", 4)]


def test_entities_require_entity_suffix_through_generic_bases(
    package: Path,
) -> None:
    path = package / "entity_names.py"
    path.write_text(
        "from fastsprout.data.backend.sql import SQLEntity as Stored\n"
        "from fastsprout.data.entity import BaseEntity\n"
        "from fastsprout.core.dto import ReadDTO\n"
        "class Book(Stored[int]): pass\n"
        "class AuthorEntity(BaseEntity[int]): pass\n"
        "class Author(AuthorEntity): pass\n"
        "class SQLEntity: pass\n"
        "class Unrelated(SQLEntity): pass\n"
        "class AuthorRead(ReadDTO, AuthorEntity): pass\n"
    )

    diagnostics = lint(path, "--disable=all", "--enable=entity-class-name")

    assert diagnostics == [("entity-class-name", 4), ("entity-class-name", 6)]


def test_public_names_discard_and_magic_methods_are_allowed(
    package: Path,
) -> None:
    path = package / "public_case.py"
    path.write_text(
        "__all__ = ['Visible']\n"
        "LIMIT = 10\n"
        "class Visible:\n"
        "    def __init__(self): self.value = 1\n"
        "    def __call__(self, _): return self.value\n"
        "    def __iter__(self): yield self.value\n"
        "    async def __aenter__(self): return self\n"
        "_, value = (1, 2)\n"
    )
    assert lint(path, "--disable=all", "--enable=private-name") == []


@pytest.mark.parametrize(
    "filename", ["_module.py", "__module.py", "__main__.py"]
)
def test_private_filenames_are_rejected(package: Path, filename: str) -> None:
    path = package / filename
    path.write_text("value = 1\n")
    assert lint(path) == [("private-module-name", 1)]


def test_init_filename_is_allowed(package: Path) -> None:
    assert lint(package / "__init__.py") == []


def test_package_init_is_required(tmp_path: Path) -> None:
    path = tmp_path / "module.py"
    path.write_text("value = 1\n")
    assert lint(path) == [("missing-package-init", 1)]
    (tmp_path / "__init__.py").write_text("__all__ = []\n")
    assert lint(path) == []


def test_repository_root_does_not_require_init(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(names, "PROJECT_ROOT", tmp_path)
    path = tmp_path / "module.py"
    path.write_text("value = 1\n")
    assert lint(path) == []


@pytest.mark.parametrize("relative", [False, True])
@pytest.mark.parametrize(
    "exports",
    [
        "['Public']",
        "('Public',)",
        "[]",
        "[]\n__all__.append('Public')",
        "[]\n__all__.extend(['Public'])",
        "[]\n__all__ += ['Public']",
        "[]\nif True:\n    __all__.append('Public')",
    ],
)
def test_imports_respect_all(
    package: Path, monkeypatch: pytest.MonkeyPatch, relative: bool, exports: str
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "provider.py").write_text(
        f"__all__ = {exports}\nPublic = 1\nHidden = 2\n"
    )
    path = package / "consumer.py"
    source = ".provider" if relative else f"{package.name}.provider"
    path.write_text(
        f"from {source} import Public\n"
        f"from {source} import Hidden as Alias\n"
        f"from {source} import *\n"
    )
    expected = [("import-outside-all", 2)]
    if exports == "[]":
        expected.insert(0, ("import-outside-all", 1))
    assert (
        lint(path, "--disable=all", "--enable=import-outside-all") == expected
    )


def test_imports_without_all_or_unavailable_source_do_not_crash(
    package: Path,
) -> None:
    path = package / "imports_case.py"
    path.write_text(
        "from math import sqrt\n"
        "from unavailable_fastsprout_test_module import Missing\n"
    )
    assert lint(path, "--disable=all", "--enable=import-outside-all") == []


def test_public_alias_cannot_hide_import_outside_all(package: Path) -> None:
    path = package / "alias_case.py"
    path.write_text("from typing import _ProtocolMeta as ProtocolMeta\n")
    assert lint(path) == [("import-outside-all", 1)]


def test_framework_exceptions(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.setattr(exceptions, "SOURCE", package)
    path = package / "exceptions_case.py"
    path.write_text(
        "from fastsprout.core.exceptions import FastSproutError\n"
        "from builtins import TypeError as BuiltinTypeError\n"
        "class MixedError(FastSproutError, TypeError): pass\n"
        "raise MixedError()\n"
        "raise MixedError\n"
        "raise BuiltinTypeError('bad')\n"
        "raise ValueError\n"
        "try: pass\n"
        "except Exception: raise\n"
    )

    # when
    messages = lint(path, "--disable=all", "--enable=non-fastsprout-exception")

    # then
    assert messages == [
        ("non-fastsprout-exception", 6),
        ("non-fastsprout-exception", 7),
    ]


@pytest.mark.parametrize(
    "code",
    [
        "# Polish: \u0142\n",
        '"""Typographic dash: \u2014."""\n',
        'value = "\u00df"\n',
        "za\u017c\u00f3\u0142\u0107 = 1\n",
    ],
)
def test_non_ascii_source(package: Path, code: str) -> None:
    # given
    path = package / "ascii_case.py"
    path.write_text(code, encoding="utf-8")

    # when
    messages = lint(path)

    # then
    assert messages == [("non-ascii-source", 1)]


def test_ascii_source_accepts_escaped_unicode_data(package: Path) -> None:
    # given
    path = package / "ascii_case.py"
    path.write_text('value = "\\u00df"\n', encoding="ascii")

    # when
    messages = lint(path)

    # then
    assert messages == []
