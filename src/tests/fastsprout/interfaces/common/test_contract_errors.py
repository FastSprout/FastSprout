from __future__ import annotations

import pytest

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.contract import action_contract


@pytest.mark.parametrize(
    "broken", ["cycle", "annotation", "attribute", "syntax", "signature"]
)
def test_invalid_action_contract_raises_framework_error(broken: str) -> None:
    # given
    def invalid(value: int) -> int:
        return value

    if broken == "cycle":
        vars(invalid)["__wrapped__"] = invalid
    elif broken in {"annotation", "attribute", "syntax"}:
        invalid.__annotations__["value"] = {
            "annotation": "MissingType",
            "attribute": "str.MissingType",
            "syntax": "[",
        }[broken]
    else:
        vars(invalid)["__signature__"] = "invalid"

    # when
    with pytest.raises(
        FastSproutError, match="Cannot inspect action invalid"
    ) as error:
        action_contract(BoundAction(invalid, "invalid", (), ()))

    # then
    assert isinstance(
        error.value.__cause__,
        AttributeError | NameError | SyntaxError | TypeError | ValueError,
    )


class AnnotationError(FastSproutError, TypeError):
    pass


def invalid_annotation() -> object:
    raise AnnotationError("invalid annotation")


def test_framework_annotation_error_keeps_its_type() -> None:
    def annotated(value: int) -> None:
        pass

    annotated.__annotations__["value"] = "invalid_annotation()"
    with pytest.raises(AnnotationError, match="invalid annotation"):
        action_contract(BoundAction(annotated, "annotated", (), ()))
