"""Report provider inspection failures at the dependency boundary."""

from inspect import Parameter, Signature

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError


def test_uninspectable_constructor_reports_provider() -> None:
    with pytest.raises(FastSproutError, match=r"inspect.*dict") as error:
        DependencyInjector().resolve(Depends(dict), dict)

    assert isinstance(error.value.__cause__, ValueError)


async def test_invalid_provider_signature_reports_provider() -> None:
    def provide() -> str:
        return "value"

    provide.__dict__["__signature__"] = object()

    with pytest.raises(FastSproutError, match=r"inspect.*provide") as error:
        await DependencyInjector().aresolve(Depends(provide), str)

    assert isinstance(error.value.__cause__, TypeError)


def test_missing_provider_argument_reports_framework_error() -> None:
    # given
    def provide(region: str) -> str:
        return region

    # when
    with pytest.raises(FastSproutError, match=r"provide.*region") as error:
        DependencyInjector().resolve(Depends(provide), str)

    # then
    assert isinstance(error.value, TypeError)
    assert isinstance(error.value.__cause__, TypeError)


async def test_missing_async_provider_argument_reports_framework_error() -> (
    None
):
    # given
    async def provide(region: str) -> str:
        return region

    # when
    with pytest.raises(FastSproutError, match=r"provide.*region") as error:
        await DependencyInjector().aresolve(Depends(provide), str)

    # then
    assert isinstance(error.value, TypeError)
    assert isinstance(error.value.__cause__, TypeError)


def test_provider_type_error_is_not_replaced() -> None:
    # given
    original = TypeError("provider failure")

    def provide() -> str:
        raise original

    # when
    with pytest.raises(TypeError) as error:
        DependencyInjector().resolve(Depends(provide), str)

    # then
    assert error.value is original


def test_provider_body_error_survives_a_custom_signature() -> None:
    # given
    original = TypeError("provider failure")

    def provide() -> str:
        raise original

    provide.__dict__["__signature__"] = Signature(
        [Parameter("region", Parameter.POSITIONAL_OR_KEYWORD)]
    )

    # when
    with pytest.raises(TypeError) as error:
        DependencyInjector().resolve(Depends(provide), str)

    # then
    assert error.value is original


async def test_async_provider_type_error_is_not_replaced() -> None:
    # given
    original = TypeError("provider failure")

    async def provide() -> str:
        raise original

    # when
    with pytest.raises(TypeError) as error:
        await DependencyInjector().aresolve(Depends(provide), str)

    # then
    assert error.value is original
