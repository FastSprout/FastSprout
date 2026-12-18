"""Validation callable used for query parameters."""

from typing import Protocol

__all__ = ["QueryValidatorable"]


class QueryValidatorable(Protocol):
    def __call__(
        self,
        value: object,
        values: dict[str, object],
        *,
        loc: tuple[str | int, ...] = (),
    ) -> tuple[object, list[dict[str, object]]]: ...
