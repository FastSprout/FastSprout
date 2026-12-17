import inspect
import py_compile
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .fixtures import gone, load_module, prepare_metadata


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("metadata", "override", "expected", "documented", "description"),
    [
        ("absent", False, 404, False, None),
        ("fresh", False, 404, True, "Read the item."),
        ("optimized_once", False, 404, True, "Read the item."),
        ("optimized", False, 404, True, "Read the item."),
        ("optimized_stale", False, 409, False, None),
        ("fresh", True, 410, True, "Read the item."),
        ("stale", False, 409, False, None),
        ("deep", False, 404, False, None),
        ("wrong_module", False, 404, False, None),
        ("legacy", False, 404, True, None),
        ("explicit", False, 404, True, "Explicit description."),
    ],
)
async def test_bytecode_module_documents_declared_http_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata: str,
    override: bool,
    expected: int,
    documented: bool,
    description: str | None,
) -> None:
    # given
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "1.0.0"\n')
    source = tmp_path / "bytecode_facade.py"
    decorator = (
        '@rest.query(description="Explicit description.")'
        if metadata == "explicit"
        else "@rest.query"
    )
    source.write_text(
        "from collections.abc import Awaitable, Callable\n"
        "from functools import partial\n"
        "from fastapi import HTTPException\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "exec('def dynamic(): return None')\n"
        "VALUES = ('one', 'two', 'three')[1:]\n"
        "assert VALUES\n"
        "async def configured(value: str) -> str:\n"
        '    """Read the configured value."""\n'
        "    return value\n"
        f"{decorator}\n"
        "async def read_item() -> str:\n"
        '    """Read the item."""\n'
        "    error = HTTPException(404)\n"
        "    raise error from None\n"
        "class Public(Facade):\n"
        "    fixed = rest.get('/fixed')(partial(configured, 'saved'))\n"
        "    item: Callable[[], Awaitable[str]] = read_item\n"
    )
    compiled = tmp_path / "bytecode_facade.pyc"
    prepare_metadata(source, metadata, monkeypatch)
    optimization = {"optimized_once": 1, "optimized": 2, "optimized_stale": 2}
    py_compile.compile(
        str(source),
        cfile=str(compiled),
        doraise=True,
        optimize=optimization.get(metadata, -1),
    )
    source.unlink()
    loaded = load_module(compiled, monkeypatch)
    inspect.unwrap(loaded.Public.item).__doc__ = None
    public: type[Facade] = loaded.Public
    api = Rest()
    api.include(Module(public))
    app = api.asgi(Boot(api))
    if override:
        app.add_exception_handler(404, gone)
    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v1/item")
        schema = (await client.get("/api/public/v1/openapi.json")).json()
    # then
    assert response.status_code == expected
    operation = schema["paths"]["/item"]["get"]
    assert operation.get("description") == description
    responses = operation["responses"]
    assert (str(expected) in responses) is documented
    assert "429" not in responses
    if metadata == "optimized":
        assert (
            schema["paths"]["/fixed"]["get"]["description"]
            == "Read the configured value."
        )
    if metadata.endswith("stale"):
        assert "404" not in responses
