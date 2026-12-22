"""Document actions declared in facade module namespaces."""

from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.boot.implementation.documentation_types import (
    action_name,
    local_action_docs,
)
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class Inline(Facade): ...


class TestDocumentationNamespaceExport:
    def test_local_facade_action_documents_its_source_signature(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text().replace(
                "class Public(Facade):\n",
                "from fastsprout.core import BaseSchema\n"
                "from fastsprout.interfaces.rest import rest\n"
                "class RequestSchema(BaseSchema):\n    value: str\n"
                "class ResultSchema(BaseSchema):\n    value: str\n"
                "def make_action():\n"
                "    @rest.query\n"
                "    async def lookup(request: RequestSchema = default) -> ResultSchema:\n"
                "        raise AssertionError('action must not run')\n"
                "    return lookup\n"
                "default = RequestSchema(value='runtime-secret')\n"
                "lookup = make_action()\n"
                "class Public(Facade):\n"
                "    search = lookup\n"
                "    _private = lookup\n",
            )
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        for result in (reference, without_services):
            assert (
                "async def search(request: RequestSchema=default) -> ResultSchema:\n    ..."
                in result
            )
            assert "runtime-secret" not in result
            assert "Public._private" not in result
        assert selected.events == []

    def test_local_action_without_source_is_reported(
        self, installed_modules: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        @rest.query
        async def lookup() -> BaseSchema:
            raise AssertionError("action must not run")

        class Public(Facade):
            search = lookup

        def unavailable(_: object) -> str:
            raise OSError("source unavailable")

        monkeypatch.setattr(
            "fastsprout.boot.implementation.documentation_types.getsource",
            unavailable,
        )
        api = Rest()
        api.include(Module(Public))

        # when
        reference = documentation(Boot(api))

        # then
        assert "Public.search`\n\nSignature unavailable." in reference

    def test_facade_action_signature_does_not_invoke_wrapped_hook(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text().replace(
                "class Public(Facade):\n",
                "from fastsprout.actions.action import FunctionAction\n"
                "from fastsprout.core import BaseSchema\n"
                "class ResultSchema(BaseSchema):\n    value: str\n"
                "async def lookup() -> ResultSchema:\n"
                "    raise AssertionError('action must not run')\n"
                "class GuardedAction(FunctionAction):\n"
                "    def __getattribute__(self, name):\n"
                "        if name == '__wrapped__':\n"
                "            raise AssertionError('attribute hook must not run')\n"
                "        return super().__getattribute__(name)\n"
                "class Public(Facade):\n"
                "    lookup = GuardedAction(lookup)\n",
            )
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        # when
        reference = documentation(Boot(api))

        # then
        assert "::: example_a.ResultSchema\n" in reference
        assert selected.events == []

    def test_action_without_importable_source_has_no_reference(self) -> None:
        # given
        @rest.query
        async def local() -> BaseSchema:
            return BaseSchema()

        # then
        assert action_name(local) is None
        assert action_name(len) is None

    def test_action_with_cyclic_wrapper_reports_unavailable_signature(
        self,
    ) -> None:
        # given
        @rest.query
        async def lookup() -> BaseSchema:
            return BaseSchema()

        class Public(Facade):
            search = lookup

        vars(lookup)["__wrapped__"] = lookup

        # when
        reference = "".join(local_action_docs(Public))

        # then
        assert "Public.search`\n\nSignature unavailable." in reference

    def test_facade_action_contracts_are_documented_without_exports(
        self, installed_modules: Path
    ) -> None:
        # given
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text().replace(
                "class Public(Facade):\n",
                "from fastsprout.core import BaseSchema\n"
                "from fastsprout.interfaces.rest import rest\n"
                "from collections.abc import AsyncIterator\n"
                "class DetailSchema(BaseSchema):\n    value: str\n"
                "class RequestSchema(BaseSchema):\n    detail: DetailSchema\n"
                "class ResultSchema(BaseSchema):\n    value: str\n"
                "class HiddenSchema(BaseSchema):\n    value: str\n"
                "@rest.query\nasync def lookup(request: RequestSchema) -> ResultSchema:\n"
                "    raise AssertionError('action must not run')\n"
                "@rest.query\nasync def hidden() -> HiddenSchema:\n"
                "    raise AssertionError('action must not run')\n"
                "@rest.query\nasync def stream() -> AsyncIterator[ResultSchema]:\n"
                "    raise AssertionError('action must not run')\n"
                "    yield ResultSchema(value='unreachable')\n"
                "class Public(Facade):\n"
                "    lookup = lookup\n"
                "    stream = stream\n"
                "    _hidden = hidden\n",
            )
            + "__all__ = ['Public']\n"
        )
        selected = load_installed_module("example_a")
        api = Rest()
        api.include(selected.module)

        # when
        reference = documentation(Boot(api))
        without_services = documentation(Boot(api), services=False)

        # then
        for result in (reference, without_services):
            assert "::: example_a.lookup\n" in result
            assert "::: example_a.stream\n" in result
            assert "::: example_a.hidden\n" not in result
            assert "::: example_a.DetailSchema\n" in result
            assert "::: example_a.RequestSchema\n" in result
            assert "::: example_a.ResultSchema\n" in result
            assert "::: example_a.HiddenSchema\n" not in result
        assert selected.events == []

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
