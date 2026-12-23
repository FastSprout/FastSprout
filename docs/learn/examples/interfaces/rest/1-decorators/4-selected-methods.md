# 4. Selected Methods

<!-- example-source: examples/interfaces/rest/01_decorators/04_selected_methods.py -->

Expose selected service methods while keeping other actions local.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/01_decorators/04_selected_methods.py"
```

## Result

```text
{'amount': 24}
Internal endpoint: 404
Internal action: 99
```
