"""Bind provider cache keys to a single action invocation."""

from collections.abc import Callable, Sequence
from contextvars import Context
from inspect import (
    BoundArguments,
    Signature,
    isasyncgenfunction,
    isgeneratorfunction,
    unwrap,
)
from uuid import UUID, uuid4

from fastsprout.core.types import Chunk
from fastsprout.core.types.protocols.ables import Hashable

from .bindings import (
    BindingScope,
    binding_scope,
    current_bindings,
    provider_key,
)
from .errors import DependencyTypeError
from .injector import inject_depends
from .protocols import DependencyBindable
from .providers import current_provider, uses_receiver

__all__ = ["InvocationBindings", "capture_bindings", "inherit_field_bindings"]


def capture_bindings() -> Context:
    context = Context()
    if (bindings := current_bindings()) is not None:
        context.run(binding_scope.set, BindingScope(bindings))
    return context


def inherit_field_bindings(
    ctx: "InvocationBindings", fields: Sequence[object]
) -> None:
    ctx.inherit(current_bindings())
    ctx.forward_parent = bool(fields)


class InvocationBindings:
    def __init__[**P, R](
        self,
        arguments: BoundArguments,
        function: Callable[P, R],
        parent: DependencyBindable | None = None,
    ) -> None:
        self.provider = current_provider.get()
        self.parent: DependencyBindable | None = None
        self.forward_parent = True
        self.inherit(parent)
        self.receiver: object | None = getattr(function, "__self__", None)
        self.token: UUID = uuid4()
        self.providers: set[Hashable] = set()
        self.field_providers: set[Hashable] = set()
        self.cache_keys: set[Hashable] = set()
        self.arguments: BoundArguments = arguments
        self.arguments.apply_defaults()
        operation = getattr(unwrap(function), "__name__", None)
        if not isinstance(operation, str):
            operation = type(function).__name__
        self.arguments.arguments.setdefault("operation", operation)

    def bind(self, arguments: BoundArguments) -> None:
        self.bind_enclosing(arguments, fields=False)

    def bind_enclosing(
        self, arguments: BoundArguments, *, fields: bool
    ) -> None:
        inject_depends.bind(arguments, self.arguments)
        if self.parent is None or not (fields or self.forward_parent):
            return
        if isinstance(self.parent, InvocationBindings):
            self.parent.bind_enclosing(arguments, fields=True)
        else:
            self.parent.bind(arguments)

    def inherit(self, parent: DependencyBindable | None) -> None:
        self.provider = current_provider.get()
        self.parent = (
            parent
            if getattr(parent, "provider", self.provider) is self.provider
            else None
        )

    def key[**P, R](
        self, signature: Signature, provider: Callable[P, R]
    ) -> UUID | None:
        if provider_key(provider) in self.field_providers:
            return self.token
        arguments = signature.bind_partial()
        self.bind(arguments)
        resource = isasyncgenfunction(provider) or isgeneratorfunction(provider)
        if arguments.arguments or uses_receiver(provider):
            return self.token
        cached = provider_key(provider) in self.providers and not resource
        return self.token if cached else None

    def replace_chunk[T](
        self, replacement: Chunk[T], bound: BoundArguments
    ) -> None:
        args = bound.arguments
        names = [name for name, arg in args.items() if isinstance(arg, Chunk)]
        if len(names) != 1:
            raise DependencyTypeError(
                "A Chunk result requires exactly one Chunk argument"
            )
        name = names[0]
        args[name] = replacement
        self.arguments.arguments[name] = replacement
        self.token = uuid4()
