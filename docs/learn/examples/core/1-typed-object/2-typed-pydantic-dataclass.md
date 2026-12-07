# 2. Typed Pydantic Dataclass

<!-- example-source: examples/core/01_typed_object/02_typed_pyd_dataclass.py -->

Declare typed fields on a dataclass with Pydantic validation.

Use Field[T] and validate with Pydantic without inheriting from BaseModel.

## Source

```{.python}
--8<-- "examples/core/01_typed_object/02_typed_pyd_dataclass.py"
```

## Result

```text
User(field_int=1, field_str='alice')
Validation rejected bad payload: ('field_int',)
```
