"""Environment input is validated by the public settings model."""

from fastsprout.core import ValidationError
from fastsprout.testing.core import pytest

from service_a.facade import ServiceASettings


def test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # given
    monkeypatch.setenv("SERVICE_A_MAX_QUANTITY", "12")

    # when
    settings = ServiceASettings()

    # then
    assert settings.max_quantity == 12


@pytest.mark.parametrize("max_quantity", [0, -1])
def test_invalid_max_quantity(max_quantity: int) -> None:
    with pytest.raises(ValidationError):
        ServiceASettings(max_quantity=max_quantity)
