# 8. Service Factory

<!-- example-source: examples/interfaces/rest/05_dependencies/08_service_factory.py -->

Create a nested service with a typed dependency factory.

The factory's return type lets FastSprout discover the nested routes.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/05_dependencies/08_service_factory.py"
```

## Result

```text
{'name': 'Notebook'}
```
