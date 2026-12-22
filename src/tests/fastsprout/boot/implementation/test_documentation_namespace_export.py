"""Document actions declared in facade module namespaces."""

from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class Inline(Facade): ...


class TestDocumentationNamespaceExport:
    def test_facade_module_documents_its_other_declared_actions(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom fastsprout.core import BaseSchema\n"
            + "from fastsprout.interfaces.rest import rest\n"
            + "class StatusSchema(BaseSchema):\n    value: str\n"
            + "@rest.query\nasync def status() -> StatusSchema:\n"
            + "    raise AssertionError('action must not run')\n"
            + "status_alias = status\n"
            + "@rest\nclass StatusService:\n"
            + "    @rest.query\n    async def current(self) -> StatusSchema:\n"
            + "        raise AssertionError('service must not run')\n"
            + "__all__ = ['Public']\n"
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        assert "::: example_a.Public\n" in reference
        assert "::: example_a.status_alias\n" in reference
        assert "::: example_a.status\n" not in reference
        assert "::: example_a.StatusService\n" in reference
        assert "::: example_a.StatusSchema\n" in reference
        assert "::: example_a.status_alias\n" in without_services
        assert "::: example_a.StatusService\n" not in without_services
        assert selected.events == []

    def test_ambiguous_namespace_actions_are_not_assigned_to_a_facade(
        self, installed_modules: Path
    ) -> None:
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom fastsprout.modular import Facade, Module\n"
            + "from fastsprout.interfaces.rest import rest\n"
            + "class Other(Facade): ...\n"
            + "other = Module(Other)\n"
            + "@rest.query\nasync def status() -> int: return 1\n"
            + "__all__ = ['Public']\n"
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        reference = documentation(Boot(api))

        assert "::: example_a.Public\n" in reference
        assert "::: example_a.status\n" not in reference
        assert selected.events == []

    def test_facade_from_unloaded_namespace_is_safe(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Inline, "__module__", "not_loaded")
        api = Rest()
        api.include(Module(Inline))

        assert "::: not_loaded.Inline\n" in documentation(Boot(api))
