"""REST server configuration and worker startup."""

import os
import sys

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.server import RestBoot, RestServerSettings, create_app
from fastsprout.boot.startup import StartupSettings, current_startup
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import FastAPI, Rest


@pytest.mark.asyncio
async def test_rest_boot_requires_cli_context() -> None:
    # given
    mode = RestBoot(Rest())

    # when
    # then
    with pytest.raises(FastSproutError, match="fastsprout boot run"):
        await mode.run()


@pytest.mark.asyncio
async def test_rest_boot_executes_gunicorn_after_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []
    launch: list[tuple[str, list[str], dict[str, str]]] = []

    def execute(path: str, args: list[str], env: dict[str, str]) -> None:
        calls.append("exec")
        launch.append((path, args, env))

    monkeypatch.setattr(os, "execvpe", execute)
    settings = RestServerSettings(bind="127.0.0.1:8123", workers=2)
    mode = RestBoot(
        Rest(), settings=settings, before_start=lambda: calls.append("prepare")
    )
    startup = StartupSettings(application="project:modes", mode="rest")
    token = current_startup.set(startup)

    # when
    try:
        await mode.run()
    finally:
        current_startup.reset(token)

    # then
    assert calls == ["prepare", "exec"]
    executable, arguments, environment = launch[0]
    assert executable == sys.executable
    assert arguments == [
        sys.executable,
        "-m",
        "gunicorn",
        "--worker-class",
        "asgi",
        "--asgi-lifespan",
        "on",
        "--bind",
        "127.0.0.1:8123",
        "--workers",
        "2",
        "fastsprout.boot.server:create_app()",
    ]
    assert environment["FASTSPROUT_BOOT_APPLICATION"] == "project:modes"
    assert environment["FASTSPROUT_BOOT_MODE"] == "rest"


@pytest.mark.asyncio
async def test_rest_boot_reads_environment_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    captured: list[list[str]] = []
    monkeypatch.setenv("FASTSPROUT_REST_BIND", "127.0.0.1:9191")
    monkeypatch.setenv("FASTSPROUT_REST_WORKERS", "3")
    monkeypatch.setattr(
        os, "execvpe", lambda path, args, env: captured.append(args)
    )
    token = current_startup.set(
        StartupSettings(application="project:modes", mode="rest")
    )

    # when
    try:
        await RestBoot(Rest()).run()
    finally:
        current_startup.reset(token)

    # then
    assert "127.0.0.1:9191" in captured[0]
    assert captured[0][captured[0].index("--workers") + 1] == "3"


@pytest.mark.asyncio
async def test_direct_rest_boot_does_not_pass_an_unrelated_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    environments: list[dict[str, str]] = []
    monkeypatch.setenv("FASTSPROUT_BOOT_MODE", "old")
    monkeypatch.setattr(
        os, "execvpe", lambda path, args, env: environments.append(env)
    )
    token = current_startup.set(
        StartupSettings(application="project:boot", mode=None)
    )

    # when
    try:
        await RestBoot(Rest()).run()
    finally:
        current_startup.reset(token)

    # then
    assert environments[0]["FASTSPROUT_BOOT_APPLICATION"] == "project:boot"
    assert "FASTSPROUT_BOOT_MODE" not in environments[0]


@pytest.mark.asyncio
async def test_rest_boot_reports_invalid_server_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("FASTSPROUT_REST_WORKERS", "0")
    token = current_startup.set(
        StartupSettings(application="project:modes", mode="rest")
    )

    # when
    try:
        with pytest.raises(FastSproutError, match="workers") as error:
            await RestBoot(Rest()).run()
    finally:
        current_startup.reset(token)

    # then
    assert "input_value" not in str(error.value)


@pytest.mark.asyncio
async def test_failed_preparation_does_not_start_gunicorn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    launches: list[str] = []
    monkeypatch.setattr(
        os, "execvpe", lambda path, args, env: launches.append(path)
    )

    def prepare() -> None:
        raise FastSproutError("preparation failed")

    token = current_startup.set(
        StartupSettings(application="project:modes", mode="rest")
    )

    # when
    try:
        with pytest.raises(FastSproutError, match="preparation failed"):
            await RestBoot(Rest(), before_start=prepare).run()
    finally:
        current_startup.reset(token)

    # then
    assert launches == []


def test_create_app_loads_selected_rest_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    mode = RestBoot(Rest())
    monkeypatch.setattr(
        sys.modules[__name__], "modes", {"rest": mode}, raising=False
    )
    monkeypatch.setenv("FASTSPROUT_BOOT_APPLICATION", f"{__name__}:modes")
    monkeypatch.setenv("FASTSPROUT_BOOT_MODE", "rest")

    # when
    app = create_app()

    # then
    assert isinstance(app, FastAPI)


def test_create_app_loads_direct_rest_boot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setattr(
        sys.modules[__name__], "direct_boot", RestBoot(Rest()), raising=False
    )
    monkeypatch.setenv("FASTSPROUT_BOOT_APPLICATION", f"{__name__}:direct_boot")
    monkeypatch.delenv("FASTSPROUT_BOOT_MODE", raising=False)

    # when
    app = create_app()

    # then
    assert isinstance(app, FastAPI)


def test_create_app_rejects_non_rest_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setattr(
        sys.modules[__name__], "modes", {"other": Boot()}, raising=False
    )
    monkeypatch.setenv("FASTSPROUT_BOOT_APPLICATION", f"{__name__}:modes")
    monkeypatch.setenv("FASTSPROUT_BOOT_MODE", "other")

    # when
    # then
    with pytest.raises(FastSproutError, match="not a RestBoot"):
        create_app()
