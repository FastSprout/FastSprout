"""Declare a CLI execution mode in Python.

Run: fastsprout boot run --application examples.boot.modes:modes --mode console
"""

from fastsprout.boot import Boot
from fastsprout.modular import Module

from .action_adapter import Console, PricesService

console = Console()
console.include(Module.from_namespace(PricesService.__module__))
modes = {"console": Boot(console)}
