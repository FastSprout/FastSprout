"""Document explicit interface selections without activating modules."""

from pathlib import Path

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import REST
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class CustomREST(REST): ...


def test_interfaces_show_only_their_explicitly_selected_modules(
    installed_modules: Path,
) -> None:
    # given
    provider = load_installed_module("example_a")
    consumer = load_installed_module("example_b")
    api = REST()
    api.include(consumer.module)
    other = REST()
    other.include(Module.from_namespace("example_a"))

    # when
    reference = documentation(Boot(api, other, CustomREST()))
    without_services = documentation(
        Boot(api, other, CustomREST()), services=False
    )

    # then
    section = reference.split("## Selected interfaces\n", 1)[1]
    assert "`REST`: `example-b`" in section
    assert "`REST`: `example_a`" in section
    assert "`REST`: `example-a`" not in section
    assert (
        section.count(
            "::: fastsprout.interfaces.rest.implementation.adapter.REST\n"
        )
        == 1
    )
    assert (
        "::: fastsprout.interfaces.rest.implementation.adapter.REST\n"
        in without_services
    )
    assert f"::: {CustomREST.__module__}.CustomREST\n" in section
    assert provider.events == consumer.events == []


def test_no_interface_section_without_selected_adapters() -> None:
    assert "## Selected interfaces" not in documentation(Boot())


def test_inline_module_and_empty_interface() -> None:
    # given
    class LocalFacade(Facade): ...

    class LocalREST(REST): ...

    api = REST()
    api.include(Module(LocalFacade))

    # when
    reference = documentation(Boot(api, REST(), LocalREST()))

    # then
    assert (
        f"`REST`: `{LocalFacade.__module__}.{LocalFacade.__qualname__}`"
        in reference
    )
    assert "`REST`: no modules" in reference
    assert "`LocalREST`: no modules" in reference
    assert "::: " + LocalREST.__qualname__ not in reference
