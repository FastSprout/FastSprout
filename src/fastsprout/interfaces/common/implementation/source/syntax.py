"""Analyze source control flow without executing application code."""

import ast
from collections.abc import Callable, Iterator
from functools import lru_cache
from textwrap import dedent

from .literals import empty_iterable, literal_truth
from .resolution import inline_local

__all__ = [
    "HandlerGroups",
    "Raises",
    "branches",
    "definitions",
    "return_calls",
]

type HandlerGroups = tuple[ast.Try | ast.TryStar, ...]


def definitions(
    node: ast.AST, prefix: str = ""
) -> Iterator[tuple[str, int, ast.FunctionDef | ast.AsyncFunctionDef]]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        name = f"{prefix}{node.name}"
        line = min(
            (node.lineno, *(item.lineno for item in node.decorator_list))
        )
        yield name, line, node
        prefix = f"{name}.<locals>."
        children = iter(node.body)
    elif isinstance(node, ast.ClassDef):
        prefix = f"{prefix}{node.name}."
        children = iter(node.body)
    else:
        children = ast.iter_child_nodes(node)
    for child in children:
        yield from definitions(child, prefix)


def branches(
    expression: ast.expr,
    truth: Callable[[ast.expr], bool | None] = literal_truth,
) -> Iterator[ast.expr]:
    if not isinstance(expression, ast.IfExp):
        yield expression
    elif (condition := truth(expression.test)) is not None:
        yield from branches(
            expression.body if condition else expression.orelse, truth
        )
    else:
        yield from branches(expression.body, truth)
        yield from branches(expression.orelse, truth)


def overriding_branch(statement: ast.If) -> bool | None:
    condition = literal_truth(statement.test)
    branches: tuple[list[ast.stmt], ...] = (statement.body, statement.orelse)
    if condition is not None:
        branches = (statement.body if condition else statement.orelse,)
    if all(overriding_finally(branch) is not None for branch in branches):
        return True
    items = (item for branch in branches for item in branch)
    nodes = (node for item in items for node in ast.walk(item))
    if any(isinstance(node, ast.Raise) and node.exc is None for node in nodes):
        return False
    return None


def overriding_finally(statements: list[ast.stmt]) -> list[ast.stmt] | None:
    for index, statement in enumerate(statements):
        if (
            isinstance(statement, ast.If)
            and (overridden := overriding_branch(statement)) is not None
        ):
            return statements[: index + 1] if overridden else None
        if isinstance(statement, ast.Raise) and statement.exc is None:
            return None
        if isinstance(statement, ast.Return | ast.Break | ast.Continue) or (
            isinstance(statement, ast.Raise) and statement.exc is not None
        ):
            return statements[: index + 1]
    return None


def terminates(statement: ast.stmt) -> bool:
    if isinstance(statement, ast.Try | ast.TryStar):
        return any(terminates(item) for item in statement.finalbody) or (
            not statement.handlers
            and any(terminates(item) for item in statement.body)
        )
    if isinstance(statement, ast.If):
        if (condition := literal_truth(statement.test)) is not None:
            branch = statement.body if condition else statement.orelse
            return any(terminates(item) for item in branch)
        return any(terminates(item) for item in statement.body) and any(
            terminates(item) for item in statement.orelse
        )
    if (
        isinstance(statement, ast.While)
        and literal_truth(statement.test) is False
    ) or (isinstance(statement, ast.For) and empty_iterable(statement.iter)):
        return any(terminates(item) for item in statement.orelse)
    return isinstance(
        statement, ast.Return | ast.Raise | ast.Break | ast.Continue
    )


class Raises(ast.NodeVisitor):
    def __init__(self) -> None:
        self.calls: list[tuple[ast.expr, HandlerGroups]] = []
        self.handlers: HandlerGroups = ()

    def visit_Raise(self, node: ast.Raise) -> None:
        if node.exc is not None:
            self.calls.extend(
                (item, self.handlers)
                for item in branches(node.exc)
                if isinstance(item, ast.Call | ast.Name | ast.Attribute)
            )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        pass

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        pass

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        pass

    def visit_If(self, node: ast.If) -> None:
        if (condition := literal_truth(node.test)) is not None:
            self.visit_statements(node.body if condition else node.orelse)
        else:
            self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        if literal_truth(node.test) is False:
            self.visit_statements(node.orelse)
        else:
            self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        if empty_iterable(node.iter):
            self.visit_statements(node.orelse)
        else:
            self.generic_visit(node)

    def visit_statements(self, statements: list[ast.stmt]) -> None:
        previous = None
        for statement in statements:
            self.visit(inline_local(previous, statement))
            if terminates(statement):
                break
            previous = statement

    def generic_visit(self, node: ast.AST) -> None:
        for _, value in ast.iter_fields(node):
            if (
                isinstance(value, list)
                and value
                and isinstance(value[0], ast.stmt)
            ):
                self.visit_statements(value)
                continue
            for child in value if isinstance(value, list) else (value,):
                if isinstance(child, ast.AST):
                    self.visit(child)

    def visit_Try(self, node: ast.Try | ast.TryStar) -> None:
        if (finalbody := overriding_finally(node.finalbody)) is not None:
            return self.visit_statements(finalbody)
        orelse = [] if any(map(terminates, node.body)) else node.orelse
        previous = self.handlers
        self.handlers = (*previous, node)
        self.visit_statements(node.body)
        self.handlers = previous
        for body in (orelse, node.finalbody, *(h.body for h in node.handlers)):
            self.visit_statements(body)

    def visit_TryStar(self, node: ast.TryStar) -> None:
        self.visit_Try(node)


class Returns(Raises):
    def __init__(self) -> None:
        super().__init__()
        self.returns: list[ast.Call] = []

    def visit_Return(self, node: ast.Return) -> None:
        if node.value is not None:
            self.returns.extend(
                value
                for value in branches(node.value)
                if isinstance(value, ast.Call)
            )


@lru_cache(maxsize=256)
def return_calls(source: str, name: str) -> tuple[ast.Call, ...]:
    try:
        tree = ast.parse(dedent(source))
    except SyntaxError:
        return ()
    for node in tree.body:
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.name == name
        ):
            visitor = Returns()
            visitor.visit_statements(node.body)
            return tuple(visitor.returns)
    return ()
