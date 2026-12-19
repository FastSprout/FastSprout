from fastsprout.actions import DataS, Page
from fastsprout.core import Depends
from fastsprout.testing.core import then, when

from ...common import LimitedPage, Record
from .test_dependencies import CheckDelete


class ConfiguredRecordsService(DataS[Record]):
    config = DataS.options(
        chunk_size=2,
        dependencies=(Depends(CheckDelete()),),
        operations=frozenset({"get", "exists"}),
        page=LimitedPage[Record],
    )


class InheritedRecordsService(ConfiguredRecordsService): ...


class TestServiceOptions:
    @when("a configured service and its subclass are constructed")
    def configured_services(
        self,
    ) -> tuple[
        ConfiguredRecordsService,
        InheritedRecordsService,
        ConfiguredRecordsService,
    ]:
        return (
            ConfiguredRecordsService(),
            InheritedRecordsService(),
            ConfiguredRecordsService(
                chunk_size=3,
                dependencies=[],
                operations=frozenset({"count"}),
                page=Page[Record],
            ),
        )

    @then("class options are inherited and constructor options override them")
    def test_configured_service_options(
        self,
        configured_services: tuple[
            ConfiguredRecordsService,
            InheritedRecordsService,
            ConfiguredRecordsService,
        ],
    ) -> None:
        configured, inherited, overridden = configured_services
        for service in (configured, inherited):
            assert service.chunk_size == 2
            assert isinstance(service.dependencies[0].dependency, CheckDelete)
            assert service.operations == frozenset({"get", "exists"})
            assert service.page_schema is LimitedPage[Record]
        assert overridden.chunk_size == 3
        assert overridden.dependencies == []
        assert overridden.operations == frozenset({"count"})
        assert overridden.page_schema is Page[Record]
