"""Pylint plugin for FastSprout module boundaries."""

from pylint.lint import PyLinter

from .closed_module import ClosedModuleChecker
from .datas import DataSOptionsChecker
from .exports import ModuleExportsChecker
from .facade_fields import FacadeFieldsChecker
from .modular import ModuleBoundaryChecker
from .namespace import NamespaceOwnershipChecker

__all__ = ["register"]


def register(linter: PyLinter) -> None:
    """Register FastSprout's import and facade checks."""
    linter.register_checker(DataSOptionsChecker(linter))
    linter.register_checker(ClosedModuleChecker(linter))
    linter.register_checker(ModuleExportsChecker(linter))
    linter.register_checker(FacadeFieldsChecker(linter))
    linter.register_checker(ModuleBoundaryChecker(linter))
    linter.register_checker(NamespaceOwnershipChecker(linter))
