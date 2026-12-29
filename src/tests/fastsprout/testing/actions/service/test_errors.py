"""Reject invalid service contracts and generated inputs."""

from inspect import signature

import fastsprout.testing.actions.service as service_testing
from fastsprout.actions import Service
from fastsprout.core import Depends, FastSproutError
from fastsprout.testing.core import pytest

from .fixtures import PriceRequestSchema, PriceSchema, rate


def test_contract_rejects_wrong_result(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        """
        from fastsprout.actions import Service, action
        from fastsprout.core import BaseSchema
        from fastsprout.testing.actions import BaseTestService

        class ResultSchema(BaseSchema):
            value: int

        class BrokenService(Service):
            @action
            async def execute(self) -> ResultSchema:
                return 'incorrect'

        class TestBroken(BaseTestService[BrokenService]): ...
        """
    )
    result = pytester.runpytest_subprocess("-o", "addopts=", "-q")
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*str*ResultSchema*"])


def test_contract_rejects_wrong_override(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        """
        from fastsprout.actions import Service, action
        from fastsprout.core import BaseSchema
        from fastsprout.testing.actions import BaseTestService
        from fastsprout.testing.core import pytest

        class RequestSchema(BaseSchema):
            value: int

        class DemoService(Service):
            @action
            async def execute(self, data: RequestSchema) -> RequestSchema:
                return data

        class TestWrongInput(BaseTestService[DemoService]):
            @pytest.fixture
            def action_inputs(self):
                return {'execute': {'data': 'incorrect'}}
        """
    )
    result = pytester.runpytest_subprocess("-o", "addopts=", "-q")
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*str*RequestSchema*"])


def test_unsupported_sample_can_be_overridden() -> None:
    # given

    class Impossible:
        def __init__(self) -> None:
            raise ValueError("requires test-specific data")

    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.sample(Impossible, "execute.data")

    # then
    assert "action_inputs" in str(error.value)


def test_unknown_action_input_is_rejected() -> None:
    # given

    def calculate(request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity)

    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.arguments(
            signature(calculate), "calculate", {"typo": 1}
        )

    # then
    assert "Unknown inputs" in str(error.value)


def test_variadic_parameters_are_empty_by_default() -> None:
    # given
    def execute(*items: PriceSchema, **extras: PriceSchema) -> PriceSchema:
        return PriceSchema(amount=len(items) + len(extras))

    # when
    args, kwargs = service_testing.arguments(signature(execute), "execute", {})

    # then
    assert args == []
    assert kwargs == {}


def test_non_callable_action_is_rejected() -> None:
    # when
    class Holder:
        value = 12

    with pytest.raises(FastSproutError) as error:
        service_testing.bound_action(Holder(), "value")

    # then
    assert "callable action" in str(error.value)


@pytest.mark.parametrize(
    ("service", "message"),
    [
        ("class Demo: ...", "Specify an action group"),
        ("class Demo(Service): ...", "has no declared actions"),
    ],
)
def test_invalid_service_fails_during_collection(
    pytester: pytest.Pytester, service: str, message: str
) -> None:
    # given
    pytester.makepyfile(
        f"""
        from fastsprout.actions import Service
        from fastsprout.testing.actions import BaseTestService

        {service}
        class TestBad(BaseTestService[Demo]): ...
        """
    )

    # when
    result = pytester.runpytest_inprocess("-o", "addopts=", "-q")

    # then
    assert result.ret == pytest.ExitCode.INTERRUPTED
    result.stdout.fnmatch_lines([f"*{message}*"])


def test_positional_dependency_is_not_mistaken_for_input() -> None:
    # given
    def execute(dependency: int = Depends(rate), value: int = 2, /) -> int:
        return dependency + value

    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.arguments(signature(execute), "execute", {})

    # then
    assert "positional-only dependency" in str(error.value)


def test_unknown_action_override_is_rejected(pytester: pytest.Pytester) -> None:
    # given
    pytester.makepyfile(
        """
        from fastsprout.actions import Service, action
        from fastsprout.core import BaseSchema
        from fastsprout.testing.actions import BaseTestService
        from fastsprout.testing.core import pytest

        class ValueSchema(BaseSchema):
            value: int

        class DemoService(Service):
            @action
            async def value(self) -> ValueSchema:
                return ValueSchema(value=1)

        class TestBadInput(BaseTestService[DemoService]):
            @pytest.fixture
            def action_inputs(self):
                return {'typo': {}}
        """
    )

    # when
    result = pytester.runpytest_inprocess("-o", "addopts=", "-q")

    # then
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*Unknown actions in action_inputs*"])


def test_recursive_service_groups_are_reported() -> None:
    # given
    class RecursiveService(Service): ...

    RecursiveService.__annotations__ = {"child": RecursiveService}

    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.action_names(RecursiveService)

    # then
    assert "Cyclic action groups" in str(error.value)


def test_missing_action_reports_framework_error() -> None:
    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.bound_action(object(), "missing")

    # then
    assert "Cannot resolve action missing" in str(error.value)


def test_unresolved_group_annotation_reports_framework_error() -> None:
    # given
    class Broken:
        __annotations__ = {"group": "NotAvailable"}

    # when
    with pytest.raises(FastSproutError) as error:
        service_testing.group_annotations(Broken)

    # then
    assert "NotAvailable" in str(error.value)
