"""Optional source inspection must not prevent REST startup."""

import linecache
from pathlib import Path
from typing import cast

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import HTTPException, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class TestChangedSource:
    @pytest.mark.parametrize("in_memory", [False, True])
    async def test_unparseable_source_does_not_block_action(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, in_memory: bool
    ) -> None:
        # given
        source = tmp_path / "action.py"

        class ResultSchema(BaseSchema):
            value: str

        text = (
            "@rest\nclass PricesService:\n"
            "    @rest.query\n"
            "    async def price(self) -> ResultSchema:\n"
            "        return ResultSchema(value='ok')\n"
        )
        namespace: dict[str, object] = {
            "__name__": __name__,
            "rest": rest,
            "ResultSchema": ResultSchema,
        }
        filename = f"<{tmp_path.name}>" if in_memory else str(source)
        exec(compile(text, filename, "exec"), namespace)
        service = cast(type, namespace["PricesService"])
        broken = "#\n#\ndef price():\n    value = 'unfinished\n"
        linecache.clearcache()
        if in_memory:
            monkeypatch.setitem(
                linecache.cache,
                filename,
                (len(broken), None, broken.splitlines(keepends=True), filename),
            )
        else:
            source.write_text(broken)

        class Public(Facade):
            prices: object = service()

        api = Rest()
        api.include(Module(Public))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/public/v0/prices")
            schema = await client.get("/api/public/v0/openapi.json")

        # then
        assert response.status_code == 200
        assert response.json() == {"value": "ok"}
        assert schema.status_code == 200

    @pytest.mark.parametrize("changed", [False, True])
    async def test_changed_valid_source_does_not_invent_status(
        self, tmp_path: Path, changed: bool
    ) -> None:
        # given
        source = tmp_path / "action.py"

        class ResultSchema(BaseSchema):
            value: str

        text = (
            "@rest\nclass PricesService:\n"
            "    @rest.query\n"
            "    async def price(self, fail: bool = False) -> ResultSchema:\n"
            "        if fail: raise HTTPException(404)\n"
            "        return ResultSchema(value='ok')\n"
        )
        source.write_text(text)
        namespace: dict[str, object] = {
            "__name__": __name__,
            "rest": rest,
            "HTTPException": HTTPException,
            "ResultSchema": ResultSchema,
        }
        exec(compile(text, str(source), "exec"), namespace)
        service = cast(type, namespace["PricesService"])
        if changed:
            source.write_text(text.replace("404", "403"))
        linecache.clearcache()

        class Public(Facade):
            prices: object = service()

        api = Rest()
        api.include(Module(Public))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/public/v0/prices?fail=true")
            schema = (await client.get("/api/public/v0/openapi.json")).json()

        # then
        statuses = schema["paths"]["/prices"]["get"]["responses"]
        assert response.status_code == 404
        assert "403" not in statuses
        assert ("404" in statuses) is not changed
