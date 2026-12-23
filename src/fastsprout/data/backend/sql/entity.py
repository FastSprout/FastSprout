from collections.abc import Mapping
from contextlib import AbstractAsyncContextManager
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Generic,
    Protocol,
    Self,
    dataclass_transform,
)

from sqlalchemy import MetaData
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import registry as sa_registry
from sqlmodel import Field as SQLPydField
from sqlmodel import SQLModel, Table
from sqlmodel.main import SQLModelMetaclass
from typing_extensions import TypeVar

from fastsprout.core import Field, InternalField, ReadField, Schema
from fastsprout.core.dto import is_dto_base
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.fields.field import (
    check_field_visibility,
    model_building_context_var,
)
from fastsprout.core.fields.has_orm import HasOrm
from fastsprout.core.fields.metaclass import (
    collect_field_descriptors,
    convert_field_specifiers,
    read_annotations,
    unwrap_field_annotations,
)
from fastsprout.core.types import IdentificatorType
from fastsprout.data.backend.implementation import Signpost
from fastsprout.data.entity import Entitieable, Signpostable
from fastsprout.data.relationship import inject_relationship_keys

__all__ = [
    "SQL_ENTITY_REGISTRY",
    "SQLEntity",
    "SQLEntityClassable",
    "SQLRecord",
    "SQLSignpost",
    "SQLSource",
    "TypedSQLMeta",
    "validate_source",
    "validate_source_type",
]

type SQLSource = Signpostable[AbstractAsyncContextManager[AsyncSession]]
type SQLRecord = SQLEntity[IdentificatorType]

IDT = TypeVar("IDT", bound=IdentificatorType, covariant=True)
SourceT = TypeVar(
    "SourceT",
    bound=Signpostable[AbstractAsyncContextManager[AsyncSession]],
    default=Signpostable[AbstractAsyncContextManager[AsyncSession]],
    covariant=True,
)

SQL_ENTITY_REGISTRY = sa_registry(metadata=MetaData())


def mro_field_names(cls: type) -> list[str]:
    """All Field-annotated names declared anywhere in the class's MRO."""
    seen: set[str] = set()
    out: list[str] = []
    for klass in cls.__mro__:
        for fname in klass.__dict__.get("__fastsprout_fields__", ()):
            if fname not in seen:
                seen.add(fname)
                out.append(fname)
    return out


@dataclass_transform(
    kw_only_default=True, field_specifiers=(Field, SQLPydField)
)
class TypedSQLMeta(SQLModelMetaclass):
    """SQLModel metaclass + fastsprout Field installation.

    1. __new__: unwrap Field[T] -> T for Pydantic/SQLModel
    2. __init__: capture SA InstrumentedAttribute and install Field carrying it
    """

    if not TYPE_CHECKING:

        def __getattr__(cls, name: str) -> object:  # noqa: N805  # metaclass
            check_field_visibility(cls, name)
            return super().__getattr__(name)

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: Mapping[str, object],
        **kwargs: object,
    ) -> "TypedSQLMeta":
        namespace = dict(namespace)
        if any(is_dto_base(base) for base in bases):
            return type.__new__(
                mcs, name, bases, namespace, init=kwargs.get("init", False)
            )
        if (
            "table" not in kwargs
            and "__pydantic_generic_metadata__" not in kwargs
            and any(isinstance(b, TypedSQLMeta) for b in bases)
        ):
            kwargs["table"] = True
        annotations = read_annotations(namespace)
        field_descriptors = collect_field_descriptors(annotations)
        field_names = list(field_descriptors)
        unwrap_field_annotations(annotations, namespace)
        relationship_keys = inject_relationship_keys(
            name, annotations, namespace
        )
        convert_field_specifiers(namespace, field_names)
        field_names.extend(
            key for key in relationship_keys if key not in field_descriptors
        )

        for fname in field_names:
            if isinstance(annotations.get(fname), TypeVar):
                annotations[fname] = object
        namespace["__fastsprout_fields__"] = field_names
        namespace["__fastsprout_descriptors__"] = {
            **dict.fromkeys(relationship_keys, InternalField),
            **field_descriptors,
        }
        token = model_building_context_var.set(True)
        try:
            cls: TypedSQLMeta = super().__new__(
                mcs, name, bases, namespace, **kwargs
            )
            return cls
        finally:
            model_building_context_var.reset(token)

    def __init__[Value](
        self,
        name: str,
        bases: tuple[type, ...],
        namespace: Mapping[str, Value],
        **kwargs: Value,
    ) -> None:
        if any(is_dto_base(base) for base in bases):
            return
        # SQLModel drops this keyword before delegating to Pydantic.
        if metadata := kwargs.get("__pydantic_generic_metadata__"):
            type.__setattr__(self, "__pydantic_generic_metadata__", metadata)
        super().__init__(name, bases, dict(namespace), **kwargs)
        if hasattr(self, "__table__"):
            model_fields = getattr(self, "model_fields", {})
            targets = [n for n in mro_field_names(self) if n in model_fields]
            mapper_attrs = sa_inspect(self).attrs
        else:
            targets = self.__dict__.get("__fastsprout_fields__", [])
            mapper_attrs = {}
        descriptors = {
            name: descriptor
            for base in reversed(self.__mro__)
            for name, descriptor in vars(base)
            .get("__fastsprout_descriptors__", {})
            .items()
        }
        for fname in targets:
            orm_attr = (
                mapper_attrs[fname].class_attribute
                if fname in mapper_attrs
                else None
            )
            descriptor: Field[object] = descriptors.get(
                fname, Field
            ).descriptor(fname, orm_attr)
            descriptor.__set_name__(self, fname)
            setattr(self, fname, descriptor)


