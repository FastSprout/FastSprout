"""Exercise DataS dependencies through bulk REST operations."""

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .test_crud import configure
from .test_datas_declaration import ProductEntity


async def test_bulk_routes_run_datas_dependencies_for_each_chunk() -> None:
    # given
    calls: list[str] = []

    def audit(operation: str) -> None:
        calls.append(operation)

    @rest
    class ProductsService(DataS[ProductEntity]):
        config = DataS.options(dependencies=(Depends(audit),), chunk_size=2)

    class Catalog(Facade):
        products: ProductsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))
    async with (
        TestSQLite(ProductEntity),
        TestRest(api.asgi(Boot(api))) as client,
    ):
        base = "/api/catalog/v0/products"
        values = [
            {"name": name, "price": 1, "description": None}
            for name in ("A", "B", "C")
        ]

        # when
        created = await client.post(f"{base}/bulk", json=values)
        identifiers = [item["id"] for item in created.json()]
        updates = [{"id": key, "price": 2} for key in identifiers]
        updated = await client.put(f"{base}/bulk", json=updates)
        patched = await client.patch(f"{base}/bulk", json=updates)
        upserted = await client.post(
            f"{base}/bulk/upsert",
            json=[
                {"id": key, **value}
                for key, value in zip(identifiers, values, strict=True)
            ],
        )
        deleted = await client.request(
            "DELETE", f"{base}/bulk", json=identifiers
        )

        # then
        assert [
            response.status_code
            for response in (created, updated, patched, upserted, deleted)
        ] == [201, 200, 200, 200, 200]
        assert calls == [
            "bulk_create",
            "bulk_create",
            "bulk_update",
            "bulk_update",
            "bulk_patch",
            "bulk_patch",
            "bulk_upsert",
            "bulk_upsert",
            "bulk_delete",
            "bulk_delete",
        ]
