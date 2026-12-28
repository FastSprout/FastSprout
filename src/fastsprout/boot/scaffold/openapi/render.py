"""Translate JSON contracts to FastSprout schemas and REST action signatures."""

import re
from http import HTTPStatus

from fastsprout.core import FastSproutError

from .models import Operation, Parameter, Shape, identifier, schema_name

__all__ = ["Renderer"]


class Renderer:
    def __init__(self, components: dict[str, object]) -> None:
        self.components = components
        self.models: dict[str, str] = {}
        self.actions: dict[str, str] = {}
        self.tests: list[str] = []
        self.references: dict[str, str] = {}

    def annotation(self, shape: Shape, hint: str) -> str:
        if shape.ref:
            return self.reference(shape.ref)
        if shape.type == "array" and shape.items:
            return f"list[{self.annotation(shape.items, hint)}]"
        if shape.properties:
            return self.model(hint, shape)
        return self.primitive(shape, hint)

    def reference(self, ref: str) -> str:
        prefix = "#/components/schemas/"
        key = ref.removeprefix(prefix)
        if not ref.startswith(prefix) or key not in self.components:
            raise FastSproutError(f"Unknown or external schema reference {ref}")
        if ref not in self.references:
            name = schema_name(key)
            self.references[ref] = name
            self.model(name, Shape.model_validate(self.components[key]))
        return self.references[ref]

    @staticmethod
    def primitive(shape: Shape, hint: str) -> str:
        types = {
            "string": "str",
            "number": "float",
            "integer": "int",
            "boolean": "bool",
        }
        if shape.type not in types:
            raise FastSproutError(f"Unsupported OpenAPI schema for {hint}")
        return types[shape.type]

    def model(self, name: str, shape: Shape) -> str:
        if shape.type != "object" and not shape.properties:
            raise FastSproutError(f"Expected an object for {name}")
        fields = [
            Parameter(
                name=key,
                location="query",
                schema=value,
                required=key in shape.required,
            )
            for key, value in shape.properties.items()
        ]
        return self.fields(name, fields, body=True)

    def fields(
        self, name: str, fields: list[Parameter], *, body: bool = False
    ) -> str:
        if name in self.models:
            raise FastSproutError(f"Duplicate schema {name}")
        self.models[name] = ""
        lines = [f"class {name}(BaseSchema):"]
        seen: set[str] = set()
        for field in fields:
            attr = identifier(field.name)
            if attr in seen:
                raise FastSproutError(f"Duplicate field {name}.{attr}")
            seen.add(attr)
            kind = self.annotation(
                field.shape, name.removesuffix("Schema") + schema_name(attr)
            )
            lines.append(field_line(field, attr, kind, body=body))
        self.models[name] = "\n".join(lines if fields else [*lines, "    pass"])
        return name

    def action(
        self,
        method: str,
        path: str,
        operation: Operation,
        common: list[Parameter],
    ) -> None:
        if method not in {
            "get",
            "post",
            "put",
            "patch",
            "delete",
        } or not path.startswith("/"):
            raise FastSproutError(f"Unsupported operation {method} {path}")
        name = identifier(
            operation.operation_id
            or re.sub(r"\W+", "_", method + path).rstrip("_")
        )
        if name in self.actions or name in {"rest", "schemas"}:
            raise FastSproutError(f"Duplicate or reserved action {name}")
        base = schema_name(name).removesuffix("Schema")
        params = {
            (p.location, p.name): p for p in [*common, *operation.parameters]
        }
        request, model = self.request(
            base, path, list(params.values()), operation
        )
        argument = f"{model}.model_construct()" if model else ""
        self.tests.append(
            "    with raises(HTTPException) as error:\n"
            f"        await service.{name}({argument})\n"
            "    assert error.value.status_code == 501"
        )
        code, result = self.response(base, operation)
        options = (
            f", operation_id={operation.operation_id!a}"
            if operation.operation_id
            else ""
        )
        self.actions[name] = (
            f"@rest.{method}({path!a}, status_code='HTTP_{code.value}_{code.name}'{options})\n"
            f"async def {name}(self{', ' if request else ''}{request}) -> {result}:\n"
            '    raise HTTPException(status_code=501, detail="Not implemented")'
        )

    def request(
        self,
        base: str,
        path: str,
        params: list[Parameter],
        operation: Operation,
    ) -> tuple[str, str]:
        if set(re.findall(r"{([^}]+)}", path)) != {
            p.name for p in params if p.location == "path"
        }:
            raise FastSproutError(f"Path parameters do not match {path}")
        name = base + "RequestSchema"
        if operation.body:
            shape = operation.body.request_shape(path)
            if not params:
                model = self.payload(shape, name)
                return "request: " + model, model
            params.append(
                Parameter(
                    name="body",
                    location="body",
                    schema=shape,
                    required=True,
                )
            )
        if params:
            self.fields(name, params)
            return (
                f"request: schemas.{name}",
                f"schemas.{name}",
            )
        return "", ""

    def payload(self, shape: Shape, name: str) -> str:
        kind = self.annotation(shape, name)
        if not kind.endswith("Schema"):
            raise FastSproutError(f"Expected an object payload for {name}")
        return "schemas." + kind

    def response(
        self, base: str, operation: Operation
    ) -> tuple[HTTPStatus, str]:
        success = [key for key in operation.responses if key.startswith("2")]
        if len(success) != 1 or success[0] not in {"200", "201", "202", "204"}:
            raise FastSproutError(
                f"Expected one supported success response for {base}"
            )
        status = HTTPStatus(int(success[0]))
        response = operation.responses[success[0]]
        if status == HTTPStatus.NO_CONTENT and not response.content:
            return status, "None"
        return status, self.payload(
            response.json_shape(), base + "ResponseSchema"
        )


def field_line(field: Parameter, attr: str, kind: str, *, body: bool) -> str:
    shape = field.shape
    marker = "PydanticField" if body else field.location.title()
    options = [f"alias={field.name!a}"]
    for key, value in (
        ("ge", shape.minimum),
        ("le", shape.maximum),
        ("min_length", shape.min_length),
        ("max_length", shape.max_length),
    ):
        if value is not None:
            options.append(f"{key}={value!r}")
    required = field.required or field.location == "path"
    if shape.nullable or (not required and shape.default is None):
        kind += " | None"
    if "Schema" in kind:
        kind = repr(kind)
    default = "" if required else f" = {shape.default!a}"
    return f"    {attr}: Annotated[{kind}, {marker}({', '.join(options)})]{default}"
