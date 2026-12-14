"""Select module-local providers during facade construction."""

from collections.abc import Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from contextvars import ContextVar
from functools import partial
from inspect import unwrap
from typing import TYPE_CHECKING, Any
from weakref import ReferenceType, ref

from fastsprout.core.exceptions import FastSproutError

from .lifetime import ModuleProvider
from .protocols import ReceiverDependencyable
from .protocols.receiverable import BoundReceiverable

if TYPE_CHECKING:
    from .injector import DependencyInjector

__all__ = [
    "ModuleProvider",
    "ProviderMap",
    "Resolution",
    "bind_group_provider",
    "check_group_owner",
    "current_group",
    "current_provider",
    "group_provider",
    "has_group_provider",
    "has_provider_owner",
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

type ProviderMap = dict[Callable[..., Any], Callable[..., Any]]
type Resolution = tuple[int, Callable[[], "DependencyInjector"] | None]
type GroupBinding = tuple[
    Callable[[], object | None],
    ReferenceType[Callable[[], "DependencyInjector"]],
]

current_provider: ContextVar[Callable[[], "DependencyInjector"] | None] = (
    ContextVar("fastsprout_construction_provider", default=None)
)

current_group: ContextVar[GroupBinding | None] = ContextVar(
    "fastsprout_current_group", default=None
)


group_providers: dict[int, GroupBinding] = {}


class ReceiverReferences:
    # Bound actions keep their receiver alive for as long as they can call it.
    def __init__(self) -> None:
        self.references: dict[int, ReferenceType[BoundReceiverable]] = {}

    def add(self, receiver: BoundReceiverable, group_key: int) -> None:
        key = id(receiver)

        def discard(reference: ReferenceType[BoundReceiverable]) -> None:
            if self.references.get(key) is reference:
                del self.references[key]
            if (
                not self.references
                and group_providers.get(group_key, (None, None))[0] is self
            ):
                del group_providers[group_key]

        self.references[key] = ref(receiver, discard)

    def __call__(self) -> object | None:
        for reference in tuple(self.references.values()):
            if (receiver := reference()) is not None:
                return receiver.bound_owner
        return None


def uses_receiver(provider: object) -> bool:
    return (
        isinstance(provider, ReceiverDependencyable)
        and provider.__depends_receiver__()
    )


def has_group_provider(group: object) -> bool:
    binding = group_providers.get(id(group))
    return binding is not None and binding[0]() is group


def check_group_owner(
    group: object, provider: Callable[[], "DependencyInjector"], field: str
) -> None:
    binding = group_providers.get(id(group))
    if binding is not None and binding[1]() is not provider:
        raise FastSproutError(
            f"{field} exposes {type(group).__qualname__} already owned by a module"
        )


def bind_group_provider(
    group: object,
    provider: Callable[[], "DependencyInjector"],
    field: str,
    *,
    receiver: BoundReceiverable | None = None,
) -> None:
    check_group_owner(group, provider, field)
    key = id(group)
    if binding := group_providers.get(key):
        if receiver is not None and isinstance(binding[0], ReceiverReferences):
            binding[0].add(receiver, key)
        return
    group_providers.setdefault(
        key, (reference_group(group, field, receiver), ref(provider))
    )


def reference_group(
    group: object, field: str, receiver: BoundReceiverable | None
) -> Callable[[], object | None]:
    key = id(group)

    def discard(reference: ReferenceType[object]) -> None:
        if group_providers.get(key, (None, None))[0] is reference:
            del group_providers[key]

    try:
        return ref(group, discard)
    except TypeError as error:
        if receiver is None:
            raise FastSproutError(
                f"{field} cannot expose {type(group).__qualname__}: "
                "the group does not support weak references"
            ) from error
        references = ReceiverReferences()
        references.add(receiver, key)
        return references


def unbind_group_provider(
    group: object, provider: Callable[[], "DependencyInjector"]
) -> None:
    binding = group_providers.get(id(group))
    if (
        binding is not None
        and binding[0]() is group
        and binding[1]() is provider
    ):
        del group_providers[id(group)]


def group_provider(
    group: object,
) -> Callable[[], "DependencyInjector"] | None:
    binding = group_providers.get(id(group))
    if binding is None or binding[0]() is not group:
        return None
    return active_provider(binding)


def active_provider(
    binding: GroupBinding,
) -> Callable[[], "DependencyInjector"]:
    provider = binding[1]()
    if provider is None:
        raise FastSproutError("Module activation is closed")
    provider()
    return provider


def provider_group[T](
    group_type: type[T], provider: Callable[[], "DependencyInjector"]
) -> T | None:
    provider()
    groups = [
        group
        for reference, owner in tuple(group_providers.values())
        if owner() is provider
        and (group := reference()) is not None
        and isinstance(group, group_type)
    ]
    if len(groups) > 1:
        raise FastSproutError(
            f"Cannot resolve dependency: multiple instances of {group_type.__qualname__} are exposed"
        )
    return groups[0] if groups else None


@contextmanager
def use_group_provider(group: object) -> Iterator[bool]:
    binding = group_providers.get(id(group))
    if binding is None or binding[0]() is not group:
        yield False
        return
    token = current_provider.set(active_provider(binding))
    group_token = current_group.set(binding)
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


def is_hashable(value: object) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True


def registered_provider[**P, R](
    dependency: Callable[P, R], injectors: tuple["DependencyInjector", ...]
) -> Callable[P, R]:
    for injector in injectors:
        for providers in (
            injector.dependency_overrides,
            injector.dependency_providers,
        ):
            for source in filter(is_hashable, (dependency, unwrap(dependency))):
                if source in providers:
                    return providers[source]
    return dependency
