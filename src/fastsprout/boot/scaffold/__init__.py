"""Generate module projects with the bundled templates and standard tooling."""

from .generator import generate_module
from .project import Layer, ModuleDependency

__all__ = ["Layer", "ModuleDependency", "generate_module"]
