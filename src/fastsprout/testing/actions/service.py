"""Reusable contract tests for actions in a service."""

from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from inspect import Parameter, Signature, getmembers_static, isawaitable
from types import MethodType
from typing import Annotated, get_args, get_origin, get_type_hints

from fastsprout.actions import Action, FunctionAction
from fastsprout.core import FastSproutError
from fastsprout.core.depends.marker import dependency_marker
from fastsprout.core.types.protocols.ables import ACloseable
from fastsprout.testing.core import given, pytest
from fastsprout.testing.core.contracts import check_result, checked_signature
from fastsprout.testing.core.properties import (
    HypothesisException,
    find,
    strategies,
)

from .samples import GENERATION_SETTINGS, generic_model

__all__ = ["BaseTestService"]

SERVICE_ATTRIBUTE = "service_type"


def is_action(member: object) -> bool:
    if isinstance(member, (staticmethod, classmethod)):
        member = member.__func__
    return isinstance(member, (Action, FunctionAction)) or bool(
        getattr(member, "__fastsprout_dependency_stream__", False)
    )


def group_annotations(service: type[object]) -> dict[str, object]:
    try:
        annotations: dict[str, object] = get_type_hints(
            service, include_extras=True
        )
        for name, member in getmembers_static(service):
            if isinstance(member, property) and member.fget is not None:
                annotations[name] = get_type_hints(
                    member.fget, include_extras=True
                ).get("return")
        return annotations
    except (NameError, TypeError) as error:
        raise FastSproutError(
            f"Cannot resolve annotations for {service.__qualname__}: {error}"
        ) from error


def group_fields(service: type[object]) -> Iterator[tuple[str, type[object]]]:
    for name, annotation in group_annotations(service).items():
        if name.startswith("_"):
            continue
        if get_origin(annotation) is Annotated:
            annotation = get_args(annotation)[0]
        if isinstance(annotation, type) and getattr(
            annotation, "__action_group__", False
        ):
            yield name, annotation


def action_names(
    service: type[object], parents: tuple[type[object], ...] = ()
) -> list[str]:
    """Find actions in declared groups without activating their dependencies."""
    if service in parents:
        raise FastSproutError(
            f"Cyclic action groups include {service.__qualname__}"
        )
    names = [
        name
        for name, member in getmembers_static(service)
        if not name.startswith("_") and is_action(member)
    ]
    for name, child in group_fields(service):
        names.extend(
            f"{name}.{action}"
            for action in action_names(child, (*parents, service))
        )
    return names


def bound_action(service: object, name: str) -> Callable[..., object]:
    try:
        for part in name.split("."):
            service = getattr(service, part)
    except AttributeError as error:
        raise FastSproutError(
            f"Cannot resolve action {name}: {error}"
        ) from error
    if not callable(service):
        raise FastSproutError(
            f"Expected a callable action, got {type(service).__qualname__}"
        )
    return service


def action_source(action: Callable[..., object]) -> Callable[..., object]:
    if isinstance(action, MethodType) and isinstance(
        action.__func__, FunctionAction
    ):
        return MethodType(action.__func__.target, action.__self__)
    if isinstance(action, FunctionAction):
        return action.target
    return action


def sample(annotation: type[object], name: str) -> object:
    try:
        return find(
            strategies.from_type(annotation),
            lambda _: True,
            settings=GENERATION_SETTINGS,
        )
    except (HypothesisException, TypeError, ValueError) as error:
        raise FastSproutError(
            f"Cannot generate {name}; override the action_inputs fixture"
        ) from error


def argument_values(
    contract: Signature, action_name: str, overrides: Mapping[str, object]
) -> Iterator[tuple[Parameter, object]]:
    for parameter in contract.parameters.values():
        if parameter.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD):
            continue
        dependency, _ = dependency_marker(parameter, parameter.annotation)
        if parameter.name not in overrides and dependency is not None:
            continue
        value = (
            overrides[parameter.name]
            if parameter.name in overrides
            else sample(parameter.annotation, f"{action_name}.{parameter.name}")
        )
        check_result(value, Signature(return_annotation=parameter.annotation))
        yield parameter, value


def arguments(
    contract: Signature, action_name: str, overrides: Mapping[str, object]
) -> tuple[list[object], dict[str, object]]:
    accepted = {
        parameter.name
        for parameter in contract.parameters.values()
        if parameter.kind
        not in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD)
    }
    unknown = overrides.keys() - accepted
    if unknown:
        raise FastSproutError(
            f"Unknown inputs for {action_name}: {sorted(unknown)}"
        )
    args: list[object] = []
    kwargs: dict[str, object] = {}
    for parameter, value in argument_values(contract, action_name, overrides):
        if parameter.kind is Parameter.POSITIONAL_ONLY:
            positionals = [
                item.name
                for item in contract.parameters.values()
                if item.kind is Parameter.POSITIONAL_ONLY
            ]
            if positionals[len(args)] != parameter.name:
                raise FastSproutError(
                    f"Cannot supply {action_name}.{parameter.name} after a "
                    "positional-only dependency"
                )
            args.append(value)
        else:
            kwargs[parameter.name] = value
    return args, kwargs


async def close_stream(result: object) -> None:
    if isinstance(result, ACloseable):
        await result.aclose()
    elif isinstance(result, Iterator):
        close = getattr(result, "close", None)
        if callable(close):
            close()


async def check_output(result: object, contract: Signature) -> None:
    try:
        check_result(result, contract)
        if isinstance(result, AsyncIterator):
            async for item in result:
                check_result(item, contract, yielded=True)
                break
        elif isinstance(result, Iterator):
            for item in result:
                check_result(item, contract, yielded=True)
                break
    finally:
        await close_stream(result)


@pytest.mark.asyncio
class BaseTestService[S]:
    """Exercise each declared action with synthetic inputs and check its result."""

    service_type: type[S]

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        if SERVICE_ATTRIBUTE not in vars(cls):
            model = generic_model(cls, BaseTestService)
            if model is not None:
                setattr(cls, SERVICE_ATTRIBUTE, model)

    def pytest_generate_tests(self, metafunc: pytest.Metafunc) -> None:
        if "action_name" not in metafunc.fixturenames:
            return
        service = getattr(type(self), SERVICE_ATTRIBUTE, None)
        if not isinstance(service, type) or not getattr(
            service, "__action_group__", False
        ):
            raise FastSproutError(
                "Specify an action group in BaseTestService[Service]"
            )
        actions = action_names(service)
        if not actions:
            raise FastSproutError(
                f"{service.__qualname__} has no declared actions"
            )
        metafunc.parametrize("action_name", actions)

    @given("the service under test")
    def service(self) -> S:
        return self.service_type()

    @pytest.fixture
    def action_inputs(self) -> Mapping[str, Mapping[str, object]]:
        return {}

    async def test_action_contract(
        self,
        service: S,
        action_name: str,
        action_inputs: Mapping[str, Mapping[str, object]],
    ) -> None:
        unknown = action_inputs.keys() - set(action_names(self.service_type))
        if unknown:
            raise FastSproutError(
                f"Unknown actions in action_inputs: {sorted(unknown)}"
            )
        action = bound_action(service, action_name)
        contract = checked_signature(action_source(action))
        args, kwargs = arguments(
            contract, action_name, action_inputs.get(action_name, {})
        )
        result: object = action(*args, **kwargs)
        if isawaitable(result):
            result = await result
        await check_output(result, contract)
