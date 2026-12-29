"""Run the REST CLI through real Gunicorn workers."""

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import pytest

PROJECT = """
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastsprout.boot import Boot
from fastsprout.interfaces.common import Console, Network
from fastsprout.interfaces.cli import CLI, cli
from fastsprout.interfaces.tui import TUI
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import FastAPI, REST, rest
from fastsprout.modular import BaseSettings, Facade, Module


def record(event: str) -> None:
    with Path(os.environ["SERVER_TEST_LOG"]).open("a") as stream:
        stream.write(f"{event} {os.getpid()}\\n")


async def resource() -> AsyncIterator[str]:
    record("module-start")
    try:
        yield "ready"
    finally:
        record("module-stop")


class AppSettings(BaseSettings):
    message: str


class ResultSchema(BaseSchema):
    value: str


@rest.query
async def item(settings: AppSettings = Depends()) -> ResultSchema:
    return ResultSchema(value=settings.message)


@cli
async def inspect() -> ResultSchema:
    record("console")
    return ResultSchema(value="ok")


class Public(Facade):
    inspect = inspect
    item = item

    def __init__(self, value: str = Depends(resource)) -> None:
        self.value = value


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    record("app-start")
    try:
        yield
    finally:
        record("app-stop")


async def health() -> dict[str, str]:
    return {"status": os.environ["PREPARED"]}


def configure(app: FastAPI) -> None:
    app.router.lifespan_context = lifespan
    app.add_api_route("/health", health)


api = REST(configure=configure)
def prepare() -> None:
    record("prepare")
    os.environ["PREPARED"] = "ready"


network = Network(api, before_start=prepare)
groups = (Console(CLI(), TUI()), network) if os.environ.get("TEST_CONSOLE") else (network,)
boot = Boot(*groups, modules=(Module(Public, AppSettings),))
"""


def wait_for_workers(
    process: subprocess.Popen[str], log: Path, workers: int
) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        assert process.poll() is None, (
            "Gunicorn exited before its workers started"
        )
        if log.exists() and log.read_text().count("app-start ") == workers:
            return
        time.sleep(0.1)
    pytest.fail("Gunicorn workers did not start")


@pytest.mark.parametrize("workers", [1, 2])
def test_cli_starts_and_closes_each_worker(
    tmp_path: Path, workers: int
) -> None:
    # given
    (tmp_path / "sample_app.py").write_text(PROJECT)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    events = tmp_path / "events.log"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    environment.pop("FASTSPROUT_BOOT_MODE", None)
    environment["SERVER_TEST_LOG"] = str(events)
    environment["MESSAGE"] = "configured"
    environment["FASTSPROUT_REST_BIND"] = f"127.0.0.1:{port}"
    environment["FASTSPROUT_REST_WORKERS"] = str(workers)
    environment["TEST_CONSOLE"] = "1" if workers == 1 else ""
    command = [
        str(Path(sys.executable).parent / "fastsprout"),
        "boot",
        "run",
        "--application",
        "sample_app:boot",
    ]

    if workers == 1:
        command.extend(["--", "inspect"])

    # when
    with (tmp_path / "server.log").open("w") as log:
        process = subprocess.Popen(
            command,
            env=environment,
            cwd=tmp_path,
            stdout=log,
            stderr=log,
            text=True,
        )
        try:
            wait_for_workers(process, events, workers)
            if workers == 1:
                process.send_signal(signal.SIGHUP)
                wait_for_workers(process, events, 2)
            with urlopen(
                f"http://127.0.0.1:{port}/api/health", timeout=5
            ) as response:
                native = json.load(response)
            with urlopen(
                f"http://127.0.0.1:{port}/api/public/v0/item", timeout=5
            ) as response:
                exposed = json.load(response)
        finally:
            process.terminate()
            process.wait(timeout=15)

    # then
    assert process.returncode == 0
    assert native == {"status": "ready"}
    assert exposed == {"value": "configured"}
    records = [line.split() for line in events.read_text().splitlines()]
    prepared = [pid for event, pid in records if event == "prepare"]
    assert prepared == [str(process.pid)]
    assert sum(event == "console" for event, _ in records) == (workers == 1)
    for start, end in [
        ("module-start", "module-stop"),
        ("app-start", "app-stop"),
    ]:
        started = {pid for event, pid in records if event == start}
        stopped = {pid for event, pid in records if event == end}
        assert len(started) == 2
        assert started == stopped
    assert {pid for event, pid in records if event == "module-start"} == {
        pid for event, pid in records if event == "app-start"
    }
