"""Resolve simple source expressions without executing application code."""

import ast
import builtins
import inspect
from enum import Enum, EnumType
from functools import lru_cache
from textwrap import dedent
from types import FunctionType, ModuleType
from typing import cast

__all__ = ["catches", "direct_return", "inline_local", "resolve"]


def local_value(statement: ast.stmt | None, name: str) -> ast.expr | None:
    match statement:
        case (
            ast.Assign(targets=[ast.Name(id=target)], value=value)
            | ast.AnnAssign(target=ast.Name(id=target), value=value)
        ) if target == name:
            return value
    return None


def inline_local(previous: ast.stmt | None, statement: ast.stmt) -> ast.stmt:
    match statement:
        case ast.Raise(
            exc=ast.Name(id=name), cause=None | ast.Constant(value=None)
        ):
            if (value := local_value(previous, name)) is not None:
                return ast.Raise(exc=value, cause=statement.cause)
        case ast.Return(value=ast.Name(id=name)):
            if (value := local_value(previous, name)) is not None:
                return ast.Return(value=value)
    return statement


@lru_cache(maxsize=256)
def direct_return(source: str) -> ast.expr | None:
    try:
        tree = ast.parse(dedent(source))
    except SyntaxError:
        return None
    match tree.body:
        case [ast.AsyncFunctionDef() | ast.FunctionDef() as function]:
            body = (
                function.body[1:]
                if ast.get_docstring(function) is not None
                else function.body
            )
            match body:
                case [ast.Return(value=value)]:
                    return value
                case [previous, ast.Return(value=ast.Name(id=name))]:
                    return local_value(previous, name)
    return None


def resolve_name(name: str, function: FunctionType) -> object:
    if (
        name in function.__code__.co_freevars
        and function.__closure__ is not None
    ):
        cell = function.__closure__[function.__code__.co_freevars.index(name)]
        try:
            return cell.cell_contents
        except ValueError:
            return None
    if name not in (
        *function.__code__.co_varnames,
        *function.__code__.co_freevars,
        *function.__code__.co_cellvars,
    ):
        return function.__globals__.get(name, vars(builtins).get(name))
    return None


def enum_value(owner: Enum, name: str) -> object:
    enum_type = type(owner)
    if (
        name == "value"
        and inspect.getattr_static(enum_type, "value", None)
        is inspect.getattr_static(Enum, "value")
        and inspect.getattr_static(enum_type, "__getattribute__")
        in (object.__getattribute__, int.__getattribute__)
    ):
        return inspect.getattr_static(owner, "_value_", None)
    return None


def resolve_attribute(owner: object, name: str) -> object:
    kind = type(owner)
    if issubclass(kind, Enum):
        return enum_value(cast(Enum, owner), name)
    if kind is EnumType:
        members = vars(owner).get("_member_map_")
        return members.get(name) if type(members) is dict else None
    if kind is ModuleType:
        return vars(owner).get(name)
    if kind is type:
        return inspect.getattr_static(owner, name, None)
    return None


def resolve(value: ast.expr, function: FunctionType) -> object:
    if isinstance(value, ast.Constant):
        return value.value
    if isinstance(value, ast.Name):
        return resolve_name(value.id, function)
    if isinstance(value, ast.Attribute):
        return resolve_attribute(resolve(value.value, function), value.attr)
    return None


def catches(
    handler: ast.expr | None, exception: type[Exception], function: FunctionType
) -> bool | None:
    if handler is None:
        return True
    if isinstance(handler, ast.Tuple):
        matches = [catches(item, exception, function) for item in handler.elts]
        return True if True in matches else None if None in matches else False
    candidate = resolve(handler, function)
    return issubclass(exception, candidate) if type(candidate) is type else None
