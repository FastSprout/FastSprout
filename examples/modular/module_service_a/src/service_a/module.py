"""Module declaration; importing it never creates settings or services."""

from fastsprout.core import DependencyInjector
from fastsprout.modular import Module

from .actions.pricing import Pricing
from .facade import Pricingable, ServiceAFacade, ServiceASettings

__all__ = ["module"]


def configure(injector: DependencyInjector) -> None:
    if ServiceASettings not in injector.dependency_providers:
        settings = ServiceASettings()
        injector.dependency_providers[ServiceASettings] = lambda: settings
    injector.dependency_providers[Pricingable] = Pricing


module: Module[ServiceAFacade, ServiceASettings] = Module(
    ServiceAFacade, configure=configure
)
