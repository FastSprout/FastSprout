"""Compile the same schema for the local server and Python clients."""

from importlib.resources import files
from pathlib import Path
from shutil import which
from sysconfig import get_path
from tempfile import TemporaryDirectory

from google.protobuf.descriptor_pb2 import (
    FileDescriptorProto,
    FileDescriptorSet,
)
from grpc_tools import protoc

from fastsprout.core import FastSproutError

from .schema import Contract

__all__ = ["compile_contract", "compile_files", "generate", "write_source"]


def client_options(folder: Path) -> list[str]:
    plugin = "protoc-gen-mypy_grpc"
    executable = which(plugin, path=get_path("scripts")) or which(plugin)
    if not executable:
        raise FastSproutError(f"Missing {plugin}. Install fastsprout[grpc]")
    return [
        f"--python_out={folder}",
        f"--pyi_out={folder}",
        f"--grpc_python_out={folder}",
        f"--plugin={plugin}={executable}",
        f"--mypy_grpc_out={folder}",
    ]


def compile_contract(
    source: Path, *, clients: bool = False
) -> FileDescriptorProto:
    return compile_files(source, clients=clients)[0]


def compile_files(
    source: Path, *, clients: bool = False, imports: bool = False
) -> tuple[FileDescriptorProto, ...]:
    with TemporaryDirectory() as work:
        output = Path(work) / "descriptor.bin"
        args = [
            "protoc",
            f"-I{source.parent}",
            f"--descriptor_set_out={output}",
        ]
        if imports:
            args.extend(
                [
                    "--include_imports",
                    f"-I{files('grpc_tools').joinpath('_proto')}",
                ]
            )
        if clients:
            args.extend(client_options(source.parent))
        if protoc.main([*args, source.name]):
            raise FastSproutError(f"Cannot compile {source.name}")
        return tuple(FileDescriptorSet.FromString(output.read_bytes()).file)


def surface(file: FileDescriptorProto) -> dict[str, tuple[object, ...]]:
    entries: dict[str, tuple[object, ...]] = {"package": (file.package,)}
    entries.update(
        {
            f"{enum.name}.{member.name}": (member.number,)
            for enum in file.enum_type
            for member in enum.value
        }
    )
    for message in file.message_type:
        entries[message.name] = ()
        for nested in message.nested_type:
            entries[f"{message.name}.{nested.name}"] = (
                nested.SerializeToString(),
            )
        for field in message.field:
            entries[f"{message.name}.{field.name}"] = (
                field.number,
                field.type,
                field.type_name,
                field.label,
                field.proto3_optional,
            )
    for service in file.service:
        entries.update(
            {
                f"{service.name}/{method.name}": (method.SerializeToString(),)
                for method in service.method
            }
        )
    return entries


def check_contract(previous: Path, current: FileDescriptorProto) -> None:
    old = surface(compile_contract(previous))
    new = surface(current)
    changed = sorted(
        name for name, value in old.items() if new.get(name) != value
    )
    if changed:
        raise FastSproutError(
            f"Incompatible {previous.name}: {', '.join(changed)}"
        )


def write_source(folder: Path, contract: Contract) -> Path:
    source = folder / (
        (contract.package.replace(".", "_") or "service") + ".proto"
    )
    source.write_text(contract.source(), encoding="utf-8")
    return source


def generate(
    contracts: dict[str, Contract], output: Path, *, check: bool
) -> None:
    if not contracts:
        raise FastSproutError("No @grpc actions in the selected modules")
    with TemporaryDirectory() as work:
        folder = Path(work)
        for contract in contracts.values():
            source = write_source(folder, contract)
            file = compile_contract(source, clients=not check)
            verify(output / source.name, file, check=check)
        if check:
            check_packages(output, folder)
        else:
            output.mkdir(parents=True, exist_ok=True)
            for path in folder.iterdir():
                (output / path.name).write_bytes(path.read_bytes())


def verify(previous: Path, file: FileDescriptorProto, *, check: bool) -> None:
    if previous.exists():
        check_contract(previous, file)
    elif check:
        raise FastSproutError(f"Missing reference contract {previous}")


def check_packages(previous: Path, current: Path) -> None:
    removed = sorted(
        path.name
        for path in previous.glob("*.proto")
        if not (current / path.name).exists()
    )
    if removed:
        raise FastSproutError(f"Removed gRPC contracts: {', '.join(removed)}")
