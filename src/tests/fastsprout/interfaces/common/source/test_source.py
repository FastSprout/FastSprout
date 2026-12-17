import ast
from types import CodeType

import pytest

from fastsprout.interfaces.common.implementation.source import (
    Raises,
    branches,
    definitions,
    return_calls,
)


def test_return_calls_follow_reachable_branches() -> None:
    source = """\
def operation(flag):
    if False:
        return hidden()
    return first() if flag else second()
"""
    assert [
        ast.unparse(call) for call in return_calls(source, "operation")
    ] == [
        "first()",
        "second()",
    ]


def test_finally_literal_return_replaces_original_exception() -> None:
    # given
    source = ast.parse(
        "try:\n    raise Original()\nfinally:\n    if True:\n        return\n"
    )
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert visitor.calls == []


@pytest.mark.parametrize("condition", ["not True", "not not False"])
def test_source_analysis_skips_negated_literal_branch(condition: str) -> None:
    source = ast.parse(
        f"if {condition}:\n    raise HiddenError()\nelse:\n    raise VisibleError()\n"
    )
    visitor = Raises()
    visitor.visit_statements(source.body)
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "VisibleError()"
    ]


def test_source_analysis_stops_after_negated_literal_branch() -> None:
    source = ast.parse("if not False:\n    return\nraise HiddenError()\n")
    visitor = Raises()
    visitor.visit_statements(source.body)
    assert visitor.calls == []


def test_source_analysis_skips_negated_literal_loop() -> None:
    source = ast.parse(
        "while not True:\n    raise HiddenError()\nelse:\n    raise VisibleError()\n"
    )
    visitor = Raises()
    visitor.visit_statements(source.body)
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "VisibleError()"
    ]


def test_conditional_expression_keeps_dynamic_negation() -> None:
    expression = ast.parse("one if not flag else two", mode="eval").body
    assert [ast.unparse(branch) for branch in branches(expression)] == [
        "one",
        "two",
    ]


def test_conditional_expression_skips_negated_literal() -> None:
    expression = ast.parse("one if not True else two", mode="eval").body
    assert [ast.unparse(branch) for branch in branches(expression)] == ["two"]


@pytest.mark.parametrize(
    "condition",
    [
        "0",
        "''",
        "None",
        "0.0",
        "[]",
        "()",
        "{}",
        "not not []",
        "[*()]",
        "{**{}}",
        "{*[]}",
    ],
)
def test_source_analysis_skips_falsy_literal_branches(condition: str) -> None:
    # given
    source = ast.parse(
        f"if {condition}:\n    raise HiddenError()\nelse:\n    raise VisibleError()\n"
    )
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "VisibleError()"
    ]


def test_source_analysis_stops_after_truthy_literal_branch() -> None:
    # given
    source = ast.parse("if 1:\n    return\nraise HiddenError()\n")
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert visitor.calls == []


@pytest.mark.parametrize("condition", ["0", "[]", "{}"])
def test_source_analysis_visits_else_for_falsy_literal_loop(
    condition: str,
) -> None:
    # given
    source = ast.parse(
        f"while {condition}:\n    raise HiddenError()\nelse:\n    raise VisibleError()\n"
    )
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "VisibleError()"
    ]


def test_source_analysis_keeps_dynamic_loop_and_else() -> None:
    # given
    source = ast.parse(
        "while condition:\n    raise LoopError()\nelse:\n    raise ElseError()\n"
    )
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "LoopError()",
        "ElseError()",
    ]


@pytest.mark.parametrize(
    "iterable", ["[]", "()", "{}", "''", "b''", "[*[]]", "{**{**{}}}", "(*{},)"]
)
def test_source_analysis_skips_empty_literal_for_loop(iterable: str) -> None:
    source = ast.parse(
        f"for item in {iterable}:\n    raise HiddenError()\nelse:\n    raise VisibleError()\nraise LaterError()\n"
    )
    visitor = Raises()
    visitor.visit_statements(source.body)
    assert [ast.unparse(error) for error, _ in visitor.calls] == [
        "VisibleError()"
    ]


@pytest.mark.parametrize(
    "iterable",
    [
        "values",
        "[1]",
        "(*values,)",
        "{1}",
        "{1: 2}",
        "'x'",
        "[*values]",
        "{**values}",
        "{**[]}",
    ],
)
def test_source_analysis_keeps_possible_for_loop(iterable: str) -> None:
    source = ast.parse(f"for item in {iterable}:\n    raise LoopError()\n")
    visitor = Raises()
    visitor.visit_statements(source.body)
    assert [ast.unparse(error) for error, _ in visitor.calls] == ["LoopError()"]


def test_source_analysis_keeps_domain_errors_and_handler_context() -> None:
    # given
    source = ast.parse(
        """
try:
    if False:
        raise InvisibleError()
    raise DomainError("missing")
except LookupError:
    pass
"""
    )
    visitor = Raises()

    # when
    visitor.visit_statements(source.body)

    # then
    assert len(visitor.calls) == 1
    error, handlers = visitor.calls[0]
    assert ast.unparse(error) == "DomainError('missing')"
    assert len(handlers) == 1
    assert handlers[0].handlers[0].type is not None
    assert ast.unparse(handlers[0].handlers[0].type) == "LookupError"


def test_source_definitions_keep_python_qualified_names() -> None:
    # given
    source = ast.parse(
        """
class Catalog:
    async def lookup(self):
        pass

def outer():
    def inner():
        pass
    class Nested:
        def action(self):
            pass
"""
    )

    # when
    names = [name for name, _, _ in definitions(source)]

    # then
    assert names == [
        "Catalog.lookup",
        "outer",
        "outer.<locals>.inner",
        "outer.<locals>.Nested.action",
    ]


def test_source_definitions_keep_distinct_same_named_functions() -> None:
    # given
    source = ast.parse(
        "if condition:\n    def action(): pass\nelse:\n    def action(): pass\n"
    )

    # when
    found = list(definitions(source))

    # then
    assert [name for name, _, _ in found] == ["action", "action"]
    assert found[0][1] != found[1][1]


def test_source_definition_uses_compiled_decorator_line() -> None:
    # given
    text = "@(\n    decorator\n)\ndef action():\n    pass\n"
    source = ast.parse(text)
    compiled = compile(text, "module.py", "exec")
    action = next(
        value for value in compiled.co_consts if isinstance(value, CodeType)
    )

    # when
    name, line, _ = next(definitions(source))

    # then
    assert (name, line) == (action.co_qualname, action.co_firstlineno)
