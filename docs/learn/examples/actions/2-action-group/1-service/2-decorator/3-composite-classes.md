# 3. Composite Classes

<!-- example-source: examples/actions/02_action_group/01_service/02_decorator/03_composite_classes.py -->

Combine a function action, a class action, and a bound service method.

The @action class uses those actions in its own methods.

## Source

```{.python}
--8<-- "examples/actions/02_action_group/01_service/02_decorator/03_composite_classes.py"
```

## Result

```text
content=b'FastSprout' signature='signed:10'
Verified: True
```
