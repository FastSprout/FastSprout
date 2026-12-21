"""Typed actions and the direct-call execution wrapper."""

from collections.abc import Sequence
from typing import ClassVar

from fastsprout.core.action import Actionable
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.invocation import with_dependencies
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.types.schema import Schema

__all__ = ["Action", "reject_dataclass_action"]


def reject_dataclass_action(action_type: type[object]) -> None:
    if hasattr(action_type, "__dataclass_fields__"):
        raise FastSproutTypeError("Actions and services cannot be dataclasses")


class Action[I: Schema, O: Schema](Actionable[I, O]):
    """Base for a class action with one typed input and output."""

    __fastsprout_class_action__: ClassVar[bool] = True
    dependencies: Sequence[DependsClass] = ()

    def __init__(
        self, *, dependencies: Sequence[DependsClass] | None = None
    ) -> None:
        if dependencies is not None:
            self.dependencies = dependencies

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        reject_dataclass_action(cls)
        method = cls.__dict__.get("__call__")
        if method is not None:
            type.__setattr__(
                cls, "__call__", with_dependencies(method, method=True)
            )
