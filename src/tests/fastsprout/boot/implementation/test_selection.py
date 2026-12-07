"""Adapter selection stores declarations without configuring them."""

from fastsprout.boot.implementation import ModuleSelection
from fastsprout.core import DependencyInjector
from fastsprout.modular import Facade, Module


class Public(Facade):
    pass


class OtherPublic(Facade):
    pass


class TestModuleSelection:
    def test_unpacked_module_selections_are_passive_and_independent(
        self,
    ) -> None:
        # given
        def fail_if_called(injector: DependencyInjector) -> None:
            raise AssertionError("Selection must not configure dependencies")

        first = Module(Public, configure=fail_if_called)
        second = Module(OtherPublic)
        left, right = ModuleSelection(), ModuleSelection()
        modules = (first, second)

        # when
        left.include(*modules)
        right.include(first)
        left.include(first)

        # then
        assert left.modules == (first, second, first)
        assert right.modules == (first,)
