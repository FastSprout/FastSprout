"""Boot retains the shared selection contract's runtime annotations."""

from collections.abc import Sequence
from inspect import getattr_static
from typing import get_type_hints

from pydantic_settings import BaseSettings

from fastsprout.boot import Adapterable
from fastsprout.modular import Facadeable, Moduleable


def test_adapter_selection_annotations_are_resolvable() -> None:
    # given
    module = Moduleable[Facadeable, BaseSettings]

    # when
    hints = get_type_hints(Adapterable.include)
    modules = getattr_static(Adapterable, "modules")
    assert isinstance(modules, property)
    assert modules.fget is not None
    property_hints = get_type_hints(modules.fget)

    # then
    assert hints["modules"] == module
    assert property_hints["return"] == Sequence[module]
