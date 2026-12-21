"""Dependency markers compatible with FastAPI when it is installed."""

import typing
from collections.abc import Callable
from contextlib import suppress
from inspect import Parameter, getattr_static, isfunction, unwrap
from typing import TYPE_CHECKING, Annotated, TypeAliasType, get_origin

from fastsprout.core.types.aliases import resolve_alias, resolve_type_parameters

from .resolver import DependencyResolvable

__all__ = [
    "METHOD_DEPENDENCY",
    "Dependency",
    "Depends",
    "DependsClass",
    "FastSproutDepends",
    "Middleware",
    "class_method_dependencies",
    "dependency_marker",
    "method_dependency",
]

METHOD_DEPENDENCY = "__fastsprout_method_dependency__"


def wraps_provider(member: object, provider: Callable[..., object]) -> bool:
    if not callable(member):
        return False
    try:
        return unwrap(member, stop=lambda value: value is provider) is provider
    except ValueError:
        return False


def class_method_dependencies(
    provider: Callable[..., object], receiver: object
) -> tuple[Callable[..., object], ...]:
    try:
        source = unwrap(provider)
    except ValueError:
        return ()
    if source is provider or not isfunction(source):
        return ()
    name = source.__name__
    if not wraps_provider(getattr_static(type(receiver), name, None), provider):
        name = next(
            (
                candidate
                for owner in type(receiver).__mro__
                for candidate, member in vars(owner).items()
                if wraps_provider(member, provider)
            ),
            name,
        )
    return tuple(
        member
        for owner in type(receiver).__mro__
        if wraps_provider(getattr_static(owner, name, None), provider)
        and callable(member := getattr(owner, name))
    )


def bound_local_member(
    member: object, provider: Callable[..., object], receiver: object
) -> Callable[..., object] | None:
    if not callable(member):
        return None
    bind = getattr(member, "__get__", None)
    if not callable(bind):
        return None
    if not wraps_provider(member, provider):
        return None
    bound = bind(receiver, type(receiver))
    return bound if callable(bound) else None


def local_method(
    provider: Callable[..., object], receiver: object
) -> Callable[..., object] | None:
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
    provider: Callable[..., object], receiver: object | None = None
) -> Callable[..., object]:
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
        dependency: Callable[..., object] | None
        use_cache: bool

        def __init__(
            self,
            dependency: Callable[..., object] | None = None,
            *,
            use_cache: bool = True,
        ): ...

        def __repr__(self) -> str: ...


else:
    try:
        # Core supplies a compatible marker when the REST dependencies are absent.
        # pylint: disable-next=local-import
        from fastapi.params import Depends as DependsClass
    except ImportError:

        class DependsClass:
            def __init__(
                self,
                dependency: Callable[..., object] | None = None,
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
    # Native request markers belong to FastAPI's injector when installed.
    # pylint: disable-next=local-import
    from fastapi.params import Body, Param

    fastapi_fields: tuple[type, ...] = (Body, Param)
except ImportError:
    fastapi_fields = ()


class FastSproutDepends(DependsClass):
    """A dependency resolved by FastSprout's action runtime."""


class Middleware(FastSproutDepends):
    """Observe successful action results before the dependency exits."""

    def __init__(
        self,
        dependency: Callable[..., object],
        *,
        on_result: Callable[[object], None],
        use_cache: bool = True,
    ) -> None:
        super().__init__(dependency=dependency, use_cache=use_cache)
        self.on_result: Callable[[object], None] = on_result


# The parameter annotation supplies the type of the injected value.
def Depends(  # noqa: N802  # The public dependency marker follows FastAPI naming.
    dependency: Callable[..., object] | None = None,
    *,
    use_cache: bool = True,
) -> typing.Any:  # pylint: disable=explicit-any
    return FastSproutDepends(dependency=dependency, use_cache=use_cache)


type Dependency = DependsClass | DependencyResolvable


def dependency_marker(
    parameter: Parameter, annotation: object
) -> tuple[Dependency | None, object]:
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
                marker
                if isinstance(marker, DependsClass | DependencyResolvable)
                else None
            ), resolve_type_parameters(value_type, generics)
    return None, annotation
