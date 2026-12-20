from collections.abc import AsyncGenerator, AsyncIterator, Callable
from types import ModuleType
from typing import Self

from fastsprout.actions import Action, Service, action
from fastsprout.actions.action.function_action import ClassMethodAction
from fastsprout.core import Depends, FastSproutError, Schema, dataclass
from fastsprout.testing.core import given, then, when


@dataclass
class Value(Schema):
    value: int


async def test_returned_stream_keeps_its_identity() -> None:
    async def resource() -> AsyncIterator[int]:
        yield 1

    async def values() -> AsyncGenerator[Value, None]:
        yield Value(value=1)

    original = values()

    @action
    async def get_values(
        value: int = Depends(resource),
    ) -> AsyncGenerator[Value, None]:
        assert value == 1
        return original

    result = await get_values()
    assert result is original
    assert (await anext(result)).value == 1
    await result.aclose()


async def test_group_dependencies_follow_the_receiver_name() -> None:
    # given
    calls: list[str] = []

    def check() -> None:
        calls.append("check")

    @action(dependencies=[Depends(check)])
    class GroupService:
        # Exercise implicit wrapping at the action-group boundary.
        # pylint: disable-next=missing-action-decorator
        async def execute(this: Self) -> int:  # noqa: N805  # Python allows other receiver names.
            return 7

    @action
    async def independent(group: GroupService) -> int:
        return 8

    group = GroupService()

    # when
    positional = await group.execute()
    keyword = await GroupService.execute(this=group)
    standalone = await independent(group)

    # then
    assert (positional, keyword, standalone) == (7, 7, 8)
    assert calls == ["check", "check"]


async def test_class_action_dependencies_follow_the_receiver_name() -> None:
    # given
    calls: list[str] = []

    def check() -> None:
        calls.append("check")

    class Execute(Action[Value, Value]):
        async def __call__(this: Self, payload: Value) -> Value:  # noqa: N805  # Python allows other receiver names.
            return payload

    execute = Execute(dependencies=[Depends(check)])

    # when
    result = await execute(Value(7))

    # then
    assert result.value == 7
    assert calls == ["check"]


class TestActionGroup:
    @given("a recorder of provider and dependency execution")
    def calls(self) -> list[str]:
        return []

    @given("an attribute dependency that records instantiation")
    def provider(self, calls: list[str]) -> Callable[[], int]:
        def provide() -> int:
            calls.append("provide")
            return 7

        return provide

    @given("a dependency for every action in a decorated class")
    def check(self, calls: list[str]) -> Callable[[], None]:
        def verify() -> None:
            calls.append("check")

        return verify

    @when("a dependency attribute is read on the action group class")
    def class_access(self, provider: Callable[[], int]) -> bool:
        @action
        class GroupService:
            value: int = Depends(provider)

        return GroupService.value is GroupService.value

    @then("class access preserves the descriptor without resolving a value")
    def test_class_access(self, class_access: bool, calls: list[str]) -> None:
        assert class_access
        assert calls == []

    @when("a method of a class decorated with dependencies is called")
    async def executed(self, check: Callable[[], None]) -> Value:
        @action(dependencies=[Depends(check)])
        class GroupService:
            # pylint: disable-next=missing-action-decorator
            async def execute(self, payload: Value) -> Value:
                return payload

        return await GroupService().execute(Value(7))

    @then("the class dependency runs before its method")
    def test_class_dependency(self, executed: Value, calls: list[str]) -> None:
        assert executed.value == 7
        assert calls == ["check"]

    @when("the function adapter receives an asynchronous callable instance")
    def callable_instance(self) -> TypeError | None:
        class CallableAction:
            async def __call__(self) -> Value:
                return Value(7)

        try:
            action().function(CallableAction())
        except TypeError as error:
            return error
        return None

    @then("the function adapter requires an async function")
    def test_callable_instance(
        self, callable_instance: TypeError | None
    ) -> None:
        assert isinstance(callable_instance, TypeError)
        assert isinstance(callable_instance, FastSproutError)
        assert "requires an async function or class" in str(callable_instance)


async def test_actions_use_the_injector_cache_per_call() -> None:
    calls = 0

    def provide() -> int:
        nonlocal calls
        calls += 1
        return calls

    class Add(Action[Value, Value]):
        async def __call__(
            self, payload: Value, /, value: int = Depends(provide)
        ) -> Value:
            return Value(payload.value + value)

    @action
    async def pair(
        first: int = Depends(provide), second: int = Depends(provide)
    ) -> tuple[int, int]:
        return first, second

    assert await Add()(Value(10)) == Value(11)
    assert await pair() == (2, 2)
    assert await pair() == (3, 3)


async def test_nested_service_resolves_attributes_and_method_dependencies() -> (
    None
):
    def provide() -> int:
        return 7

    class ChildService(Service):
        value: int = Depends(provide)

        # pylint: disable-next=missing-action-decorator
        async def read(self, increment: int = Depends(provide)) -> int:
            return self.value + increment

    class ParentService(Service):
        child: ChildService = Depends()

    bound_read = ParentService().child.read
    assert await bound_read() == 14
    assert await bound_read(increment=1) == 8


async def test_class_method_action_infers_the_owner_from_an_instance() -> None:
    # given
    async def identify(owner: type[object]) -> str:
        return owner.__name__

    class Parent:
        action = ClassMethodAction(identify)

    class Child(Parent):
        pass

    descriptor = vars(Parent)["action"]
    assert isinstance(descriptor, ClassMethodAction)

    # when
    result = await descriptor.__get__(Child())()

    # then
    assert result == "Child"


async def test_group_method_can_be_called_through_its_class() -> None:
    # given
    @action
    class GroupService:
        # pylint: disable-next=missing-action-decorator
        async def greet(self, value: str) -> str:
            return value

    group = GroupService()

    # when
    instance_result = await group.greet("hello")
    class_result = await GroupService.greet(group, "hello")
    keyword_result = await GroupService.greet(self=group, value="hello")

    # then
    assert instance_result == class_result == keyword_result == "hello"


async def test_static_group_stream_resolves_dependencies() -> None:
    # given
    def provide() -> int:
        return 7

    @action
    class GroupService:
        @staticmethod
        # pylint: disable=missing-action-decorator
        async def values(value: int = Depends(provide)) -> AsyncIterator[int]:
            yield value

    # when
    values = [value async for value in GroupService().values()]

    # then
    assert values == [7]


async def test_group_method_accepts_any_receiver_name() -> None:
    # given
    module = ModuleType("receiver_example")
    module.__dict__["action"] = action
    exec(
        "@action\n"
        "class Group:\n"
        "    prefix = 'hello '\n"
        "    async def greet(this, name):\n"
        "        return this.prefix + name\n",
        module.__dict__,
    )

    # when
    result = await module.Group().greet("world")

    # then
    assert result == "hello world"
