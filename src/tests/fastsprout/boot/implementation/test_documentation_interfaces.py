"""Document explicit interface selections without activating modules."""

from pathlib import Path

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class CustomRest(Rest): ...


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
    reference = documentation(Boot(api, other, CustomRest()))
    without_services = documentation(
        Boot(api, other, CustomRest()), services=False
    )

    # then
    section = reference.split("## Selected interfaces\n", 1)[1]
    assert "`Rest`: `example-b`" in section
    assert "`Rest`: `example_a`" in section
    assert "`Rest`: `example-a`" not in section
    assert (
        section.count(
            "::: fastsprout.interfaces.rest.implementation.adapter.Rest\n"
        )
        == 1
    )
    assert (
        "::: fastsprout.interfaces.rest.implementation.adapter.Rest\n"
        in without_services
    )
    assert f"::: {CustomRest.__module__}.CustomRest\n" in section
    assert provider.events == consumer.events == []


def test_no_interface_section_without_selected_adapters() -> None:
    assert "## Selected interfaces" not in documentation(Boot())


def test_inline_module_and_empty_interface() -> None:
    # given
    class LocalFacade(Facade): ...

    class LocalRest(Rest): ...

    api = Rest()
    api.include(Module(LocalFacade))

    # when
    reference = documentation(Boot(api, Rest(), LocalRest()))

    # then
    assert (
        f"`Rest`: `{LocalFacade.__module__}.{LocalFacade.__qualname__}`"
        in reference
    )
    assert "`Rest`: no modules" in reference
    assert "`LocalRest`: no modules" in reference
    assert "::: " + LocalRest.__qualname__ not in reference
