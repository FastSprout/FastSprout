"""Distinguish a numeric key from a text code.

Compare `--key 12` with `--key '"12"'`. The inner quotes preserve a JSON string.

Run: python 04_identifiers.py lookup --key '"12"'
"""

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class LookupSchema(BaseSchema):
    key: int | str


class MatchSchema(BaseSchema):
    field: str
    value: str


@cli
async def lookup(request: LookupSchema) -> MatchSchema:
    """Choose the index from the type of the key."""
    return MatchSchema(
        field="id" if isinstance(request.key, int) else "code",
        value=str(request.key),
    )


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
