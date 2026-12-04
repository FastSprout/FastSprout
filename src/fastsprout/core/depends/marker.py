"""Dependency markers compatible with FastAPI when it is installed."""

from collections.abc import Callable
from inspect import Parameter
from typing import TYPE_CHECKING, Annotated, Any, get_args, get_origin

from .resolver import DependencyResolvable

__all__ = ["Depends", "DependsClass", "dependency_marker"]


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
                return f"{self.__class__.__name__}({attr}{cache})"


def Depends(  # noqa: N802  # The public dependency marker follows FastAPI naming.
    dependency: Callable[..., Any] | None = None,
    *,
    use_cache: bool = True,
) -> Any:
    return DependsClass(dependency=dependency, use_cache=use_cache)


def dependency_marker(parameter: Parameter, annotation: Any) -> tuple[Any, Any]:
    if isinstance(parameter.default, DependsClass | DependencyResolvable):
        return parameter.default, annotation
    if get_origin(annotation) is Annotated:
        value_type, *metadata = get_args(annotation)
        for item in metadata:
            if isinstance(item, DependsClass | DependencyResolvable):
                return item, value_type
    return None, annotation
