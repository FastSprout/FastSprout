"""Generate importable BaseSchema declarations from compiled proto3 descriptors."""

from keyword import iskeyword
from pathlib import Path

from google.protobuf.descriptor_pb2 import (
    DescriptorProto,
    EnumDescriptorProto,
    FileDescriptorProto,
)
from google.protobuf.descriptor_pb2 import FieldDescriptorProto as Field

from fastsprout.core import BaseSchema, FastSproutError

from .. import ProtoMethod
from .compiler import compile_files

__all__ = ["generate_schemas", "generate_service"]


def python_name(name: str) -> str:
    if iskeyword(name) or not name.isidentifier() or name.startswith("_"):
        raise FastSproutError(
            f"Invalid Python name in Protobuf contract: {name}"
        )
    return name


def scalar(kind: str) -> tuple[str, str]:
    match kind:
        case "string":
            return "str", "''"
        case "bytes":
            return "bytes", "b''"
        case "double" | "float":
            return "float", "0.0"
        case "bool":
            return "bool", "False"
        case _:
            return "int", "0"


class Models:
    def __init__(self) -> None:
        self.messages: dict[str, DescriptorProto] = {}
        self.enums: dict[str, EnumDescriptorProto] = {}
        self.maps: dict[str, DescriptorProto] = {}
        self.names: dict[str, str] = {}

    def add(self, parent: str, message: DescriptorProto) -> None:
        key = f"{parent}.{message.name}"
        if message.options.map_entry:
            self.maps[key] = message
            return
        self.messages[key] = message
        for nested in message.nested_type:
            self.add(key, nested)
        for enum in message.enum_type:
            self.enums[f"{key}.{enum.name}"] = enum

    def collect(self, file: FileDescriptorProto) -> None:
        if file.syntax != "proto3":
            raise FastSproutError(f"Expected proto3 in {file.name}")
        parent = "." + file.package if file.package else ""
        for message in file.message_type:
            self.add(parent, message)
        for enum in file.enum_type:
            self.enums[f"{parent}.{enum.name}"] = enum

    def resolve(self) -> None:
        used = {
            "BaseSchema",
            "Annotated",
            "ClassVar",
            "ProtoEnum",
            "ProtoField",
        }
        for key in (*self.enums, *self.messages):
            name = python_name(key.rsplit(".", 1)[1])
            if key in self.messages and not name.endswith("Schema"):
                name += "Schema"
            if name in used:
                raise FastSproutError(
                    f"Ambiguous generated name {name} for {key}"
                )
            used.add(name)
            self.names[key] = name

    def value(self, field: Field) -> tuple[str, str, str]:
        if field.HasField("oneof_index") and not field.proto3_optional:
            raise FastSproutError(f"Unsupported oneof field {field.name}")
        if field.type_name:
            name = self.names[field.type_name]
            wire = field.type_name.rsplit(".", 1)[1]
            if field.type_name in self.enums:
                first = self.enums[field.type_name].value[0]
                return name, f"{name}.{first.name}", wire
            return name, "None", wire
        kind = Field.Type.Name(field.type).removeprefix("TYPE_").lower()
        annotation, default = scalar(kind)
        return annotation, default, kind

    def field(self, field: Field) -> tuple[str, str, str]:
        if field.type_name in self.maps:
            key, value = self.maps[field.type_name].field
            k, _, kt = self.value(key)
            v, _, vt = self.value(value)
            return f"dict[{k}, {v}]", "{}", f"map<{kt}, {vt}>"
        annotation, default, wire = self.value(field)
        if field.label == Field.LABEL_REPEATED:
            return f"list[{annotation}]", "[]", f"repeated {wire}"
        if field.proto3_optional:
            return f"{annotation} | None", "None", f"optional {wire}"
        if default == "None":
            annotation += " | None"
        return annotation, default, wire

    def declaration(self, key: str, message: DescriptorProto) -> list[str]:
        name = self.names[key]
        lines = [f"class {name}(BaseSchema):"]
        if message.name != name:
            lines.append(
                f"    __proto_name__: ClassVar[str] = {message.name!r}"
            )
        for field in message.field:
            attr = python_name(field.name)
            if hasattr(BaseSchema, attr):
                raise FastSproutError(f"Field {attr} shadows BaseSchema")
            annotation, default, wire = self.field(field)
            lines.append(
                f"    {attr}: Annotated[{annotation!r}, ProtoField({field.number}, {wire!r})] = {default}"
            )
        if len(lines) == 1:
            lines.append("    pass")
        return lines

    def source(self) -> str:
        self.resolve()
        lines = [
            "from typing import Annotated, ClassVar",
            "from fastsprout.core import BaseSchema",
            "from fastsprout.interfaces.grpc import ProtoEnum, ProtoField",
            f"__all__ = {list(self.names.values())!r}",
        ]
        for key, enum in self.enums.items():
            if len({v.number for v in enum.value}) != len(enum.value):
                raise FastSproutError(f"Unsupported enum aliases in {key}")
            lines.extend(["", f"class {self.names[key]}(ProtoEnum):"])
            lines.extend(
                f"    {python_name(v.name)} = {v.number}" for v in enum.value
            )
        for key, message in self.messages.items():
            lines.extend(["", *self.declaration(key, message)])
        lines.append("")
        lines.extend(
            f"{self.names[key]}.model_rebuild()" for key in self.messages
        )
        return "\n".join(lines) + "\n"


def generate_schemas(source: Path) -> str:
    """Read the entry file and its imports without executing any generated code."""
    return read_models(source)[0].source()


def read_models(source: Path) -> tuple[Models, FileDescriptorProto]:
    files = compile_files(source, imports=True)
    models = Models()
    for file in files:
        models.collect(file)
    return models, files[-1]


def generate_service(source: Path) -> tuple[str, list[ProtoMethod]]:
    """Read RPCs from the root file, with schemas from its whole import graph."""
    models, root = read_models(source)
    schemas = models.source()
    methods = []
    for service in root.service:
        for method in service.method:
            if method.client_streaming:
                raise FastSproutError(
                    f"Client streaming is unsupported: {service.name}.{method.name}"
                )
            methods.append(
                ProtoMethod(
                    root.package,
                    service.name,
                    method.name,
                    models.names[method.input_type],
                    models.names[method.output_type],
                    method.server_streaming,
                )
            )
    if not methods:
        raise FastSproutError(f"No RPC methods in {source.name}")
    return schemas, methods