class SQLSignpost(Signpost[AbstractAsyncContextManager[AsyncSession]]):
    def bind[ID: IdentificatorType](
        self, entity: "type[SQLEntity[ID, Self]]"
    ) -> None:
        """Assign this signpost after checking the entity's declared source."""
        validate_source_type(entity, self)
        entity.__signpost__ = self


class BaseSQLEntity[ID: IdentificatorType](
    Entitieable[ID, AbstractAsyncContextManager[AsyncSession]]
):
    __signpost__: SQLSource


class SQLEntity(
    SQLModel,
    Schema,
    HasOrm[Mapped[object]],
    BaseSQLEntity[IDT],
    # SQLModel requires legacy generics for inherited model parameters.
    Generic[IDT, SourceT],
    metaclass=TypedSQLMeta,
    registry=SQL_ENTITY_REGISTRY,
):
    """SQL entity with an optional signpost type checked on declaration."""

    if TYPE_CHECKING:
        __table__: ClassVar[Table]

    id: ReadField[IDT]

    @classmethod
    def __sql_entity__(cls) -> type[Self]:
        return cls

    @classmethod
    def __sql_source__(cls) -> type[SourceT]:
        """Expose the source type for inference without constructing a source."""
        raise FastSproutTypeError(
            "SQL source type anchors are not runtime factories"
        )

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        validate_source(cls)


class SQLEntityClassable[E, S: SQLSource](Protocol):
    def __sql_entity__(self) -> type[E]: ...

    def __sql_source__(self) -> type[S]: ...


def validate_source(
    entity: type[SQLEntity[IDT, SourceT]], source: SQLSource | None = None
) -> None:
    """Check the current signpost against the entity's declared source type."""
    if source is not None:
        if entity.signpost() is not source:
            raise FastSproutTypeError(
                "SQL queries require their declared signpost"
            )
        validate_source_type(entity, source)
    elif hasattr(entity, "__signpost__"):
        validate_source_type(entity, entity.signpost())


def validate_source_type(entity: type[SQLModel], source: SQLSource) -> None:
    """Validate a candidate before changing the entity's source binding."""
    for base in entity.__mro__:
        metadata = vars(base).get("__pydantic_generic_metadata__", {})
        arguments = metadata.get("args", ())
        if len(arguments) == 2 and metadata.get("origin") is SQLEntity:
            source_type = arguments[1]
            if (
                isinstance(source_type, type)
                and hasattr(source_type, "factory")
                and not isinstance(source, source_type)
            ):
                raise FastSproutTypeError(
                    f"{entity.__name__}.__signpost__ must be an instance of {source_type.__name__}"
                )
