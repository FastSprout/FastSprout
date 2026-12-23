"""Read documentation only from the selected installed modules."""

import json
import runpy
import sys
from base64 import b64decode
from importlib.metadata import distributions
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.module_documents import (
    distribution_documents,
    module_documents,
)
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


def test_inline_module_has_no_packaged_guides() -> None:
    class Local(Facade): ...

    api = Rest()
    api.include(Module(Local))

    assert module_documents(Boot(api)) == {}


def test_namespace_module_documents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "guide_namespace"
    (package / "docs").mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "docs/index.md").write_text("# Guide\n")
    info = tmp_path / "guide_namespace-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: guide-namespace\nVersion: 1.0\n"
    )
    (info / "top_level.txt").write_text("guide_namespace\n")
    (info / "RECORD").write_text(
        "guide_namespace/__init__.py,,\nguide_namespace/docs/index.md,,\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    api = Rest()
    api.include(Module.from_namespace("guide_namespace"))

    documents = module_documents(Boot(api))

    assert b64decode(documents["guide-namespace/index.md"]) == b"# Guide\n"


def test_distribution_rejects_bad_name_and_escaped_files(
    tmp_path: Path,
) -> None:
    info = tmp_path / "invalid-1.0.dist-info"
    info.mkdir()
    metadata = info / "METADATA"
    metadata.write_text(
        "Metadata-Version: 2.1\nName: invalid/name\nVersion: 1.0\n"
    )
    distribution = next(distributions(path=[str(tmp_path)]))
    with pytest.raises(
        FastSproutError, match="Invalid module distribution name"
    ):
        distribution_documents(distribution, "example")

    metadata.write_text("Metadata-Version: 2.1\nName: valid\nVersion: 1.0\n")
    outside = tmp_path / "outside.md"
    outside.write_text("outside")
    docs = tmp_path / "example/docs"
    docs.mkdir(parents=True)
    (docs / "guide.md").symlink_to(outside)
    (info / "RECORD").write_text("example/docs/guide.md,,\n")
    with pytest.raises(FastSproutError, match="Invalid documentation file"):
        distribution_documents(distribution, "example")


def test_nested_package_uses_its_own_guides(tmp_path: Path) -> None:
    info = tmp_path / "billing-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: billing\nVersion: 1.0\n"
    )
    root = tmp_path / "company/docs"
    nested = tmp_path / "company/billing/docs"
    root.mkdir(parents=True)
    nested.mkdir(parents=True)
    (root / "index.md").write_text("Company")
    (nested / "index.md").write_text("Billing")
    (info / "RECORD").write_text(
        "company/docs/index.md,,\ncompany/billing/docs/index.md,,\n"
    )
    distribution = next(distributions(path=[str(tmp_path)]))

    documents = distribution_documents(distribution, "company.billing.facade")

    assert b64decode(documents["billing/index.md"]) == b"Billing"


def test_facade_reexport_uses_documentation_from_its_own_distribution(
    installed_modules: Path,
) -> None:
    (installed_modules / "public_alias.py").write_text(
        "from example_a import Public as API\n"
    )
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = public_alias:API\n"
        "[fastsprout.implementations]\na = example_a:module\n"
    )
    source = installed_modules / "example_a/docs"
    source.mkdir(parents=True)
    (source / "index.md").write_text("# Guide\n")
    (info / "RECORD").write_text("example_a/docs/index.md,,\n")
    selected = load_installed_module("example_a")
    api = Rest()
    api.include(selected.module)

    documents = module_documents(Boot(api))

    assert b64decode(documents["example-a/index.md"]) == b"# Guide\n"
    assert selected.events == []


def test_worker_includes_guides_from_module_dependencies(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = installed_modules / "example_a/docs"
    source.mkdir(parents=True)
    (source / "index.md").write_text("# Guide\n")
    (installed_modules / "example_a-1.0.dist-info/RECORD").write_text(
        "example_a/docs/index.md,,\n"
    )
    (installed_modules / "worker_guides.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.interfaces.rest import Rest\n"
        "from example_b import module\n"
        "api = Rest()\napi.include(module)\napp = Boot(api)\n"
    )
    output = installed_modules / "export.json"
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worker",
            "worker_guides:app",
            "",
            str(output),
            json.dumps([str(installed_modules)]),
            "docs",
            "true",
            "true",
        ],
    )

    runpy.run_module(
        "fastsprout.boot.implementation.export_worker", run_name="__main__"
    )

    reference, documents, settings = json.loads(output.read_text())
    assert "[example-a](modules/example-a/index.md)" in reference
    assert "```mermaid\nflowchart TD\n" in reference
    assert b64decode(documents["example-a/index.md"]) == b"# Guide\n"
    assert "example-b" in settings
