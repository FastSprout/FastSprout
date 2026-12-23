"""DTO derivation with visibility checked by ordinary Python type checkers."""

from typing import TYPE_CHECKING, ClassVar, Literal, Never

from ..exceptions import FastSproutAttributeError, FastSproutTypeError
from ..fields.field import Field
from ..fields.visibility import DTOVisibility
from ..types.schema import Schema
from .definition import DTODefinition, collect_definition

__all__ = ["DTO", "ReadDTO", "ReadWriteDTO", "WriteDTO", "dto", "is_dto_base"]

VALIDATION_ERROR = "DTOs use their constructor; validate at the boundary"


if TYPE_CHECKING:
    from fastsprout.core.fields.metaclass import TypedModelMeta
    from fastsprout.data.backend.sql.entity import TypedSQLMeta

    class DTOMeta(TypedSQLMeta, TypedModelMeta):
        """DTO constructors bypass entity dataclass transforms."""

else:
    # Let Python select the source entity's metaclass at runtime. Its DTO
    # branch already skips Pydantic construction and SQLAlchemy mapping.
    DTOMeta = type


class DTO(Schema, DTOVisibility, metaclass=DTOMeta):
    __fastsprout_operations__: ClassVar[frozenset[str]]
    __fastsprout_forbidden__: ClassVar[frozenset[str]]
    __fastsprout_source__: ClassVar[type]
    __fastsprout_definition__: ClassVar[DTODefinition]

    def __init_subclass__(
        cls, *, init: Literal[False] = False, **kwargs: object
    ) -> None:
        if init:
            raise FastSproutTypeError("DTO classes require init=False")
        super().__init_subclass__(**kwargs)
        # Concrete DTOs are declared after dto() and their entity descriptors.
        if DTO not in cls.__bases__:
            dto(cls)

    def __init__(self, **values: object) -> None:
        definition = get_definition(type(self))
        for name in values:
            check_name(type(self), name, definition)
        missing = definition.required - values.keys()
        if missing:
            raise FastSproutTypeError(
                f"Missing DTO fields: {', '.join(sorted(missing))}"
            )
        data = values.copy()
        for name, factory in definition.defaults.items():
            if name not in data:
                data[name] = factory(data)
        object.__setattr__(self, "__dict__", data)

    if not TYPE_CHECKING:

        def __getattr__(self, name: str) -> Never:
            check_name(type(self), name, get_definition(type(self)))
            raise FastSproutAttributeError(
                f"DTO field {name!r} has not been set"
            )

    def __setattr__(self, name: str, value: object) -> None:
        check_name(type(self), name, get_definition(type(self)))
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        check_name(type(self), name, get_definition(type(self)))
        try:
            del vars(self)[name]
        except KeyError:
            raise FastSproutAttributeError(name) from None

    def __repr__(self) -> str:
        definition = get_definition(type(self))
        body = ", ".join(
            f"{key}={value!r}"
            for key, value in self.__dict__.items()
            if key in definition.allowed
        )
        return f"{type(self).__name__}({body})"

    @classmethod
    def model_validate(cls, *args: object, **kwargs: object) -> Never:
        raise FastSproutTypeError(VALIDATION_ERROR)

    @classmethod
    def model_validate_json(cls, *args: object, **kwargs: object) -> Never:
        raise FastSproutTypeError(VALIDATION_ERROR)

    @classmethod
    def model_validate_strings(cls, *args: object, **kwargs: object) -> Never:
        raise FastSproutTypeError(VALIDATION_ERROR)

    @classmethod
    def model_construct(cls, *args: object, **kwargs: object) -> Never:
        raise FastSproutTypeError("DTOs use their constructor")


class ReadDTO(DTO):
    """Use first in the bases of a read DTO, followed by the source entity."""

    __fastsprout_operations__: ClassVar[frozenset[str]] = frozenset({"read"})

    @property
    def fastsprout_visibility(self) -> Literal["read"]:
        return "read"


