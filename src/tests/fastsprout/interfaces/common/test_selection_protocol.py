"""Shared module selection supports ordinary structural implementations."""

from typing import get_type_hints

from fastsprout.interfaces.common import ModuleSelectionable


def test_module_selection_annotations_are_resolvable() -> None:
    # given
    declaration = ModuleSelectionable.__type_params__[0]

    # when
    common = get_type_hints(ModuleSelectionable.include)

    # then
    assert common["modules"] is declaration
