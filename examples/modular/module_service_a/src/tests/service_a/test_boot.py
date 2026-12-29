"""Run the package command with the module's own settings."""

from fastsprout.testing.core import pytest

from service_a.boot import boot


def test_standalone_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # given
    monkeypatch.setenv("SERVICE_A_UNIT_PRICE", "5.25")
    monkeypatch.setattr("sys.argv", ["service-a", "pricing", "--quantity", "3"])

    # when
    boot.launch()

    # then
    assert '"total":"15.75"' in capsys.readouterr().out
