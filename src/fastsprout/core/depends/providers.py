"""Select module-local providers during facade construction."""

from collections.abc import Awaitable, Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from contextvars import ContextVar
from functools import partial
from threading import RLock
from types import TracebackType
from typing import TYPE_CHECKING
from weakref import ReferenceType, ref

from fastsprout.core.exceptions import FastSproutError

from .protocols import ReceiverDependencyable
from .provider_selection import is_hashable, registered_provider

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = [
    "ModuleProvider",
    "ProviderMap",
    "Resolution",
    "bind_group_provider",
    "bind_unowned_group",
    "check_group_owner",
    "current_group",
    "current_provider",
    "group_provider",
    "has_group_provider",
    "has_provider_owner",
    "is_hashable",
    "partial_target",
    "provider_group",
    "provider_injectors",
    "provider_scope",
    "registered_provider",
    "resolution_scope",
    "separate_providers",
    "unbind_group_provider",
    "use_group_provider",
    "uses_receiver",
]

type ProviderMap = dict[Callable[..., object], Callable[..., object]]
type Resolution = tuple[int, Callable[[], "DependencyInjector"] | None]
type GroupBinding = tuple[
    ReferenceType[object], ReferenceType[Callable[[], "DependencyInjector"]]
]

current_provider: ContextVar[Callable[[], "DependencyInjector"] | None] = (
    ContextVar("fastsprout_construction_provider", default=None)
)

current_group: ContextVar[GroupBinding | None] = ContextVar(
    "fastsprout_current_group", default=None
)

group_providers: dict[int, GroupBinding] = {}
group_lock: RLock = RLock()


def uses_receiver(provider: object) -> bool:
    return (
        isinstance(provider, ReceiverDependencyable)
        and provider.__depends_receiver__()
    )


def has_group_provider(group: object) -> bool:
    with group_lock:
        binding = group_providers.get(id(group))
        return binding is not None and binding[0]() is group


def check_group_owner(
    group: object, provider: Callable[[], "DependencyInjector"], field: str
) -> None:
    with group_lock:
        binding = group_providers.get(id(group))
        if binding is not None and binding[1]() is not provider:
            raise FastSproutError(
                f"{field} exposes {type(group).__qualname__} already owned by a module"
            )


def bind_group_provider(
    group: object, provider: Callable[[], "DependencyInjector"], field: str
) -> None:
    key = id(group)

    def discard(reference: ReferenceType[object]) -> None:
        with group_lock:
            if group_providers.get(key, (None, None))[0] is reference:
                del group_providers[key]

    try:
        group_ref = ref(group, discard)
    except TypeError as error:
        raise FastSproutError(
            f"{field} cannot expose {type(group).__qualname__}: "
            "the group does not support weak references"
        ) from error
    with group_lock:
        check_group_owner(group, provider, field)
        group_providers.setdefault(key, (group_ref, ref(provider)))


def bind_unowned_group(
    group: object, provider: Callable[[], "DependencyInjector"], field: str
) -> bool:
    with group_lock:
        if has_group_provider(group):
            return False
        bind_group_provider(group, provider, field)
        return True


def unbind_group_provider(
    group: object, provider: Callable[[], "DependencyInjector"]
) -> None:
    with group_lock:
        binding = group_providers.get(id(group))
        if binding and binding[0]() is group and binding[1]() is provider:
            group_providers.pop(id(group), None)


def group_provider(
    group: object,
) -> Callable[[], "DependencyInjector"] | None:
    with group_lock:
        binding = group_providers.get(id(group))
        if binding is None or binding[0]() is not group:
            return None
        provider = binding[1]()
        if provider is None:
            raise FastSproutError("Module activation is closed")
    provider()
    return provider


