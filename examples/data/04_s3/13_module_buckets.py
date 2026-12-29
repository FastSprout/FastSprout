"""Check the same report in two modules with separate S3 settings.

Set `CATALOG_STORAGE__BUCKET` and `ORDERS_STORAGE__BUCKET` to two test buckets.
Each module can also set its own `STORAGE__REGION` and `STORAGE__ENDPOINT`.
The example only checks whether `report.csv` exists.
"""

import asyncio

from fastsprout.actions import Service, action
from fastsprout.core import BaseSchema, Depends, ValidationError
from fastsprout.data.files import DataF
from fastsprout.data.files.s3 import S3Settings
from fastsprout.modular import BaseSettings, Facade, Module


class StorageSettings(BaseSettings, env_nested_delimiter="__"):
    storage: S3Settings


class CatalogSettings(StorageSettings, env_prefix="CATALOG_"):
    pass


class OrdersSettings(StorageSettings, env_prefix="ORDERS_"):
    pass


class ReportSchema(BaseSchema):
    available: bool


class ReportsService(Service):
    files: DataF = DataF.s3(
        lambda settings=Depends(StorageSettings): settings.storage
    )

    @action
    async def check(self) -> ReportSchema:
        return ReportSchema(available=await self.files.is_file("report.csv"))


class Catalog(Facade):
    reports: ReportsService


class Orders(Facade):
    reports: ReportsService


async def main() -> None:
    try:
        catalog_settings = CatalogSettings.model_validate({})
        orders_settings = OrdersSettings.model_validate({})
    except ValidationError as error:
        if error.errors()[0]["type"] != "missing":
            raise
        print("Set CATALOG_STORAGE__BUCKET and ORDERS_STORAGE__BUCKET.")
        return

    async with (
        Module(Catalog, catalog_settings) as catalog,
        Module(Orders, orders_settings) as orders,
    ):
        catalog_report, orders_report = await asyncio.gather(
            catalog.reports.check(), orders.reports.check()
        )
        print("Catalog", catalog_report.available)
        print("Orders", orders_report.available)


if __name__ == "__main__":
    asyncio.run(main())
