"""Environment input is validated by the public settings model."""

from fastsprout.core import Decimal, ValidationError
from fastsprout.testing.core import pytest

from service_b.facade import ServiceBSettings


def test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # given
    monkeypatch.setenv("SERVICE_B_MAX_TOTAL", "40.50")

    # when
    settings = ServiceBSettings()

    # then
    assert settings.max_total == Decimal("40.50")


@pytest.mark.parametrize("timeout", [0, -1, 301])
def test_invalid_timeout(timeout: float) -> None:
    # given
    value = timeout

    # when
    with pytest.raises(ValidationError):
        ServiceBSettings(timeout_seconds=value)
