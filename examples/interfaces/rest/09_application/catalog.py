"""Declare REST actions and settings for one module."""

from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import rest
from fastsprout.modular import BaseSettings


class CatalogSettings(BaseSettings):
    stock: int = 20


class StockSchema(BaseSchema):
    quantity: int


@rest.query
async def stock(settings: CatalogSettings = Depends()) -> StockSchema:
    return StockSchema(quantity=settings.stock)
