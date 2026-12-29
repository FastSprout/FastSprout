"""Override synthetic batch data in the shared DataS checks."""

from fastsprout.actions import DataS
from fastsprout.core import UUID, Field, ReadField
from fastsprout.data.backend.sql import SQLEntity
from fastsprout.data.backend.sql.helpers import PrimaryKey
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.core import given
from fastsprout.testing.data import TestSQLite


class AlbumEntity(SQLEntity[UUID]):
    id: ReadField[UUID] = PrimaryKey("id")
    title: Field[str]


class AlbumsService(DataS[AlbumEntity]): ...


class TestAlbums(BaseTestDataS[AlbumEntity]):
    service = AlbumsService
    backend = TestSQLite

    @given("albums with specific titles")
    def bulk_entities(self) -> list[AlbumEntity]:
        return [AlbumEntity(title="Blue"), AlbumEntity(title="Green")]

    @given("the updated albums")
    def bulk_updated_entities(
        self, bulk_entities: list[AlbumEntity]
    ) -> list[AlbumEntity]:
        return [
            AlbumEntity(id=album.id, title=f"{album.title} Deluxe")
            for album in bulk_entities
        ]
