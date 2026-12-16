"""Adapter selection stores declarations without configuring them."""

from typing import get_type_hints

import pytest

import fastsprout.interfaces.common as common
from fastsprout.boot.implementation import ModuleSelection
from fastsprout.core import DependencyInjector
from fastsprout.interfaces.common import ModuleSelection as CommonSelection
from fastsprout.interfaces.common.protocols.facadeable import (
    Facadeable as CommonFacadeable,
)
from fastsprout.interfaces.common.protocols.moduleable import (
    Moduleable as CommonModuleable,
)
from fastsprout.interfaces.common.protocols.moduleable import SelectedModule
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


class Public(Facade):
    pass


class OtherPublic(Facade):
    pass


class TestModuleSelection:
    def test_unknown_common_attribute_is_rejected(self) -> None:
        # given
        missing = "missing_export"

        # when
        with pytest.raises(AttributeError) as caught:
            getattr(common, missing)

        # then
        assert missing in str(caught.value)

    def test_annotations_are_concrete_at_runtime(self) -> None:
        # given
        expected = SelectedModule

        # when
        annotations = get_type_hints(ModuleSelection.include)
        common = get_type_hints(CommonSelection.include)

        # then
        assert annotations["modules"] == expected
        assert common["modules"] == expected
        assert CommonFacadeable is Facadeable
        assert CommonModuleable is Moduleable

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
