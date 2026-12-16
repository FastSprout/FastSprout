from uuid import UUID

import pytest
from pydantic import ValidationError

from fastsprout.core import BaseSchema, Field
from fastsprout.core.exceptions import FastSproutTypeError


def test_numeric_constraints_validate_values() -> None:
    class Item(BaseSchema):
        quantity: Field[int] = Field(ge=0, le=1)

    assert Item(quantity=1).quantity == 1
    with pytest.raises(ValidationError):
        Item(quantity=2)


@pytest.mark.parametrize("annotation", [str, UUID])
def test_numeric_constraints_reject_incompatible_types(
    annotation: type,
) -> None:
    with pytest.raises(FastSproutTypeError, match="Numeric constraints"):
        type(
            "Item",
            (BaseSchema,),
            {
                "__annotations__": {"value": annotation},
                "value": Field(ge=0, le=1),
            },
        )


def test_optional_numeric_field() -> None:
    class Item(BaseSchema):
        value: Field[int | None] = Field(default=None, ge=0)

    assert Item().value is None
    with pytest.raises(ValidationError):
        Item(value=-1)
