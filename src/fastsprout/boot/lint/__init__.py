"""Pylint plugin for FastSprout module boundaries."""

from pylint.lint import PyLinter

from .exports import ModuleExportsChecker
from .modular import ModuleBoundaryChecker

__all__ = ["register"]


def register(linter: PyLinter) -> None:
    """Register FastSprout's import and facade checks."""
    linter.register_checker(ModuleExportsChecker(linter))
    linter.register_checker(ModuleBoundaryChecker(linter))
