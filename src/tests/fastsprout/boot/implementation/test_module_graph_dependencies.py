"""Compare declared module dependencies with static source imports."""

from collections import Counter
from pathlib import Path

import pytest

import fastsprout.boot.implementation.source_graph as source_graph_module
from fastsprout.boot import Boot
from fastsprout.boot.implementation.module_graph import (
    dependency_edge,
    module_graph,
    unmatched_imports,
)
from fastsprout.boot.implementation.source_graph import SourceAnalysis
from fastsprout.interfaces.rest import Rest

from .conftest import load_installed_module


def test_declared_dependency_reports_observed_source_import(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert (installed_modules / "example_b.py").is_file()
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[label="observed source import"];'
    ) in output
    assert provider.events == consumer.events == []
    assert "no active dependency" not in output


def test_distribution_graph_includes_imports_from_its_other_source_roots(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    source.write_text(
        source.read_text().replace(
            "from example_a import Public as A\n", "A = object\n"
        )
    )
    (installed_modules / "example_b_internal.py").write_text(
        "from example_a import Public\nraise RuntimeError('must not execute')\n"
    )
    (installed_modules / "example_b-1.0.dist-info/RECORD").write_text(
        "example_b.py,,\nexample_b_internal.py,,\n"
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[label="observed source import"];'
    ) in output
    assert '"source:example_b_internal" -> "source:example_a"' in output
    assert provider.events == consumer.events == []


def test_declared_dependency_without_static_import_is_not_called_unused(
    installed_modules: Path,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    source = installed_modules / "example_b.py"
    source.write_text(
        source.read_text().replace(
            "from example_a import Public as A\n", "A = object\n"
        )
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[label="no source import observed"];'
    ) in output
    assert "unused" not in output


def test_missing_source_does_not_claim_a_dependency_is_unused(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    consumer = load_installed_module("example_b")
    original = source_graph_module.source_file

    def unavailable(name: str) -> Path | None:
        return None if name == "example_a" else original(name)

    monkeypatch.setattr(source_graph_module, "source_file", unavailable)
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert (installed_modules / "example_a.py").is_file()
    assert '"distribution:example-b" -> "distribution:example-a";' in output
    assert "example_a (source analysis unavailable)" in output


@pytest.mark.parametrize("missing", ["a", "b"])
def test_missing_distribution_file_records_do_not_attribute_imports(
    installed_modules: Path, missing: str
) -> None:
    # given
    (installed_modules / f"example_{missing}-1.0.dist-info/RECORD").unlink()
    consumer = load_installed_module("example_b")
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"distribution:example-b" -> "distribution:example-a";' in output
    assert '"source:example_b" -> "source:example_a"' in output
    assert "observed source import" not in output
    assert "no source import observed" not in output
    assert consumer.events == []


def test_missing_file_records_do_not_report_undeclared_dependency(
    installed_modules: Path,
) -> None:
    # given
    metadata = installed_modules / "example_b-1.0.dist-info/METADATA"
    metadata.write_text(
        metadata.read_text().replace("Requires-Dist: example-a>=1\n", "")
    )
    (installed_modules / "example_a-1.0.dist-info/RECORD").unlink()
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    api = Rest()
    api.include(consumer.module, provider.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"source:example_b" -> "source:example_a"' in output
    assert "source import; no active dependency" not in output
    assert provider.events == consumer.events == []


def test_missing_additional_source_root_does_not_claim_import_status(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    consumer = load_installed_module("example_b")
    (installed_modules / "example_b_missing.py").write_text("value = 1\n")
    record = installed_modules / "example_b-1.0.dist-info/RECORD"
    record.write_text("example_b.py,,\nexample_b_missing.py,,\n")
    original = source_graph_module.source_file
    monkeypatch.setattr(
        source_graph_module,
        "source_file",
        lambda name: None if name == "example_b_missing" else original(name),
    )
    api = Rest()
    api.include(consumer.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert '"distribution:example-b" -> "distribution:example-a";' in output
    assert "example_b_missing (source analysis unavailable)" in output
    assert "observed source import" not in output


def test_shared_source_root_does_not_attribute_an_import_to_one_module() -> (
    None
):
    # given
    roots = {"consumer": {"shared"}, "provider": {"shared"}}
    analysis = SourceAnalysis([], {"shared"}, {("shared", "shared")})

    # when
    output = dependency_edge(
        "consumer", "provider", roots, Counter({"shared": 2}), analysis
    )

    # then
    assert output == '  "consumer" -> "provider";'


def test_observed_import_without_active_module_dependency_is_reported(
    installed_modules: Path,
) -> None:
    # given
    metadata = installed_modules / "example_b-1.0.dist-info/METADATA"
    metadata.write_text(
        metadata.read_text().replace("Requires-Dist: example-a>=1\n", "")
    )
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    api = Rest()
    api.include(consumer.module, provider.module)

    # when
    output = module_graph(Boot(api))

    # then
    assert (
        '"distribution:example-b" -> "distribution:example-a" '
        '[style=dashed, label="source import; no active dependency", color=orange];'
    ) in output
    assert '"source:example_b" -> "source:example_a"' in output
    assert provider.events == consumer.events == []


@pytest.mark.parametrize("missing, shared", [(True, False), (False, True)])
def test_unmatched_import_is_not_attributed_to_uncertain_source_ownership(
    missing: bool, shared: bool
) -> None:
    # given
    roots = {
        "distribution:consumer": {"consumer"},
        "distribution:provider": {"provider"},
    }
    if shared:
        roots["namespace:other"] = {"provider"}
    counts = Counter(root for items in roots.values() for root in items)
    available = {"consumer"} if missing else {"consumer", "provider"}
    analysis = SourceAnalysis([], available, {("consumer", "provider")})

    # when
    result = unmatched_imports(roots, counts, analysis, set())

    # then
    assert result == []
