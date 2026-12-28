"""Resolve interface groups once before activating any modules."""

from collections.abc import Sequence

from pydantic_settings import BaseSettings

from fastsprout.boot.protocols import Adapterable
from fastsprout.interfaces.common import ActionAdapterable, InterfaceGroupable
from fastsprout.interfaces.common.implementation.selection import check_terminal
from fastsprout.interfaces.common.protocols.moduleable import SelectedModule
from fastsprout.modular import Facadeable, Moduleable

__all__ = ["ActionAdapter", "Declaration", "Interface", "select_interfaces"]


type Declaration = Moduleable[Facadeable, BaseSettings]
type ActionAdapter = (
    ActionAdapterable[SelectedModule] | ActionAdapterable[Declaration]
)


type Interface = (
    Adapterable | ActionAdapter | InterfaceGroupable[SelectedModule]
)


def select_interfaces(
    interfaces: Sequence[Interface],
) -> tuple[Adapterable | ActionAdapter, ...]:
    selected: list[Adapterable | ActionAdapter] = []
    for item in interfaces:
        if isinstance(item, InterfaceGroupable):
            selected.extend(item.select_interfaces())
        else:
            selected.append(item)
    check_terminal(selected)
    return tuple(selected)
