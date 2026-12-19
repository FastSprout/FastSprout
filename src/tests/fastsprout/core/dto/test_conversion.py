from datetime import datetime
from typing import Self

from pydantic import model_validator

from fastsprout.core import BaseSchema, Field, ReadField, Schema, dataclass
from fastsprout.core.dto.conversion import prepare_update

from .test_dto import UserSchema


@dataclass
class EmailUpdateSchema(Schema):
    email: str


class CheckedSchema(BaseSchema):
    id: ReadField[int]
    name: Field[str]

    @model_validator(mode="after")
    def validate_id(self) -> Self:
        if self.id != 123:
            raise ValueError("Invalid id")
        return self


def test_partial_update_validates_using_stored_read_only_fields() -> None:
    # given
    stored = CheckedSchema(id=123, name="Old")
    changes = CheckedSchema.model_construct(name="New")

    # when
    updated = prepare_update(
        CheckedSchema,
        CheckedSchema,
        changes,
        stored,
        partial=True,
        merge_missing=True,
    )

    # then
    assert updated.id == 123
    assert updated.name == "New"


def test_partial_update_preserves_omitted_fields_with_dataclass_schema() -> (
    None
):
    # given
    stored = UserSchema(
        email="old@example.com",
        password="secret",
        password_hash="hash",
        created_at=datetime(2026, 9, 17),
    )

    # when
    updated = prepare_update(
        UserSchema,
        EmailUpdateSchema,
        EmailUpdateSchema(email="new@example.com"),
        stored,
        partial=True,
        merge_missing=True,
    )

    # then
    assert updated.email == "new@example.com"
    assert vars(updated)["password"] == "secret"
