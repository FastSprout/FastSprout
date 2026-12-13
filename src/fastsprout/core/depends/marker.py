"""Dependency markers compatible with FastAPI when it is installed."""

from collections.abc import Callable
from contextlib import suppress
from inspect import Parameter, isfunction, unwrap
from typing import TYPE_CHECKING, Annotated, Any, TypeAliasType, get_origin

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from .resolver import DependencyResolvable

__all__ = [
    "METHOD_DEPENDENCY",
    "Depends",
    "DependsClass",
    "FastSproutDepends",
    "dependency_marker",
    "method_dependency",
]

METHOD_DEPENDENCY = "__fastsprout_method_dependency__"


def bound_local_member(
    member: object, provider: Callable[..., Any], receiver: object
) -> Callable[..., Any] | None:
    if not callable(member):
        return None
    bind = getattr(member, "__get__", None)
    if not callable(bind):
        return None
    try:
        source = unwrap(member, stop=lambda value: value is provider)
    except ValueError:
        return None
    if source is not provider:
        return None
    bound = bind(receiver, type(receiver))
    return bound if callable(bound) else None


def local_method(
    provider: Callable[..., Any], receiver: object
) -> Callable[..., Any] | None:
    source = getattr(provider, "__wrapped__", provider)
    if not isfunction(source):
        return None
    declaring = source.__qualname__.rpartition(".")[0]
    for base in type(receiver).__mro__:
        if (
            base.__qualname__ != declaring
            or base.__module__ != source.__module__
        ):
            continue
        bound = next(
            (
                candidate
                for member in vars(base).values()
                if (candidate := bound_local_member(member, provider, receiver))
                is not None
            ),
            None,
        )
        if bound is not None:
            return bound
    return None


def method_dependency(
    provider: Callable[..., Any], receiver: object | None = None
) -> Callable[..., Any]:
    if (
        receiver is not None
        and (bound := local_method(provider, receiver)) is not None
    ):
        return bound
    if isfunction(provider):
        method = getattr(provider, METHOD_DEPENDENCY, None)
        if callable(method) and getattr(method, "function", None) is provider:
            return method
    return provider


if TYPE_CHECKING:

    class DependsClass:
        dependency: Callable[..., Any] | None
        use_cache: bool

        def __init__(
            self,
            dependency: Callable[..., Any] | None = None,
            *,
            use_cache: bool = True,
        ): ...

        def __repr__(self) -> str: ...


else:
    try:
        from fastapi.params import Depends as DependsClass
    except ImportError:

        class DependsClass:
            def __init__(
                self,
                dependency: Callable[..., Any] | None = None,
                *,
                use_cache: bool = True,
            ):
                self.dependency = dependency
                self.use_cache = use_cache

            def __repr__(self) -> str:
                attr = getattr(
                    self.dependency, "__name__", type(self.dependency).__name__
                )
                cache = "" if self.use_cache else ", use_cache=False"
                return f"DependsClass({attr}{cache})"


try:
    from fastapi.params import Body, Param

    fastapi_fields: tuple[type, ...] = (Body, Param)
except ImportError:
    fastapi_fields = ()


class FastSproutDepends(DependsClass):
    """A dependency resolved by FastSprout's action runtime."""


def Depends(  # noqa: N802  # The public dependency marker follows FastAPI naming.
    dependency: Callable[..., Any] | None = None,
    *,
    use_cache: bool = True,
) -> Any:
    return FastSproutDepends(dependency=dependency, use_cache=use_cache)


def dependency_marker(parameter: Parameter, annotation: Any) -> tuple[Any, Any]:
    if isinstance(parameter.default, DependsClass | DependencyResolvable):
        return parameter.default, annotation
    origin = get_origin(annotation)
    if origin is not Annotated and not isinstance(
        origin or annotation, TypeAliasType
    ):
        return None, annotation
    with suppress(NameError, AttributeError):
        value_type, generics, metadata = resolve_alias(annotation)
        marker = next(
            (
                item
                for item in reversed(metadata)
                if isinstance(
                    item, (DependsClass, DependencyResolvable, *fastapi_fields)
                )
            ),
            None,
        )
        if marker is not None:
            return (
                None if isinstance(marker, fastapi_fields) else marker
            ), resolve_type_parameters(value_type, generics)
    return None, annotation
