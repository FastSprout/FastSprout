"""Resolve dependency fields on action groups."""

from collections.abc import Callable
from typing import Self, cast, overload

from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.core.depends.fields import field_value
from fastsprout.core.depends.providers import use_group_provider

__all__ = ["ActionGroupDependency", "group_dependency_fields"]


class ActionGroupDependency[T]:
    @overload
    def __init__(
        self, marker: DependsClass, annotation: Callable[..., T]
    ) -> None: ...

    @overload
    def __init__(self, marker: DependsClass, annotation: object) -> None: ...

    def __init__(self, marker: DependsClass, annotation: object) -> None:
        self.marker = marker
        self.annotation = annotation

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
        if present:
            return cast(T, value)
        with use_group_provider(instance):
            return cast(T, inject_depends.resolve(self.marker, self.annotation))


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
