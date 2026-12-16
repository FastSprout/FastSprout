"""Check installed facade boundaries without loading application code."""

import importlib.metadata as metadata
import json
from pathlib import Path

import pytest

import fastsprout.boot.lint.modular as modular
from tests.tools.test_pylint import lint


@pytest.mark.parametrize("typing_only", [False, True])
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize(
    "damaged_group", [None, "console_scripts", "fastsprout.modules"]
)
def test_qualified_facade_access_respects_all(
    package: Path,
    monkeypatch: pytest.MonkeyPatch,
    typing_only: bool,
    nested: bool,
    damaged_group: str | None,
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package.parent))
    source = package
    module = f"{package.name}.provider"
    if nested:
        source = package / "api"
        source.mkdir()
        (source / "__init__.py").write_text("__all__ = []\n")
        module = f"{package.name}.api.provider"
    (source / "provider.py").write_text(
        "__all__ = ['Public']\nPublic = 1\nHidden = 2\n"
        "__all__.count('Hidden')\n__all__.extend(set())\n"
    )
    info = package.parent / f"{package.name}-0.1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Name: {package.name}\nVersion: 0.1\n")
    entries = f"[fastsprout.modules]\nprovider = {module}:Public\n"
    if damaged_group is not None:
        entries += f"\n[{damaged_group}]\ninvalid\n"
    (info / "entry_points.txt").write_text(entries)
    target = package / "consumer.py"
    statement = f"import {module}" if nested else f"import {module} as api"
    qualifier = module if nested else "api"
    if typing_only:
        target.write_text(
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n"
            f"    {statement}\n"
            f"    public = {qualifier}.Public\n"
            f"    private = {qualifier}.Hidden\n"
        )
        line = 5
    else:
        target.write_text(
            f"{statement}\n"
            f"public = {qualifier}.Public\n"
            f"private = {qualifier}.Hidden\n"
        )
        line = 3

    with target.open("a") as source_file:
        source_file.write("value = 1\nvalue.real\n")

    # when
    messages = lint(target, "--disable=all", "--enable=import-outside-all")

    # then
    assert messages == [("import-outside-all", line)]


def test_standard_library_qualified_access_remains_allowed(
    package: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setattr(
        "fastsprout.boot.lint.exports.module_contract_entries", lambda: iter(())
    )
    target = package / "stdlib_case.py"
    target.write_text(
        "import importlib.metadata as metadata\nvalue = metadata.EntryPoint\n"
    )

    # when
    messages = lint(target, "--disable=all", "--enable=import-outside-all")

    # then
    assert messages == []


@pytest.mark.parametrize("declaration", ["", "__all__: list[str]\n"])
def test_facade_without_explicit_exports(
    package: Path, monkeypatch: pytest.MonkeyPatch, declaration: str
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package.parent))
    module = f"{package.name}.provider"
    facade = package / "provider.py"
    facade.write_text(f"{declaration}class Facade: pass\n")
    info = package.parent / f"{package.name}-0.1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Name: {package.name}\nVersion: 0.1\n")
    (info / "entry_points.txt").write_text(
        f"[fastsprout.modules]\nprovider = {module}:Facade\n"
    )
    target = package / "consumer.py"
    target.write_text(
        f"from {module} import Facade\n"
        f"from {module} import *\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        f"    import {module} as api\n"
        "    factory = api.Facade\n"
    )

    # when
    declaration_messages = lint(
        facade, "--disable=all", "--enable=missing-module-all"
    )
    import_messages = lint(
        target, "--disable=all", "--enable=import-outside-all"
    )

    # then
    assert declaration_messages == [("missing-module-all", 1)]
    assert import_messages == [
        ("import-outside-all", line) for line in (1, 2, 6)
    ]


@pytest.mark.parametrize(
    ("statement", "error"),
    [
        ("import {provider}.internal as internal", True),
        ("from {provider}.internal import Secret", True),
        ("from {provider} import internal", True),
        ("from {provider} import facade", False),
        ("from {provider}.facade import Facade", False),
        ("from {provider}.facade import details", True),
        ("from {provider}.facade import named", False),
        (
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n"
            "    from {provider}.facade import details",
            True,
        ),
        ("from {consumer}.internal import Secret", False),
        ("import nonexistent_module", False),
        ("import sys", False),
        ("from {provider}.facade import missing", False),
    ],
)
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("editable", [False, True])
def test_module_consumer_cannot_import_dependency_internals(
    package: Path,
    monkeypatch: pytest.MonkeyPatch,
    statement: str,
    error: bool,
    nested: bool,
    editable: bool,
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package))
    prefix = f"{package.name}_shared." if nested else f"{package.name}_"
    provider = f"{prefix}provider"
    consumer = f"{prefix}consumer"
    sources: dict[str, Path] = {}
    for role, name in (("provider", provider), ("consumer", consumer)):
        relative = name.replace(".", "/")
        project = package / role if editable else package
        monkeypatch.syspath_prepend(str(project))
        source = project / relative
        sources[name] = source
        source.mkdir(parents=True)
        (source / "__init__.py").write_text("__all__ = ['facade']\n")
        info = package / f"{name}-0.1.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Name: {name}\nVersion: 0.1\n")
        (info / "entry_points.txt").write_text(
            f"[fastsprout.modules]\n{name} = {name}.facade:Facade\n"
        )
        if editable:
            (info / "direct_url.json").write_text(
                json.dumps(
                    {"url": project.as_uri(), "dir_info": {"editable": True}}
                )
            )
        else:
            (info / "RECORD").write_text(
                f"{relative}/__init__.py,,\n"
                f"{relative}/facade/__init__.py,,\n"
                f"{relative}/facade/details.py,,\n"
                f"{relative}/facade/named.py,,\n"
                f"{relative}/internal.py,,\n{relative}/consumer.py,,\n"
            )
        facade = source / "facade"
        facade.mkdir()
        (facade / "__init__.py").write_text(
            "__all__ = ['Facade', 'named']\nclass Facade: pass\nnamed = 1\n"
        )
        (facade / "details.py").write_text("value = 1\n")
        (facade / "named.py").write_text("value = 2\n")
        (source / "internal.py").write_text(
            "__all__ = ['Secret']\nclass Secret: pass\n"
        )
    target = sources[consumer] / "consumer.py"
    target.write_text(
        statement.format(provider=provider, consumer=consumer) + "\n"
    )

    # when
    messages = lint(target, "--disable=all", "--enable=module-boundary")

    # then
    assert messages == (
        [("module-boundary", statement.count("\n") + 1)] if error else []
    )


@pytest.mark.parametrize(
    ("origin", "editable"),
    [
        ("file:///tmp/provider", False),
        ("https://example.invalid/provider", True),
    ],
)
def test_non_editable_origins_do_not_own_source(
    tmp_path: Path, origin: str, editable: bool
) -> None:
    # given
    (tmp_path / "direct_url.json").write_text(
        json.dumps({"url": origin, "dir_info": {"editable": editable}})
    )

    # when
    path = modular.editable_source(metadata.Distribution.at(tmp_path))

    # then
    assert path is None
