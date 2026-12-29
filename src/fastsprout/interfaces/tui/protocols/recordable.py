"""DataS read operations used by terminal tables."""

from typing import Protocol

from pydantic import BaseModel

from fastsprout.actions.service.datas import Page
from fastsprout.core import BaseSchema, IdentificatorType
from fastsprout.data.entity import Entitieable

__all__ = ["Recordable"]


class Recordable(Protocol):
    @property
    def entity(self) -> type[Entitieable[IdentificatorType, object]]: ...
    @property
    def operations(self) -> frozenset[str]: ...
    @property
    def filter_schema(self) -> type[BaseSchema] | None: ...

    async def list(self, *, filters: BaseSchema | None) -> Page[BaseModel]: ...
    async def get(self, key: IdentificatorType, /) -> object: ...
