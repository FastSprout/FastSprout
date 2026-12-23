"""Resolve dependency fields on action groups."""

from collections.abc import Callable
from typing import Self, cast, overload

from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.core.depends.fields import field_value
from fastsprout.core.depends.providers import group_provider, use_group_provider

from .class_action import Action
from .group_ownership import (
    bind_private_member,
    bind_public_member,
    is_native_group,
)

__all__ = ["ActionGroupDependency", "group_dependency_fields"]


class ActionGroupDependency[T]:
    @overload
    def __init__(
        self, marker: DependsClass, annotation: Callable[..., T], name: str = ""
    ) -> None: ...

    @overload
    def __init__(
        self, marker: DependsClass, annotation: object, name: str = ""
    ) -> None: ...

    def __init__(
        self, marker: DependsClass, annotation: object, name: str = ""
    ) -> None:
        self.marker = marker
        self.annotation = annotation
        self.name = name

    @overload
    def __get__[Owner](self, instance: None, owner: type[Owner]) -> Self: ...

    @overload
    def __get__[Owner](self, instance: Owner, owner: type[Owner]) -> T: ...

    def __get__[Owner](
        self, instance: Owner | None, owner: type[Owner]
    ) -> Self | T:
        if instance is None:
            return self
        present, value = field_value(instance, self)
        if not present:
            with use_group_provider(instance):
                value = inject_depends.resolve(self.marker, self.annotation)
        if (is_native_group(value) or isinstance(value, Action)) and (
            provider := group_provider(instance)
        ) is not None:
            field = f"{type(instance).__qualname__}.{self.name}"
            if self.name.startswith("_"):
                bind_private_member(value, provider, field)
            else:
                bind_public_member(value, provider, field)
        return cast(T, value)


def group_dependency_fields(
    action_group: type[object],
) -> tuple[tuple[object, DependsClass, object], ...]:
    fields: dict[str, ActionGroupDependency[object]] = {}
    for base in reversed(action_group.__mro__):
        for name, member in vars(base).items():
            if isinstance(member, ActionGroupDependency):
                fields[name] = member
            else:
                fields.pop(name, None)
    return tuple(
        (field, field.marker, field.annotation) for field in fields.values()
    )
