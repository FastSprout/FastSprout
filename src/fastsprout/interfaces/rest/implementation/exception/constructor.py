"""Find simple, fixed-status HTTP exception constructors without executing them."""

import ast
import builtins
import inspect
from functools import lru_cache
from textwrap import dedent
from types import FunctionType
from typing import TypeGuard

from fastapi import HTTPException
from starlette.exceptions import HTTPException as StarletteHTTPException

from fastsprout.interfaces.common.implementation.source import function_source

__all__ = ["fixed_constructor"]


@lru_cache(maxsize=256)
def constructor_call(source: str) -> ast.Call | None:
    tree = ast.parse(dedent(source))
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None
    function = tree.body[0]
    arguments = function.args
    if function.decorator_list or arguments.vararg or arguments.kwarg:
        return None
    body = (
        function.body[1:]
        if ast.get_docstring(function) is not None
        else function.body
    )
    if len(body) != 1 or not isinstance(body[0], ast.Expr):
        return None
    call = body[0].value
    return call if is_super_call(call) else None


def is_super_call(call: ast.expr) -> TypeGuard[ast.Call]:
    if not isinstance(call, ast.Call) or not isinstance(
        call.func, ast.Attribute
    ):
        return False
    owner = call.func.value
    names = ("status_code", "detail", "headers")
    return not (
        call.func.attr != "__init__"
        or not isinstance(owner, ast.Call)
        or not isinstance(owner.func, ast.Name)
        or owner.func.id != "super"
        or owner.args
        or owner.keywords
        or len(call.args) > len(names)
        or any(isinstance(argument, ast.Starred) for argument in call.args)
        or any(
            keyword.arg not in names[len(call.args) :]
            for keyword in call.keywords
        )
        or len({keyword.arg for keyword in call.keywords}) != len(call.keywords)
    )


def binds_class(initializer: FunctionType, exception: type) -> bool:
    cells = dict(
        zip(
            initializer.__code__.co_freevars,
            initializer.__closure__ or (),
            strict=False,
        )
    )
    try:
        return (
            "__class__" in cells
            and cells["__class__"].cell_contents is exception
        )
    except ValueError:
        return False


def constructor_owner(exception: type) -> type | None:
    if (
        type(exception) is not type
        or any("status_code" in vars(base) for base in exception.__mro__)
        or any(
            inspect.getattr_static(exception, name)
            is not inspect.getattr_static(HTTPException, name)
            for name in ("__new__", "__setattr__", "__getattribute__")
        )
    ):
        return None
    mro = exception.__mro__
    owner = next(base for base in mro if "__init__" in vars(base))
    for base in (HTTPException, StarletteHTTPException):
        if (
            owner.__bases__ == (base,)
            and mro[mro.index(owner) + 1 :] == base.__mro__
        ):
            return owner
    return None


def constructor_signature(
    initializer: FunctionType,
) -> inspect.Signature | None:
    code = initializer.__code__
    defaults = initializer.__defaults__
    keyword_defaults = initializer.__kwdefaults__
    if (
        not code.co_argcount
        or (defaults is not None and type(defaults) is not tuple)
        or (
            keyword_defaults is not None
            and (
                type(keyword_defaults) is not dict
                or any(type(name) is not str for name in keyword_defaults)
            )
        )
    ):
        return None
    defaults = defaults or ()
    keyword_defaults = keyword_defaults or {}
    if len(defaults) > code.co_argcount:
        return None
    empty = inspect.Parameter.empty
    boundary = code.co_argcount - len(defaults)
    parameters = []
    for index in range(1, code.co_argcount + code.co_kwonlyargcount):
        name = code.co_varnames[index]
        if index < code.co_argcount:
            kind = (
                inspect.Parameter.POSITIONAL_ONLY
                if index < code.co_posonlyargcount
                else inspect.Parameter.POSITIONAL_OR_KEYWORD
            )
            default = defaults[index - boundary] if index >= boundary else empty
        else:
            kind = inspect.Parameter.KEYWORD_ONLY
            default = keyword_defaults.get(name, empty)
        parameters.append(inspect.Parameter(name, kind, default=default))
    return inspect.Signature(parameters)


def fixed_constructor(
    exception: type,
) -> tuple[FunctionType, ast.Call, inspect.Signature] | None:
    owner = constructor_owner(exception)
    if owner is None:
        return None
    initializer = vars(owner)["__init__"]
    if (
        not isinstance(initializer, FunctionType)
        or "super" in initializer.__code__.co_freevars
        or "super" in initializer.__code__.co_varnames
        or initializer.__globals__.get("super", builtins.super)
        is not builtins.super
        or not binds_class(initializer, owner)
    ):
        return None
    if (signature := constructor_signature(initializer)) is None or (
        source := function_source(initializer)
    ) is None:
        return None
    try:
        call = constructor_call(source)
    except SyntaxError:
        return None
    return (initializer, call, signature) if call is not None else None
