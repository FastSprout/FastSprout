# 1. Typed Dataclass

<!-- example-source: examples/core/01_typed_object/01_typed_dataclass.py -->

Declare typed fields on a dataclass without runtime validation.

Use Field[T] as you would with BaseSchema. An instance holds the field value;
Point.x gives you a reference to the field.

## Source

```{.python}
--8<-- "examples/core/01_typed_object/01_typed_dataclass.py"
```

## Result

```text
Point(x=1, y=2, label='origin-ish')
<Point.x>
```
