"""FastSprout Pylint rules."""

from pylint.lint import PyLinter

from .ascii_source import AsciiSourceChecker
from .closed_module import ClosedModuleChecker
from .dataclasses import DataclassChecker
from .datas import DataSOptionsChecker
from .declaration_files import DeclarationFilesChecker
from .exceptions import ExceptionsChecker
from .exports import ModuleExportsChecker
from .facade_fields import FacadeFieldsChecker
from .file_groups import FileGroupsChecker
from .imports import ImportsChecker
from .interfaces import register as register_interfaces
from .modular import ModuleBoundaryChecker
from .names import NamesChecker
from .namespace import NamespaceOwnershipChecker
from .rest_routes import register as register_rest_routes
from .testing import TestingPhasesChecker

__all__ = ["register"]


def register(linter: PyLinter) -> None:
    """Register the development rules with Pylint."""
    linter.register_checker(NamesChecker(linter))
    linter.register_checker(AsciiSourceChecker(linter))
    linter.register_checker(DataclassChecker(linter))
    linter.register_checker(DeclarationFilesChecker(linter))
    linter.register_checker(ExceptionsChecker(linter))
    linter.register_checker(ImportsChecker(linter))
    linter.register_checker(TestingPhasesChecker(linter))
    linter.register_checker(DataSOptionsChecker(linter))
    linter.register_checker(ClosedModuleChecker(linter))
    linter.register_checker(ModuleExportsChecker(linter))
    linter.register_checker(FacadeFieldsChecker(linter))
    linter.register_checker(FileGroupsChecker(linter))
    linter.register_checker(ModuleBoundaryChecker(linter))
    linter.register_checker(NamespaceOwnershipChecker(linter))
    register_interfaces(linter)
    register_rest_routes(linter)
