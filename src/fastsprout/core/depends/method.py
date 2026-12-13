"""Resolve unbound method dependencies without changing Python method binding."""

from collections.abc import Callable
from inspect import Signature, isgeneratorfunction, signature, unwrap
from typing import Concatenate
from weakref import ref

from fastsprout.core.exceptions import FastSproutError

from .injector import inject_depends
from .marker import SYNC_METHOD_PROVIDER, DependsClass
from .providers import current_group, current_provider, provider_group

__all__ = ["SyncMethodProvider", "method_receiver", "sync_method"]


def method_receiver[T](owner: type[T]) -> T | None:
    binding = current_group.get()
    if binding is not None:
        current, provider = binding[0](), binding[1]()
        if (
            isinstance(current, owner)
            and provider is not None
            and provider is current_provider.get()
        ):
            provider()
            return current
    provider = current_provider.get()
    if provider is not None and (
        inject_depends.provider(DependsClass(owner), owner) is owner
    ):
        return provider_group(owner, provider)
    return None


class SyncMethodProvider[Owner, **P, R]:
    def __init__(
        self, function: Callable[Concatenate[Owner, P], R], owner: type[Owner]
    ) -> None:
        self.function = function
        self.owner = ref(owner)
        self.__wrapped__ = function
        parameters = signature(function)
        self.__signature__: Signature = parameters.replace(
            parameters=tuple(parameters.parameters.values())[1:]
        )

    def __depends_receiver__(self) -> bool:
        return method_receiver(self.owner_type()) is not None

    def owner_type(self) -> type[Owner]:
        owner = self.owner()
        if owner is None:
            raise FastSproutError(
                "The method's declaring group no longer exists"
            )
        return owner

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        owner = self.owner_type()
        instance = method_receiver(owner)
        if instance is None:
            instance = inject_depends.resolve(DependsClass(owner), owner)
        return self.function(instance, *args, **kwargs)


def sync_method[Owner, **P, R](
    function: Callable[Concatenate[Owner, P], R], owner: type[Owner]
) -> Callable[Concatenate[Owner, P], R]:
    if isgeneratorfunction(unwrap(function)):
        return function
    existing = getattr(function, SYNC_METHOD_PROVIDER, None)
    if getattr(existing, "function", None) is not function:
        vars(function)[SYNC_METHOD_PROVIDER] = SyncMethodProvider(
            function, owner
        )
    return function