class WriteDTO(DTO):
    """Use first in the bases of a write DTO, followed by the source entity."""

    __fastsprout_operations__: ClassVar[frozenset[str]] = frozenset({"write"})

    @property
    def fastsprout_visibility(self) -> Literal["write"]:
        return "write"


class ReadWriteDTO(DTO):
    """Union of read and write fields; internal fields are still forbidden."""

    __fastsprout_operations__: ClassVar[frozenset[str]] = frozenset(
        {"read", "write"}
    )

    @property
    def fastsprout_visibility(self) -> Literal["read_write"]:
        return "read_write"


def is_dto_base(base: type) -> bool:
    """Model metaclasses must not validate or map DTO subclasses."""
    return issubclass(base, DTO)


def get_definition(cls: type[DTO]) -> DTODefinition:
    definition = vars(cls).get("__fastsprout_definition__")
    if not isinstance(definition, DTODefinition):
        raise FastSproutTypeError(
            "Use a DTO class derived from a visibility base and an entity"
        )
    return definition


def check_name(cls: type[DTO], name: str, definition: DTODefinition) -> None:
    if name in cls.__fastsprout_forbidden__:
        raise FastSproutAttributeError(
            f"Field {name!r} not accessible in DTO "
            f"(operations: {sorted(cls.__fastsprout_operations__)})"
        )
    if name not in definition.allowed:
        raise FastSproutAttributeError(f"Unknown DTO field {name!r}")


def inherit_definition(cls: type[DTO]) -> bool:
    if len(cls.__bases__) != 1:
        return False
    parent = cls.__bases__[0]
    if not is_dto_base(parent) or "__fastsprout_definition__" not in vars(
        parent
    ):
        return False
    # Descriptors check the actual owner's own metadata on class access.
    # Install it at every inheritance level, keeping the original contract.
    cls.__fastsprout_source__ = parent.__fastsprout_source__
    cls.__fastsprout_operations__ = parent.__fastsprout_operations__
    cls.__fastsprout_forbidden__ = parent.__fastsprout_forbidden__
    cls.__fastsprout_definition__ = get_definition(parent)
    return True


def derivation_bases(cls: type[DTO]) -> tuple[type[DTO], type]:
    if len(cls.__bases__) != 2 or not is_dto_base(cls.__bases__[0]):
        raise FastSproutTypeError("Declare class Name(VisibilityDTO, Entity)")
    mode, source = cls.__bases__
    if DTO not in mode.__bases__ or is_dto_base(source):
        raise FastSproutTypeError(
            "Derive each DTO directly from a visibility base and its entity"
        )
    return mode, source


def dto[C: DTO](cls: type[C]) -> type[C]:
    """Prepare a visibility-restricted DTO without copying fields.

    DTO classes prepare automatically; explicit ``@dto`` remains supported.
    Subclasses inherit fields, defaults, and visibility. Constructors check
    required, unknown, and forbidden names without validating values.

    Usage::

        class UserRead(ReadDTO, User): ...
        class SpecializedRead(UserRead): ...

    """
    if inherit_definition(cls):
        return cls
    mode, source = derivation_bases(cls)
    descriptors = {
        name: value
        for base in reversed(source.__mro__)
        for name, value in vars(base).items()
        if isinstance(value, Field)
    }
    relationship_descriptors = {
        name: kind.descriptor(name)
        for base in reversed(source.__mro__)
        for name, kind in vars(base)
        .get("__fastsprout_descriptors__", {})
        .items()
        if name not in descriptors
    }
    descriptors.update(relationship_descriptors)
    operations = mode.__fastsprout_operations__
    allowed = frozenset(
        name
        for name, field in descriptors.items()
        if field.__fastsprout_ops__ & operations
    )
    definition = collect_definition(source, allowed, descriptors)
    cls.__fastsprout_source__ = source
    cls.__fastsprout_forbidden__ = frozenset(descriptors.keys() - allowed)
    cls.__fastsprout_definition__ = definition
    for name, descriptor in relationship_descriptors.items():
        setattr(cls, name, descriptor)
    return cls
