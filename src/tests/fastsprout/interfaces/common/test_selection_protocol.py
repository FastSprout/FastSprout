"""Shared module selection supports ordinary structural implementations."""

import subprocess
import sys
from typing import get_type_hints

from fastsprout.interfaces.common import ModuleSelectionable


def test_module_selection_annotations_are_resolvable() -> None:
    # given
    declaration = ModuleSelectionable.__type_params__[0]

    # when
    common = get_type_hints(ModuleSelectionable.include)

    # then
    assert common["modules"] is declaration


def test_common_import_does_not_require_module_settings() -> None:
    # given
    code = """
import sys
from importlib.abc import MetaPathFinder

class BlockSettings(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "pydantic_settings":
            raise ModuleNotFoundError(fullname)

sys.meta_path.insert(0, BlockSettings())
from fastsprout.interfaces.common import Binding, ModuleSelectionable
assert Binding and ModuleSelectionable
"""

    # when
    result = subprocess.run([sys.executable, "-c", code], check=False)

    # then
    assert result.returncode == 0
