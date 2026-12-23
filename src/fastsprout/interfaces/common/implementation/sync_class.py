"""Bind synchronous class actions to their module instance."""

from collections.abc import Callable
from inspect import isgeneratorfunction
from types import MethodType

from fastsprout.core.depends.invocation import (
    SyncFunctionAction,
    sync_dependencies,
    sync_generator_dependencies,
)
from fastsprout.interfaces.common.declaration import (
    BINDINGS,
    discard_copied_bindings,
)

__all__ = ["SyncClassMethodAction"]


class SyncClassMethodAction(SyncFunctionAction[..., object]):
    def __get__(
        self, instance: object | None, owner: type[object]
    ) -> Callable[..., object]:
        target = MethodType(self.__wrapped__, owner)
        function = (
            sync_generator_dependencies(target)
            if isgeneratorfunction(target)
            else sync_dependencies(target)
        )
        discard_copied_bindings(target, function)
        bound = SyncFunctionAction(function).__get__(instance, owner)
        vars(bound)[BINDINGS] = vars(self).get(BINDINGS, ())
        return bound
