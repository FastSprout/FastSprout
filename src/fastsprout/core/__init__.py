from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from pydantic import (
    AnyHttpUrl,
    PositiveInt,
    SecretStr,
    TypeAdapter,
    ValidationError,
)
from pydantic import Field as PydanticField

from .action import Actionable, ActionGroupable, TriggerActionable
from .context import Context
from .decorators import (
    hidden_lazy_await,
    lazy_await,
    typed_dataclass,
    typed_fields,
    typed_pyd_dataclass,
)
from .depends import DependencyInjector, Depends, Middleware, inject_depends
from .dto import (
    ExtraReadDTO,
    ExtraReadWriteDTO,
    ExtraWriteDTO,
    ReadDTO,
    ReadWriteDTO,
    WriteDTO,
    derive_read_dto,
    derive_read_write_dto,
    derive_write_dto,
    dto,
)
from .exceptions import BaseFastSproutError, FastSproutError
from .fields import (
    EntityVisibility,
    ExtraReadField,
    ExtraWriteField,
    Field,
    InternalField,
    ReadField,
    WriteField,
)
from .schema import BaseSchema, Schema
from .types.identificable import (
    IdentificatorType,
    IDType,
    PublicIDType,
)
from .types.iterable import Chunk
from .types.undefined import Undefined, UndefinedType

__all__ = [
    "UTC",
    "UUID",
    "ActionGroupable",
    "Actionable",
    "AnyHttpUrl",
    "BaseFastSproutError",
    "BaseSchema",
    "Chunk",
    "Context",
    "Decimal",
    "DependencyInjector",
    "Depends",
    "EntityVisibility",
    "ExtraReadDTO",
    "ExtraReadField",
    "ExtraReadWriteDTO",
    "ExtraWriteDTO",
    "ExtraWriteField",
    "FastSproutError",
    "Field",
    "IDType",
    "IdentificatorType",
    "InternalField",
    "Middleware",
    "Path",
    "PositiveInt",
    "PublicIDType",
    "PydanticField",
    "ReadDTO",
    "ReadField",
    "ReadWriteDTO",
    "Schema",
    "SecretStr",
    "StrEnum",
    "TriggerActionable",
    "TypeAdapter",
    "Undefined",
    "UndefinedType",
    "ValidationError",
    "WriteDTO",
    "WriteField",
    "asynccontextmanager",
    "dataclass",
    "datetime",
    "derive_read_dto",
    "derive_read_write_dto",
    "derive_write_dto",
    "dto",
    "hidden_lazy_await",
    "inject_depends",
    "lazy_await",
    "typed_dataclass",
    "typed_fields",
    "typed_pyd_dataclass",
    "uuid4",
]

if TYPE_CHECKING:
    from .decorators import typed_dataclass as dataclass
else:
    dataclass = typed_dataclass
