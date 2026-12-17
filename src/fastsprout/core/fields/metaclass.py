from collections.abc import Callable, Mapping
from numbers import Number
from types import UnionType
from typing import (
    TYPE_CHECKING,
    Annotated,
    Protocol,
    Self,
    cast,
    dataclass_transform,
    get_args,
    get_origin,
)

from pydantic import Field as PydField
from pydantic._internal._model_construction import ModelMetaclass

from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.types.undefined import Undefined

from .field import Field, check_field_visibility, model_building_context_var
from .visibility import DTOVisibility

__all__ = [
    "FieldDescriptorable",
    "TypedModelMeta",
    "collect_field_descriptors",
    "collect_field_names",
    "convert_field_specifiers",
    "install_descriptors",
    "is_field_annotation",
    "read_annotations",
    "unwrap_field_annotations",
]


class FieldDescriptorable(Protocol):
    """Field construction and binding, independent of the field's value type."""

    @classmethod
    def descriptor(cls, name: str) -> Self: ...

    def __set_name__(self, owner: type, name: str) -> None: ...


def read_annotations(namespace: dict[str, object]) -> dict[str, object]:
    """Read class annotations from a metaclass `namespace` dict.

    On Python 3.12-3.13 they live under ``__annotations__``.
    On Python 3.14+ (PEP 749) they may only be available via
    ``__annotate_func__`` / ``__annotate__`` (lazy evaluation).
    """
    anns = cast(dict[str, object] | None, namespace.get("__annotations__"))
    if anns:
        return anns
    ann_fn = namespace.get("__annotate_func__") or namespace.get("__annotate__")
    if callable(ann_fn):
        try:
            return cast(
                dict[str, object], ann_fn(1) or {}
            )  # 1 == annotationlib.Format.VALUE
        except Exception:
            pass
    return anns if anns is not None else {}


def resolve_origin(ann: object) -> type[FieldDescriptorable] | None:
    """Resolve annotation to the underlying Field subclass (or None)."""
    origin = getattr(ann, "__origin__", None)
    if origin is None:
        return None
    if isinstance(origin, type) and issubclass(origin, Field):
        return origin
    value = getattr(origin, "__value__", None)
    if value is not None:
        inner_origin = getattr(value, "__origin__", None)
        if isinstance(inner_origin, type) and issubclass(inner_origin, Field):
            return inner_origin
    return None


def is_field_annotation(ann: object) -> bool:
    """Check if annotation is `Field[T]` or any Field subclass."""
    return resolve_origin(ann) is not None


def collect_field_names(annotations: dict[str, object]) -> list[str]:
    """Return names of attributes annotated as a Field (any subclass)."""
    return [
        name for name, ann in annotations.items() if is_field_annotation(ann)
    ]


def collect_field_descriptors(
    annotations: dict[str, object],
) -> dict[str, type[FieldDescriptorable]]:
    """Map field name -> exact Field subclass extracted from annotation."""
    out: dict[str, type[FieldDescriptorable]] = {}
    for name, ann in annotations.items():
        cls = resolve_origin(ann)
        if cls is not None:
            out[name] = cls
    return out


def validate_numeric_type(name: str, annotation: object) -> None:  # noqa: C901
    origin = get_origin(annotation)
    if origin is Annotated:
        validate_numeric_type(name, get_args(annotation)[0])
    elif origin is UnionType:
        for item in get_args(annotation):
            if item is not type(None):
                validate_numeric_type(name, item)
    elif isinstance(annotation, type) and not issubclass(annotation, Number):
        raise FastSproutTypeError(
            f"Numeric constraints are invalid for {name}: {annotation.__name__}"
        )


def pydantic_field[T, Owner, Orm](
    name: str, annotation: object, value: Field[T, Owner, Orm]
) -> object:
    if value.constraints.keys() & {"gt", "ge", "lt", "le"}:
        validate_numeric_type(name, annotation)
    if value.default_factory is not None:
        return PydField(
            default_factory=value.default_factory, **value.constraints
        )
    if value.default is not Undefined:
        return PydField(default=value.default, **value.constraints)
    return PydField(**value.constraints)


def convert_field_specifiers(
    namespace: dict[str, object], field_names: list[str]
) -> None:
    """Convert FastSprout field specifiers to Pydantic field metadata."""
    annotations = cast(dict[str, object], namespace.get("__annotations__", {}))
    for name in annotations:
        value = namespace.get(name)
        if not isinstance(value, Field):
            continue
        namespace[name] = pydantic_field(name, annotations[name], value)


def unwrap_field_annotations(
    annotations: dict[str, object],
    namespace: dict[str, object] | None = None,
) -> list[str]:
    """Rewrite Field[T, ...] -> T in annotations in-place.

    Returns names of fields that were unwrapped.
    """
    field_names: list[str] = []
    rewritten: dict[str, object] = {}
    for name, ann in annotations.items():
        if is_field_annotation(ann):
            field_names.append(name)
            args = getattr(ann, "__args__", ())
            rewritten[name] = args[0] if args else ann
        else:
            rewritten[name] = ann
    annotations.clear()
    annotations.update(rewritten)
    if namespace is not None:
        namespace["__annotations__"] = annotations
    return field_names


def install_descriptors(
    cls: type,
    field_descriptors: Mapping[str, type[FieldDescriptorable]] | list[str],
) -> None:
    """Install Field descriptors of the EXACT declared subclass.

    Accepts either dict[name -> Field subclass] (preserves brick semantics)
    or list[name] (legacy - uses plain Field).

    Idempotent: skips names already holding a Field of the correct subclass.
    """
    if isinstance(field_descriptors, list):
        field_descriptors = {n: Field for n in field_descriptors}

    for name, brick_cls in field_descriptors.items():
        existing = cls.__dict__.get(name)
        if isinstance(existing, brick_cls):
            continue
        descriptor = brick_cls.descriptor(name)
        descriptor.__set_name__(cls, name)
        setattr(cls, name, descriptor)


@dataclass_transform(kw_only_default=True, field_specifiers=(Field,))
class TypedModelMeta(ModelMetaclass):
    """Unwrap Field[T] -> T before Pydantic builds the model;
    install concrete Field subclass after.
    """

    if not TYPE_CHECKING:

        def __getattr__(cls, name: str) -> object:  # noqa: N805, RUF100
            check_field_visibility(cls, name)
            return super().__getattr__(name)

    def __new__(
        mcs,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, object],
        **kwargs: object,
    ) -> type:
        if any(issubclass(base, DTOVisibility) for base in bases):
            return type.__new__(
                mcs, name, bases, namespace, init=kwargs.get("init", False)
            )
        annotations = read_annotations(namespace)
        numeric_fields = [
            field_name
            for field_name in annotations
            if isinstance(field := namespace.get(field_name), Field)
            and field.constraints.keys() & {"gt", "ge", "lt", "le"}
        ]
        field_descriptors = collect_field_descriptors(annotations)
        field_names = unwrap_field_annotations(annotations, namespace)
        convert_field_specifiers(namespace, field_names)
        token = model_building_context_var.set(True)
        try:
            build_model = cast(Callable[..., type], super().__new__)
            cls = build_model(mcs, name, bases, namespace, **kwargs)
        finally:
            model_building_context_var.reset(token)
        for field_name in numeric_fields:
            validate_numeric_type(
                field_name, cls.model_fields[field_name].annotation
            )
        install_descriptors(cls, field_descriptors)
        return cls
