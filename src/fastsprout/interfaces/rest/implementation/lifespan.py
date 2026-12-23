"""Keep native router lifespans inside the REST application lifespan."""

from collections.abc import Callable
from functools import wraps

from fastapi import FastAPI
from fastapi.routing import APIRouter
from starlette.types import Lifespan, StatelessLifespan

__all__ = ["bind_lifespan"]


def bind_lifespan(
    router: APIRouter,
    after: StatelessLifespan[FastAPI],
    *,
    before: StatelessLifespan[FastAPI] | None = None,
) -> None:
    native = router.lifespan_context

    def compose() -> Lifespan[FastAPI]:
        # FastAPI preserves the distinction between absent and empty state.
        composed = APIRouter(lifespan=native if before is None else before)
        if before is not None:
            composed.include_router(APIRouter(lifespan=native))
        composed.include_router(APIRouter(lifespan=after))
        return composed.lifespan_context

    def preserve_native[**P](include: Callable[P, None]) -> Callable[P, None]:
        @wraps(include)
        def include_router(*args: P.args, **kwargs: P.kwargs) -> None:
            nonlocal native
            # Merge into the native lifespan so Boot stays the outer context.
            router.lifespan_context = native
            try:
                include(*args, **kwargs)
            finally:
                native = router.lifespan_context
                router.lifespan_context = compose()

        return include_router

    router.include_router = preserve_native(router.include_router)
    router.lifespan_context = compose()
