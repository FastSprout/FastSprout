"""Exercise the shared contract against a real isolated data service."""

from fastsprout.actions import DataS
from fastsprout.testing.actions import BaseTestDataS
from fastsprout.testing.actions.operations import operation_for_test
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


@pytest.mark.parametrize(
    ("name", "operation"),
    [
        ("test_create_entity", "create"),
        ("test_created_entity_exists", "exists"),
        ("test_created_entity_is_counted", "count"),
        ("test_created_entity_is_listed", "list"),
        ("test_find_all_selected_entity", "find_all"),
        ("test_bulk_update", "bulk_update"),
        ("test_update_by_query_result", "update_by_query"),
        ("test_getter", None),
        ("test_field_lengths", None),
    ],
)
def test_operation_selection(name: str, operation: str | None) -> None:
    assert operation_for_test(name) == operation


@pytest.mark.parametrize(
    "name",
    [
        name
        for name in vars(BaseTestDataS)
        if name.startswith("test_") and not name.startswith("test_field_")
    ],
)
def test_contract_operation_is_recognized(name: str) -> None:
    assert operation_for_test(name) is not None


def test_custom_tests_are_not_skipped(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        """
        import pytest
        from fastsprout.actions import DataS
        from fastsprout.testing.actions import BaseTestDataS
        from fastsprout.testing.data import TestSQLite
        from tests.fastsprout.testing.actions.entities import BookEntity

        class LimitedService(DataS[BookEntity]):
            operations = frozenset({"get"})

        class TestLimited(BaseTestDataS[BookEntity]):
            service = LimitedService
            backend = TestSQLite

            @pytest.mark.parametrize("case", [1, 2])
            async def test_delete_created_entity(self, case):
                raise AssertionError("disabled operation must be skipped")

            @pytest.mark.parametrize("case", [1, 2])
            async def test_delete_user_check(self, case):
                assert case > 0
        """
    )
    result = pytester.runpytest_subprocess(
        "-o",
        "addopts=",
        "-q",
        "-k",
        "test_delete_created_entity or test_delete_user_check",
    )
    outcomes = result.parseoutcomes()
    assert outcomes.get("passed") == 2
    assert outcomes.get("skipped") == 2
    assert outcomes.get("failed", 0) == 0


def test_contract_fails_for_an_incorrect_count(
    pytester: pytest.Pytester,
) -> None:
    pytester.makepyfile(
        """
        import pytest
        from fastsprout.actions import DataS
        from fastsprout.testing.actions import BaseTestDataS
        from fastsprout.testing.data import TestSQLite
        from tests.fastsprout.testing.actions.entities import BookEntity

        class IncorrectCount(DataS[BookEntity]):
            async def count(self):
                return 0

        class TestIncorrectCount(BaseTestDataS[BookEntity]):
            service = IncorrectCount
            backend = TestSQLite
        """
    )
    result = pytester.runpytest_subprocess(
        "-o", "addopts=", "-q", "-k", "is_counted"
    )
    result.assert_outcomes(failed=1, deselected=17)


@pytest.mark.parametrize(
    ("method", "result", "selection"),
    [
        ("get", "BookEntity(title='ghost')", "get_created"),
        ("delete", "1", "delete_created"),
        ("update", "BookEntity(title='ghost')", "update_created"),
        ("patch", "BookEntity(title='ghost')", "patch_created"),
    ],
)
def test_contract_rejects_results_for_missing_entity(
    pytester: pytest.Pytester, method: str, result: str, selection: str
) -> None:
    pytester.makepyfile(
        f"""
        from fastsprout.actions import DataS
        from fastsprout.testing.actions import BaseTestDataS
        from fastsprout.testing.data import TestSQLite
        from tests.fastsprout.testing.actions.entities import BookEntity

        class IncorrectService(DataS[BookEntity]):
            async def {method}(self, *args):
                return {result}

        class TestIncorrectService(BaseTestDataS[BookEntity]):
            service = IncorrectService
            backend = TestSQLite
        """
    )
    outcome = pytester.runpytest_subprocess(
        "-o", "addopts=", "-q", "-k", selection
    )
    outcome.assert_outcomes(failed=1, deselected=17)
