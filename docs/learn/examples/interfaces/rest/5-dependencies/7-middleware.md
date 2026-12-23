# 7. Middleware

<!-- example-source: examples/interfaces/rest/05_dependencies/07_middleware.py -->

Observe an action result before its dependency closes.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/05_dependencies/07_middleware.py"
```

## Result

```text
Audit started
Result: amount=12
Audit closed
{'amount': 12}
```
