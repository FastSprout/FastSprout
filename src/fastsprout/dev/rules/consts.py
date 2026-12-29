"""Constants used by development checks."""

from pathlib import Path

__all__ = [
    "ALLOWED_MODULES",
    "DTO_BASE",
    "ENTITY_BASE",
    "EVENT_BASE",
    "IMPLEMENTATION_IMPORTS",
    "MIN_RELATED_MODULES",
    "NON_SCHEMA_BASES",
    "PROJECT_ROOT",
    "PROTOCOL_BASES",
    "SCHEMA_BASE",
    "TYPING_MODULES",
]

MIN_RELATED_MODULES = 3
PROJECT_ROOT = Path.cwd().resolve()
PROTOCOL_BASES = {"typing.Protocol", "typing_extensions.Protocol"}
SCHEMA_BASE = "fastsprout.core.schema.BaseSchema"
ENTITY_BASE = "fastsprout.data.entity.Entitieable"
EVENT_BASE = "fastsprout.core.event.Event"
DTO_BASE = "fastsprout.core.dto.base.DTO"
NON_SCHEMA_BASES = {
    DTO_BASE,
    EVENT_BASE,
    "fastsprout.actions.service.datas.types.Page",
}

ALLOWED_MODULES = frozenset({"asyncio", "fastsprout", "typing"})
TYPING_MODULES = frozenset({"typing", "typing_extensions"})
IMPLEMENTATION_IMPORTS = {
    "fastsprout": frozenset({"typing_extensions"}),
    "fastsprout.actions": frozenset({"annotated_types", "pydantic"}),
    "fastsprout.boot.server": frozenset({"starlette"}),
    "fastsprout.boot": frozenset({"packaging", "pydantic_settings", "typer"}),
    "fastsprout.boot.implementation.settings_export": frozenset(
        {"pydantic", "pydantic_settings_export"}
    ),
    "fastsprout.boot.implementation.source_graph": frozenset({"grimp"}),
    "fastsprout.boot.implementation.single_module_graph": frozenset({"grimp"}),
    "fastsprout.boot.scaffold": frozenset({"copier", "pydantic"}),
    "fastsprout.core": frozenset(
        {"annotated_types", "pydantic", "pydantic_core"}
    ),
    "fastsprout.core.fields": frozenset({"sqlalchemy"}),
    "fastsprout.core.depends.marker": frozenset({"fastapi"}),
    "fastsprout.data": frozenset({"annotated_types"}),
    "tests.fastsprout.data.files": frozenset({"aiobotocore"}),
    "fastsprout.data.files.implementation.local": frozenset({"anyio"}),
    "fastsprout.data.files.implementation.batch": frozenset({"anyio"}),
    "fastsprout.data.files.s3.settings": frozenset({"pydantic_settings"}),
    "fastsprout.data.files.s3": frozenset(
        {"aiobotocore", "anyio", "botocore", "types_aiobotocore_s3"}
    ),
    "fastsprout.data.relationship": frozenset({"pydantic_core", "sqlmodel"}),
    "fastsprout.data.backend.sql": frozenset(
        {"pydantic_core", "sqlalchemy", "sqlmodel"}
    ),
    "fastsprout.dev.rules": frozenset({"astroid", "pylint"}),
    "fastsprout.interfaces.tui": frozenset(
        {"pydantic", "pydantic_core", "textual", "rich", "textual_image"}
    ),
    "fastsprout.interfaces.cli": frozenset(
        {"pydantic", "pydantic_core", "rich", "typer"}
    ),
    "fastsprout.interfaces.grpc.implementation": frozenset(
        {
            "grpc",
            "google",
            "grpc_reflection",
            "grpc_tools",
            "pydantic",
            "pydantic_core",
        }
    ),
    "fastsprout.interfaces.web.implementation": frozenset(
        {"nicegui", "fastapi", "starlette"}
    ),
    "tests.fastsprout.interfaces.grpc": frozenset(
        {"grpc", "google", "grpc_reflection"}
    ),
    "tests.fastsprout.interfaces.web": frozenset({"httpx", "nicegui"}),
    "fastsprout.interfaces.mcp.implementation": frozenset({"mcp", "starlette"}),
    "fastsprout.interfaces.events": frozenset({"croniter", "pydantic"}),
    "fastsprout.interfaces.events.backend.implementation": frozenset(
        {"bubus", "faststream"}
    ),
    "fastsprout.interfaces.common.implementation.server": frozenset(
        {"pydantic_settings"}
    ),
    "fastsprout.interfaces.common.implementation.network": frozenset(
        {"starlette"}
    ),
    "fastsprout.interfaces.common.protocols.network": frozenset({"starlette"}),
    "fastsprout.interfaces.common.implementation.options": frozenset(
        {"typer", "pydantic"}
    ),
    "fastsprout.interfaces.common.implementation.result": frozenset({"rich"}),
    "fastsprout.interfaces.common": frozenset(
        {"pydantic", "pydantic_core", "pydantic_settings"}
    ),
    "fastsprout.interfaces.rest": frozenset(
        {
            "anyio",
            "fastapi",
            "packaging",
            "pydantic",
            "pydantic_core",
            "starlette",
        }
    ),
    "fastsprout.modular": frozenset(
        {"mkdocs", "packaging", "pydantic", "pydantic_settings"}
    ),
    "fastsprout.testing": frozenset({"testcontainers"}),
    "fastsprout.testing.core": frozenset(
        {"hypothesis", "pytest", "pytest_asyncio", "typeguard"}
    ),
    "fastsprout.testing.mcp": frozenset({"httpx", "mcp", "starlette"}),
    "fastsprout.testing.tui": frozenset({"textual"}),
    "fastsprout.testing.data": frozenset({"sqlalchemy", "sqlmodel"}),
    "fastsprout.testing.events": frozenset({"aio_pika", "faststream"}),
    "fastsprout.testing.interfaces": frozenset(
        {"fastapi", "httpx", "starlette"}
    ),
    "scripts.build_docs": frozenset(
        {
            "argparse",
            "io",
            "json",
            "logging",
            "mkdocs",
            "os",
            "packaging",
            "pathlib",
            "re",
            "scripts",
            "shutil",
            "subprocess",
            "sys",
            "tarfile",
            "tempfile",
            "tomllib",
        }
    ),
    "scripts.docs_landing": frozenset(
        {
            "json",
            "mkdocs",
            "packaging",
            "pathlib",
            "scripts",
            "shutil",
            "xml",
        }
    ),
    "scripts.docs_nav": frozenset(
        {
            "html",
            "io",
            "mkdocs",
            "os",
            "pathlib",
            "re",
            "shlex",
            "subprocess",
            "sys",
            "tempfile",
            "tomllib",
            "urllib",
            "zipfile",
        }
    ),
    "scripts.example_navigation": frozenset(
        {"collections", "itertools", "pathlib", "re"}
    ),
    "scripts.generate_readme_docs": frozenset(
        {
            "ast",
            "docs_nav",
            "example_navigation",
            "itertools",
            "os",
            "pathlib",
        }
    ),
    "tests": frozenset({"pytest", "tests", "typing_extensions"}),
    "tests.test_examples": frozenset({"markdown", "scripts"}),
    "tests.fastsprout.actions.service": frozenset(
        {"pydantic", "pydantic_settings", "sqlalchemy", "sqlmodel"}
    ),
    "tests.fastsprout.core": frozenset({"pydantic", "sqlalchemy", "sqlmodel"}),
    "tests.fastsprout.data": frozenset({"sqlalchemy", "sqlmodel"}),
    "tests.fastsprout.dev": frozenset({"astroid", "pylint"}),
    "tests.fastsprout.interfaces.common.implementation.test_network": frozenset(
        {"starlette"}
    ),
    "tests.fastsprout.interfaces.events.backend": frozenset(
        {"aiokafka", "bubus", "faststream", "pydantic"}
    ),
    "tests.fastsprout.interfaces.mcp": frozenset({"mcp", "httpx"}),
    "tests.fastsprout.interfaces.tui": frozenset({"textual", "rich"}),
    "tests.fastsprout.interfaces.rest": frozenset(
        {"httpx", "pydantic_settings"}
    ),
    "tests.fastsprout.testing.data": frozenset({"docker"}),
    "tests.fastsprout.testing.events": frozenset({"aiokafka"}),
    "tests.tools": frozenset({"pylint", "tools"}),
    "tests.tools.test_interface_lint_resilience": frozenset({"astroid"}),
    "boot.local": frozenset({"service_b"}),
    "modular.module_service_a.src.tests": frozenset({"service_a"}),
    "modular.module_service_b.src.service_b": frozenset({"service_a"}),
    "modular.module_service_b.src.tests": frozenset(
        {
            "importlib",
            "packaging",
            "pathlib",
            "service_a",
            "service_b",
            "sys",
            "tests",
        }
    ),
}
