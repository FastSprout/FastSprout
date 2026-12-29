"""Inject a service dependency without adding a command option.

Run `greeting --help` to check that the caller only supplies the name.

Run: python 01_provider.py greeting --name Ada
"""

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.modular import Module


class VisitorSchema(BaseSchema):
    name: str


class GreetingSchema(BaseSchema):
    message: str


def salutation() -> str:
    return "Welcome"


@cli
class GreetingService:
    prefix = Depends(salutation)

    @action
    async def greet(self, request: VisitorSchema) -> GreetingSchema:
        return GreetingSchema(message=f"{self.prefix}, {request.name}!")


terminal = CLI()
terminal.include(Module.from_namespace(__name__))
boot = Boot(terminal)


if __name__ == "__main__":
    boot.launch()
