"""Standard help for concrete facade declarations and instances."""

import sys
from pathlib import Path

import pytest

from fastsprout.modular import Facade
from fastsprout.testing.core import given, then, when


class ExampleFacade(Facade):
    """Public API of an example module."""


class TestFacadeHelp:
    @given("a concrete facade without business operations")
    def facade(self) -> ExampleFacade:
        return ExampleFacade()

    @when("standard Python help reads the class or an existing instance")
    def text(
        self,
        facade: ExampleFacade,
        instance: bool,
        capsys: pytest.CaptureFixture[str],
    ) -> str:
        help(facade if instance else ExampleFacade)
        return capsys.readouterr().out

    @pytest.mark.parametrize("instance", [False, True])
    @then("Python help exposes the facade docstring")
    def test_help(self, text: str) -> None:
        assert "Public API of an example module." in text
        assert "ExampleFacade" in text

    @when("the facade returns help as text")
    def returned(self, facade: ExampleFacade) -> tuple[str, str]:
        return ExampleFacade.__help__(), facade.__help__()

    @then("class and instance provide the same standard help")
    def test_returned(self, returned: tuple[str, str]) -> None:
        class_text, instance_text = returned
        assert class_text == instance_text
        assert "Public API of an example module." in class_text


def test_facade_help_does_not_import_an_unloaded_namespace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    name = f"{tmp_path.name}_facades"
    (tmp_path / f"{name}.py").write_text(
        "raise RuntimeError('Help imported the namespace')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(ExampleFacade, "__module__", name)

    # when
    text = ExampleFacade.__help__()

    # then
    assert "Public API of an example module." in text
    assert name not in sys.modules
