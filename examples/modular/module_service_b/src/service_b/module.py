"""Module declaration; importing it never creates settings or services."""

from fastsprout.core import DependencyInjector
from fastsprout.modular import Module

from .actions.prepare_quote import prepare_quote
from .facade import PrepareQuoteable, ServiceBFacade, ServiceBSettings

__all__ = ["module"]


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[PrepareQuoteable] = lambda: prepare_quote


module: Module[ServiceBFacade, type[ServiceBSettings]] = Module(
    ServiceBFacade, ServiceBSettings, configure=configure
)
