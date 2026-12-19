"""Optional source inspection must not prevent REST startup."""

import linecache
from pathlib import Path
from typing import cast

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class TestChangedSource:
    async def test_unparseable_source_does_not_block_action(
        self, tmp_path: Path
    ) -> None:
        # given
        source = tmp_path / "action.py"

        class ResultSchema(BaseSchema):
            value: str

        source.write_text(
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
        exec(compile(source.read_text(), str(source), "exec"), namespace)
        service = cast(type, namespace["PricesService"])
        source.write_text("#\n#\ndef price():\n    value = 'unfinished\n")
        linecache.clearcache()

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
