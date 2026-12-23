# 5. Multiple Modules

<!-- example-source: examples/interfaces/rest/09_application/05_multiple_modules.py -->

Serve two modules through one REST interface.

Each module keeps its own settings while Boot starts both for the same app.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/09_application/05_multiple_modules.py"
```

## Result

```text
{'quantity': 20}
{'count': 5}
```
