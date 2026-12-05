"""Report provider inspection failures at the dependency boundary."""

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
