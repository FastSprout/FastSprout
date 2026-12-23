"""Run an assembled REST application until shutdown."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from fastapi import FastAPI

__all__ = ["Serveable"]


class Serveable(Protocol):
    async def __call__(self, app: FastAPI, /) -> None: ...
