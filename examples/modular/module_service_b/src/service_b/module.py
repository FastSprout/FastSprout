"""Module declaration; importing it never creates settings or services."""

from fastsprout.core import DependencyInjector
from fastsprout.modular import Module

from .actions.prepare_quote import prepare_quote
from .facade import PrepareQuoteable, ServiceBFacade, ServiceBSettings

__all__ = ["module"]


def configure(injector: DependencyInjector) -> None:
    if ServiceBSettings not in injector.dependency_providers:
        settings = ServiceBSettings()
        injector.dependency_providers[ServiceBSettings] = lambda: settings
    injector.dependency_providers[PrepareQuoteable] = lambda: prepare_quote


module: Module[ServiceBFacade, ServiceBSettings] = Module(
    ServiceBFacade, configure=configure
)
