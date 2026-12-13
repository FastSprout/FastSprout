"""Shared rules for REST decorator stacks."""

from collections.abc import Sequence

__all__ = ["REST_MODES", "valid_rest_stack"]

REST_MODES = frozenset(
    {
        "get",
        "head",
        "options",
        "trace",
        "connect",
        "post",
        "put",
        "patch",
        "delete",
        "query",
        "websocket",
    }
)

PAIRS = (frozenset({"get", "query"}), frozenset({"patch", "put"}))


def valid_rest_stack(modes: Sequence[str]) -> bool:
    return len(modes) <= 1 or (len(modes) == 2 and frozenset(modes) in PAIRS)
