"""Module startup has its own context provider resolution."""

from functools import cached_property

from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.core import Context, Depends, Schema, dataclass, inject_depends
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
    async def test_facade_binding_uses_its_own_settings(self) -> None:
        # given
        class Settings(BaseSettings):
            name: str

        @action
        class GroupService:
            def __init__(self, initial_name: str) -> None:
                self.initial_name = initial_name

            @action
            async def read(
                self, settings: Settings = Depends()
            ) -> tuple[str, str]:
                return self.initial_name, settings.name

        def create_group(facade: Facade) -> GroupService:
            settings: Settings = inject_depends.resolve(Depends(), Settings)
            return GroupService(settings.name)

        class Configured(Facade):
            group: cached_property[GroupService] = cached_property(create_group)

        @action
        async def activate_module() -> tuple[str, str]:
            async with Module(Configured, Settings(name="inner")) as module:
                return await module.group.read()

        assert isinstance(activate_module, FunctionAction)

        class Caller(Facade):
            activate = activate_module

        # when
        async with Module(Caller, Settings(name="outer")) as caller:
            result = await caller.activate()

        # then
        assert result == ("inner", "inner")

    async def test_nested_module_resolves_same_context_type(self) -> None:
        # when
        result = await run()

        # then
        assert result == "outer:inner"
