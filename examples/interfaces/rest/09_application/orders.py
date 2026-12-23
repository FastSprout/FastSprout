"""Declare REST actions and settings for one module."""

from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import rest
from fastsprout.modular import BaseSettings


class OrdersSettings(BaseSettings):
    pending: int = 5


class PendingOrdersSchema(BaseSchema):
    count: int


@rest.query
async def pending(settings: OrdersSettings = Depends()) -> PendingOrdersSchema:
    return PendingOrdersSchema(count=settings.pending)
