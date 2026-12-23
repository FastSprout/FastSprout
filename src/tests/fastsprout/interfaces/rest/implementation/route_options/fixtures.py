from pydantic import BaseModel

from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade, Module


@rest(tags=["inner"], description="Inner description")
class InnerService:
    @rest.query(summary="Lookup")
    async def lookup(self) -> int:
        return 1


@rest(tags=["outer"], deprecated=True)
class OuterService:
    inner: InnerService

    def __init__(self) -> None:
        self.inner = InnerService()


class NestedFacade(Facade):
    outer: OuterService

    def __init__(self) -> None:
        self.outer = OuterService()


class Item(BaseModel):
    value: int


@rest(tags=["items"])
class ItemsService:
    @rest.query
    @rest.get("/items/{item_id}")
    async def read(self, item_id: int) -> Item:
        return Item(value=1)

    @rest.put("/items/{item_id}", summary="Replace item", tags=["put"])
    async def replace(self, item_id: int, item: Item) -> Item:
        return item

    @rest.patch(
        "/items/{item_id}", summary="Patch item", tags=["patch"], responses=None
    )
    async def patch(self, item_id: int, item: Item) -> Item:
        return item


class ItemsFacade(Facade):
    items: ItemsService

    def __init__(self) -> None:
        self.items = ItemsService()


nested_module = Module(NestedFacade)
items_module = Module(ItemsFacade)
