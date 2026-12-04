"""Module startup has its own context provider resolution."""

from fastsprout.actions import action
from fastsprout.core import Context, Schema, dataclass
from fastsprout.modular import Facade, Module


@dataclass
class Request(Schema):
    value: str


async def inner_request() -> Request:
    return Request("inner")


inner_context: Request = Context(inner_request)


class Public(Facade):
    def __init__(self, request: Request = inner_context) -> None:
        self.request = request


async def outer_request() -> Request:
    async with Module(Public) as facade:
        return Request(f"outer:{facade.request.value}")


outer_context: Request = Context(outer_request)


@action
async def run(request: Request = outer_context) -> str:
    return request.value


class TestModuleContextIsolation:
    async def test_nested_module_resolves_same_context_type(self) -> None:
        # when
        result = await run()

        # then
        assert result == "outer:inner"
