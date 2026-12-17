import ast

import pytest

from fastsprout.interfaces.common.implementation.source import Raises
from fastsprout.interfaces.common.implementation.source.resolution import (
    catches,
    resolve,
)


def test_resolve_closure_without_executing_application_code() -> None:
    value = 42

    def action() -> int:
        return value

    expression = ast.parse("value", mode="eval").body
    assert resolve(expression, action) == 42

    call = ast.parse("value()", mode="eval").body
    assert resolve(call, action) is None


def test_catches_resolves_exception_types() -> None:
    def action() -> None:
        pass

    types = ast.parse("(ValueError, KeyError)", mode="eval").body
    assert catches(types, ValueError, action) is True
    assert catches(types, TypeError, action) is False


@pytest.mark.parametrize(
    ("code", "expression"),
    [
        (
            "error: HTTPException = HTTPException(404)\nraise error",
            "HTTPException(404)",
        ),
        (
            "error = HTTPException(404)\nraise error from None",
            "HTTPException(404)",
        ),
        (
            "error = HTTPException(404)\nraise error from rewrite(error)",
            "error",
        ),
        (
            "error = HTTPException(404)\nerror.status_code = 429\nraise error",
            "error",
        ),
    ],
)
def test_raised_local_value_is_resolved_only_when_adjacent(
    code: str, expression: str
) -> None:
    visitor = Raises()
    visitor.visit_statements(ast.parse(code).body)
    assert [ast.unparse(error) for error, _ in visitor.calls] == [expression]