def provider_group[T](
    group_type: type[T], provider: Callable[[], "DependencyInjector"]
) -> T | None:
    provider()
    with group_lock:
        owned = [
            group
            for reference, owner in tuple(group_providers.values())
            if owner() is provider and (group := reference()) is not None
        ]
    groups = [group for group in owned if isinstance(group, group_type)]
    if len(groups) > 1:
        raise FastSproutError(
            f"Cannot resolve dependency: multiple instances of {group_type.__qualname__} are exposed"
        )
    return groups[0] if groups else None


@contextmanager
def use_group_provider(group: object) -> Iterator[bool]:
    provider = group_provider(group)
    if provider is None:
        yield False
        return
    token = current_provider.set(provider)
    group_token = current_group.set((ref(group), ref(provider)))
    try:
        yield True
    finally:
        current_group.reset(group_token)
        current_provider.reset(token)


def partial_target(provider: Callable[..., object]) -> Callable[..., object]:
    while isinstance(provider, partial):
        provider = provider.func
    return provider


def provider_owner(provider: Callable[..., object]) -> object:
    target = partial_target(provider)
    return getattr(target, "binding_owner", target)


def has_provider_owner(provider: Callable[..., object]) -> bool:
    return has_group_provider(provider_owner(provider))


@contextmanager
def resolution_scope(
    provider: Callable[..., object],
    local: "DependencyInjector",
    ambient: "DependencyInjector",
) -> Iterator["DependencyInjector"]:
    with use_group_provider(provider_owner(provider)) as owned:
        yield ambient if owned else local


@contextmanager
def separate_providers() -> Iterator[None]:
    token = current_provider.set(None)
    try:
        yield
    finally:
        current_provider.reset(token)


type StreamClose = Callable[[BaseException | None], Awaitable[None]]


class ModuleProvider:
    def __init__(self, injector: "DependencyInjector") -> None:
        self.injector: DependencyInjector | None = injector
        self.streams: dict[StreamClose, None] = {}
        self.closing: AsyncExitStack | None = None

    def __call__(self) -> "DependencyInjector":
        if self.injector is None:
            raise FastSproutError("Module activation is closed")
        return self.injector

    def close(self) -> None:
        self.closing = None
        self.injector = None

    def rollback(self) -> None:
        with group_lock:
            for reference, owner in tuple(group_providers.values()):
                if owner() is self and (group := reference()) is not None:
                    unbind_group_provider(group, self)

    @contextmanager
    def suspend(self, close: StreamClose) -> Iterator[None]:
        self.streams[close] = None
        if (stack := self.closing) is not None:

            async def close_late(
                exc_type: type[BaseException] | None,
                error: BaseException | None,
                traceback: TracebackType | None,
            ) -> None:
                await self.close_suspended(close, error)

            stack.push_async_exit(close_late)
        try:
            yield
        finally:
            self.streams.pop(close, None)

    def close_streams_on_exit(
        self, stack: AsyncExitStack, error: BaseException | None
    ) -> None:
        self.closing = stack
        stack.push_async_callback(self.close_streams, error)

    async def close_streams(self, error: BaseException | None) -> None:
        stack = AsyncExitStack()
        for close in tuple(self.streams):
            stack.push_async_callback(self.close_suspended, close, error)
        await stack.__aexit__(
            None if error is None else type(error),
            error,
            None if error is None else error.__traceback__,
        )

    async def close_suspended(
        self, close: StreamClose, error: BaseException | None
    ) -> None:
        if close in self.streams:
            del self.streams[close]
            await close(error)


@contextmanager
def provider_scope(
    injector: "DependencyInjector", resources: AsyncExitStack
) -> Iterator[ModuleProvider]:
    current = ModuleProvider(injector)
    resources.callback(current.close)
    token = current_provider.set(current)
    try:
        yield current
    finally:
        current_provider.reset(token)


def provider_injectors(
    default: "DependencyInjector", *, ambient: bool
) -> tuple["DependencyInjector", ...]:
    current = current_provider.get() if ambient else None
    if current is None:
        return (default,)
    injector = current()
    return (default,) if injector is default else (injector, default)
