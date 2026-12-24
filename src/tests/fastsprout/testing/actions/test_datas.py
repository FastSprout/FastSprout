"""Exercise the shared contract against a real isolated data service."""

from fastsprout.actions import DataS
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.core import given, pytest
from fastsprout.testing.data import TestSQLite

from .entities import BookEntity


class BookService(DataS[BookEntity]): ...


class TestBookDataS(BaseTestDataS[BookEntity]):
    service = BookService
    backend = TestSQLite

    @given("a valid book")
    def entity(self) -> BookEntity:
        return BookEntity(title="Dune")

    @given("the updated book")
    def updated_entity(self, entity: BookEntity) -> BookEntity:
        return entity.model_copy(update={"title": "Dune Messiah"})


class TestBookDataSBulk(TestBookDataS):
    @given("distinct books for batch operations")
    def bulk_entities(self) -> list[BookEntity]:
        return [BookEntity(title="Dune"), BookEntity(title="Foundation")]

    @given("changed versions of the same books")
    def bulk_updated_entities(
        self, bulk_entities: list[BookEntity]
    ) -> list[BookEntity]:
        return [
            entity.model_copy(update={"title": f"{entity.title} updated"})
            for entity in bulk_entities
        ]


def test_contract_fails_for_an_incorrect_count(
    pytester: pytest.Pytester,
) -> None:
    pytester.makepyfile(
        """
        import pytest
        from fastsprout.testing.actions import BaseTestDataS
        from tests.fastsprout.testing.actions.entities import BookEntity

        class IncorrectCount:
            async def count(self):
                return 0

            async def create(self, entity):
                return entity

        class TestIncorrectCount(BaseTestDataS[BookEntity]):
            @pytest.fixture
            def data_service(self):
                return IncorrectCount()

            @pytest.fixture
            def entity(self):
                return BookEntity(title="Dune")
        """
    )
    result = pytester.runpytest_subprocess(
        "-o", "addopts=", "-q", "-k", "is_counted"
    )
    result.assert_outcomes(failed=1, deselected=12)
