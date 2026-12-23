"""Validate module entry-point headers and encoding."""

import re
from typing import Literal

from fastsprout.boot.constants import (
    IMPLEMENTATION_ENTRY_POINT,
    MODULE_ENTRY_POINT,
)

__all__ = [
    "invalid_header",
    "module_encoding_is_damaged",
    "module_header_error",
]


def invalid_header(content: str, group: str) -> bool:
    return any(
        re.fullmatch(
            rf"\[{re.escape(group)}(?:\s+[^\]]*)?|\[{re.escape(group)}\].+",
            line.strip(),
        )
        for line in content.splitlines()
    )


def module_header_error(
    content: str,
) -> tuple[Literal["contract", "implementation"], ValueError] | None:
    groups: tuple[tuple[Literal["contract", "implementation"], str], ...] = (
        ("contract", MODULE_ENTRY_POINT),
        ("implementation", IMPLEMENTATION_ENTRY_POINT),
    )
    for kind, group in groups:
        if invalid_header(content, group):
            return kind, ValueError(f"Invalid {group} header")
    return None


def module_encoding_is_damaged(content: str) -> bool:
    relevant = True
    for line in map(str.strip, content.splitlines()):
        if re.search(r"[\udc80-\udcff]", line):
            if relevant or line.startswith("["):
                return True
        elif line.startswith("["):
            relevant = not line.endswith("]") or line[1:-1] in (
                MODULE_ENTRY_POINT,
                IMPLEMENTATION_ENTRY_POINT,
            )
    return False
