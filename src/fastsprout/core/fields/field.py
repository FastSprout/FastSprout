import contextvars
from collections.abc import Callable
from copy import deepcopy
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Generic,
    Self,
    TypedDict,
    cast,
    overload,
)

from typing_extensions import TypeVar

from fastsprout.core.exceptions import FastSproutAttributeError
from fastsprout.core.types.undefined import Undefined, UndefinedType

from .field_assigment import FieldAssignment
from .field_ref import FieldRef
from .has_orm import HasOrm

if TYPE_CHECKING:
    from sqlalchemy.orm import Mapped

    from .visibility import (
        ExtraReadable,
        ExtraWritable,
        Internalable,
        Readable,
        SQLExtraReadable,
        SQLExtraWritable,
        SQLFieldable,
        SQLInternalable,
        SQLReadable,
        SQLWritable,
        Writable,
    )

__all__ = [
    "Field",
    "FieldConstraints",
    "check_field_visibility",
    "model_building_context_var",
]

model_building_context_var: contextvars.ContextVar[bool] = (
    contextvars.ContextVar("fastsprout_model_building", default=False)
)


def check_field_visibility(owner: type, name: str) -> None:
    if name in vars(owner).get("__fastsprout_forbidden__", ()):
        operations = sorted(owner.__fastsprout_operations__)
        raise FastSproutAttributeError(
            f"Field {name!r} not accessible in DTO (operations: {operations})"
        )


T = TypeVar("T")
FieldOwner = TypeVar("FieldOwner", default=object)
FieldOrm = TypeVar("FieldOrm", default=None)


class FieldConstraints(TypedDict, total=False):
    gt: int | float
    ge: int | float
    lt: int | float
    le: int | float
    min_length: int
    max_length: int
    alias: str


class Field(Generic[T, FieldOwner, FieldOrm]):
    """Typed field descriptor.

    Annotation form: `is_active: Field[bool]`

    Behavior:
      - On class:    `Hero.is_active` -> FieldRef[Hero, bool, OrmCtor]
        (carries entity binding for repository.select; the SQLAlchemy
        overload types `.orm` as `Mapped[T]`)
      - On instance: `hero.is_active` -> bool (the value)

    Declare defaults with `Field(...)` so the type checker and the model
    builder see the same field declaration:

        class Hero(BaseSchema):
            age: Field[int] = Field(default=0)
            uid: Field[UUID] = Field(default_factory=uuid4)

    Use `.set(value)` for partial-update assignment objects:
        Hero.is_active.set(True)        # FieldAssignment[bool]
    """

    __slots__ = ("constraints", "default", "default_factory", "name", "orm")
    __fastsprout_ops__: ClassVar[frozenset[str]] = frozenset({"read", "write"})

    def __init__(
        self,
        *,
        default: T | UndefinedType = Undefined,
        default_factory: Callable[[], T] | None = None,
        gt: int | float | None = None,
        ge: int | float | None = None,
        lt: int | float | None = None,
        le: int | float | None = None,
        min_length: int | None = None,
        max_length: int | None = None,
        alias: str | None = None,
    ) -> None:
        self.name: str = ""
        self.orm: FieldOrm | None = None
        self.default: T | UndefinedType = default
        self.default_factory: Callable[[], T] | None = default_factory
        self.constraints: FieldConstraints = cast(
            FieldConstraints,
            {
                key: value
                for key, value in {
                    "gt": gt,
                    "ge": ge,
                    "lt": lt,
                    "le": le,
                    "min_length": min_length,
                    "max_length": max_length,
                    "alias": alias,
                }.items()
                if value is not None
            },
        )

    @classmethod
    def descriptor(cls, name: str, orm: FieldOrm | None = None) -> Self:
        """Internal: build the descriptor installed on model classes.

        Metaclasses use this to bypass the public specifier constructor.
        """
        self = cls.__new__(cls)
        self.name = name
        self.orm = orm
        self.default = Undefined
        self.default_factory = None
        self.constraints = {}
        return self

    def __set_name__(self, owner: type, name: str) -> None:
        self.name = name

    def set(self, value: T) -> FieldAssignment[T]:
        return FieldAssignment(self.name, value)

    if TYPE_CHECKING:

        @overload
        def __get__[E: SQLExtraReadable](
            self: "Field[T, ExtraReadable, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: SQLExtraWritable](
            self: "Field[T, ExtraWritable, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: SQLReadable](
            self: "Field[T, Readable, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: SQLWritable](
            self: "Field[T, Writable, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: SQLInternalable](
            self: "Field[T, Internalable, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: SQLFieldable](
            self: "Field[T, object, FieldOrm]",
            instance: None,
            owner: type[E],
        ) -> FieldRef[E, T, Mapped[T]]: ...

        @overload
        def __get__[E: Readable](
            self: "Field[T, Readable, FieldOrm]", instance: None, owner: type[E]
        ) -> FieldRef[E, T, FieldOrm | None]: ...

    @overload
    def __get__[OrmCtor](
        self: "Field[T, object, FieldOrm]",
        instance: None,
        owner: type[HasOrm[OrmCtor]],
    ) -> FieldRef[HasOrm[OrmCtor], T, OrmCtor]: ...
    @overload
    def __get__[E](
        self: "Field[T, object, FieldOrm]", instance: None, owner: type[E]
    ) -> FieldRef[E, T, FieldOrm | None]: ...
    @overload
    def __get__(
        self, instance: None, owner: type[FieldOwner]
    ) -> FieldRef[FieldOwner, T, FieldOrm | None]: ...
    @overload
    def __get__(self, instance: FieldOwner, owner: type[FieldOwner]) -> T: ...
    def __get__(self, instance: object | None, owner: type) -> object:
        if model_building_context_var.get() and instance is None:
            raise FastSproutAttributeError(self.name)
        self.check_visibility(owner)
        if instance is None:
            return FieldRef(self.name, owner, self.orm)
        try:
            return instance.__dict__[self.name]  # type: ignore[no-any-return]
        except KeyError:
            value = self.default_value(type(instance).__name__)
            instance.__dict__[self.name] = value
            return value

    def default_value(self, owner_name: str) -> T:
        if self.default_factory is not None:
            return self.default_factory()
        if not isinstance(self.default, UndefinedType):
            return deepcopy(self.default)
        raise FastSproutAttributeError(
            f"{owner_name!r} object has no attribute {self.name!r}"
        )

    def check_visibility(self, owner: type) -> None:
        check_field_visibility(owner, self.name)

    def __set__(self, instance: FieldOwner, value: T) -> None:
        self.check_visibility(type(instance))
        instance.__dict__[self.name] = value

    def __repr__(self) -> str:
        return f"Field({self.name!r})"
