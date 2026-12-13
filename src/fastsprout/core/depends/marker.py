"""Dependency markers compatible with FastAPI when it is installed."""

from collections.abc import Callable
from contextlib import suppress
from inspect import Parameter, isfunction
from typing import TYPE_CHECKING, Annotated, Any, TypeAliasType, get_origin

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from .resolver import DependencyResolvable

__all__ = [
    "SYNC_METHOD_PROVIDER",
    "Depends",
    "DependsClass",
    "FastSproutDepends",
    "dependency_marker",
    "method_dependency",
]

SYNC_METHOD_PROVIDER = "__fastsprout_sync_method_provider__"


def method_dependency(provider: Callable[..., Any]) -> Callable[..., Any]:
    if isfunction(provider):
        method = getattr(provider, SYNC_METHOD_PROVIDER, None)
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
