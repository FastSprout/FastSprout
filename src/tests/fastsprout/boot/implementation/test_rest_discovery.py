"""REST selection keeps dependency modules private."""

from pathlib import Path
from textwrap import dedent

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest
from fastsprout.testing.interfaces import TestRest

from .conftest import load_installed_module


async def test_rest_discovers_only_selected_module_actions(
    installed_modules: Path,
) -> None:
    # given
    for name, result_field in (("a", "text"), ("b", "result")):
        path = installed_modules / f"example_{name}.py"
        path.write_text(
            path.read_text()
            + dedent(
                f"""
                from fastsprout.core import BaseSchema
                from fastsprout.interfaces.rest import rest

                class ResultSchema(BaseSchema):
                    result: str

                @rest.get('/{name}')
                async def endpoint(public: Public = Depends()) -> ResultSchema:
                    return ResultSchema(result=public.{result_field})
                """
            )
        )
    selected = load_installed_module("example_b")
    api = Rest()
    api.include(selected.module)

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/example-b/v1/b")
        dependency_response = await client.get("/api/example-a/v1/a")

    # then
    assert response.status_code == 200
    assert response.json() == {"result": "AB"}
    assert dependency_response.status_code == 404
    assert not hasattr(selected.Public, "endpoint")
    assert load_installed_module("example_a").events == [
        "open",
        "init",
        "close",
    ]
