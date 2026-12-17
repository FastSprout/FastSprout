from typing import Annotated
from uuid import UUID

import pytest
from pydantic import ValidationError

from fastsprout.core import BaseSchema, Field
from fastsprout.core.exceptions import FastSproutTypeError


def test_numeric_constraints_validate_values() -> None:
    class ItemSchema(BaseSchema):
        quantity: Field[int] = Field(ge=0, le=1)

    assert ItemSchema(quantity=1).quantity == 1
    with pytest.raises(ValidationError):
        ItemSchema(quantity=2)


@pytest.mark.parametrize("annotation", [str, UUID])
def test_numeric_constraints_reject_incompatible_types(
    annotation: type,
) -> None:
    with pytest.raises(FastSproutTypeError, match="Numeric constraints"):
        type(
            "ItemSchema",
            (BaseSchema,),
            {
                "__annotations__": {"value": annotation},
                "value": Field(ge=0, le=1),
            },
        )


def test_optional_numeric_field() -> None:
    class ItemSchema(BaseSchema):
        value: Field[int | None] = Field(default=None, ge=0)

    assert ItemSchema().value is None
    with pytest.raises(ValidationError):
        ItemSchema(value=-1)


def test_numeric_constraints_inside_annotated() -> None:
    with pytest.raises(FastSproutTypeError, match="Numeric constraints"):

        class InvalidSchema(BaseSchema):
            value: Field[Annotated[str, "description"]] = Field(ge=0)
