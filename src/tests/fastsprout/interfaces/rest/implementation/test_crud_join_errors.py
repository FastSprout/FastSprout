"""Invalid CRUD joins report framework configuration errors."""

import pytest

from fastsprout.actions import Join
from fastsprout.actions.service.datas.join import declared_joins
from fastsprout.actions.service.datas.protocols.joinable import (
    JoinFieldReadable,
)
from fastsprout.core import UUID, FastSproutError
from fastsprout.interfaces.common.implementation.datas.read import read_model

from .test_crud_join import PublicationEntity, PublisherEntity


class UnhashableField:
    entity_cls = PublicationEntity

    @property
    def name(self) -> list[str]:
        return []

    def __call__(self, entity: PublicationEntity) -> UUID | None:
        return entity.publisher_id


class NonCallableField:
    entity_cls = PublicationEntity
    name = "publisher_id"


@pytest.mark.parametrize("name", [None, 42])
def test_invalid_join_name_is_a_framework_error(name: str) -> None:
    # given
    join = Join(PublicationEntity.publisher_id, PublisherEntity, name=name)

    # when
    with pytest.raises(FastSproutError) as error:
        declared_joins((join,), PublicationEntity, frozenset({"publisher_id"}))

    # then
    assert "join name" in str(error.value)


@pytest.mark.parametrize(
    "field", [None, object(), UnhashableField(), NonCallableField()]
)
def test_invalid_join_field_is_a_framework_error(
    field: JoinFieldReadable[PublicationEntity, UUID],
) -> None:
    # given
    join = Join(field, PublisherEntity, name="publisher")

    # when
    with pytest.raises(FastSproutError) as error:
        declared_joins((join,), PublicationEntity, frozenset({"publisher_id"}))

    # then
    assert "readable field" in str(error.value)


@pytest.mark.parametrize("target", [None, 42, str])
def test_invalid_join_target_is_a_framework_error(
    target: type[PublisherEntity],
) -> None:
    # given
    join = Join(PublicationEntity.publisher_id, target, name="publisher")

    # when
    with pytest.raises(FastSproutError) as error:
        read_model(PublicationEntity, frozenset({"publisher_id"}), (join,))

    # then
    assert "Invalid DataS CRUD join" in str(error.value)
