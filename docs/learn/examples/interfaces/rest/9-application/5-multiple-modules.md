# 5. Multiple Modules

<!-- example-source: examples/interfaces/rest/09_application/05_multiple_modules.py -->

Serve two modules through one REST interface.

Each module keeps its own settings. The catalog serves `/api/catalog/v0/stock`
and orders serves `/api/orders/v0/pending`.

[Run this example](../../../../../guide/rest.md#run-an-example).

Save these three files in the same directory.

### `catalog.py`

```{.python}
--8<-- "examples/interfaces/rest/09_application/catalog.py"
```

### `orders.py`

```{.python}
--8<-- "examples/interfaces/rest/09_application/orders.py"
```

### `05_multiple_modules.py`

```{.python}
--8<-- "examples/interfaces/rest/09_application/05_multiple_modules.py"
```

## Result

```text
{'quantity': 20}
{'count': 5}
```
