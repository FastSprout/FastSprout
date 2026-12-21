"""Query errors retain their owning schema when dependencies are rebuilt."""

import asyncio
from typing import Annotated

from fastapi import (
    FastAPI,
    Query,
)
from pydantic import Field

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

__all__ = [
    "DefaultSchema",
    "ExplicitSchema",
    "GenericQuery",
    "NestedQueryDefault",
    "OtherSchema",
    "QueryDefault",
    "ResultSchema",
    "annotation_evaluations",
    "app_for",
    "default",
    "explicit",
    "pause",
    "plain_marker",
    "query_marker",
    "unused",
]


class DefaultSchema(BaseSchema):
    price_limit: int = Field(gt=0)


class ExplicitSchema(BaseSchema):
    value: int = Field(alias="priceLimit", gt=0)


class OtherSchema(BaseSchema):
    order_limit: int = Field(gt=0)


class ResultSchema(BaseSchema):
    value: int


type QueryDefault = Annotated[DefaultSchema, Query()]
type NestedQueryDefault = QueryDefault
type GenericQuery[T] = Annotated[T, Query()]


async def default(value: Annotated[DefaultSchema, Query()]) -> DefaultSchema:
    return value


async def explicit(value: Annotated[ExplicitSchema, Query()]) -> ExplicitSchema:
    return value


async def unused() -> None:
    return None


async def pause() -> None:
    await asyncio.sleep(0)


def app_for(facade: type[Facade]) -> FastAPI:
    api = Rest()
    api.include(Module(facade))
    app = api.asgi(Boot(api))
    app.dependency_overrides[unused] = unused
    return app


annotation_evaluations: list[None] = []


def query_marker() -> object:
    annotation_evaluations.append(None)
    return Query()


def plain_marker() -> object:
    annotation_evaluations.append(None)
    return "metadata"
