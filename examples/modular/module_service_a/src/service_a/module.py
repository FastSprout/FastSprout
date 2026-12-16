"""Module declaration; importing it never creates settings or services."""

from fastsprout.core import DependencyInjector
from fastsprout.modular import Module

from .actions.pricing import PricingService
from .facade import Pricingable, ServiceAFacade, ServiceASettings

__all__ = ["module"]


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[Pricingable] = PricingService


module = Module(ServiceAFacade, ServiceASettings, configure=configure)
