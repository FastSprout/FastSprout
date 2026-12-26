"""Shared test inputs for Service B."""

from fastsprout.core import Schema, dataclass

from service_b.facade import ServiceBFacade


@dataclass
class QuoteInvocationSchema(Schema):
    facade: ServiceBFacade
    label: str
