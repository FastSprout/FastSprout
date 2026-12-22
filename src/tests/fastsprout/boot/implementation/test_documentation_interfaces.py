"""Document explicit interface selections without activating modules."""

from pathlib import Path

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


def test_interfaces_show_only_their_explicitly_selected_modules(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    api = Rest()
    api.include(consumer.module)
    other = Rest()
    other.include(Module.from_namespace("example_a"))

    # when
    reference = documentation(Boot(api, other))

    # then
    section = reference.split("## Selected interfaces\n", 1)[1]
    assert "`Rest`: `example-b`" in section
    assert "`Rest`: `example_a`" in section
    assert "`Rest`: `example-a`" not in section
    assert provider.events == consumer.events == []


def test_no_interface_section_without_selected_adapters() -> None:
    assert "## Selected interfaces" not in documentation(Boot())


def test_inline_module_and_empty_interface() -> None:
    # given
    class LocalFacade(Facade): ...

    api = Rest()
    api.include(Module(LocalFacade))

    # when
    reference = documentation(Boot(api, Rest()))

    # then
    assert (
        f"`Rest`: `{LocalFacade.__module__}.{LocalFacade.__qualname__}`"
        in reference
    )
    assert "`Rest`: no modules" in reference
