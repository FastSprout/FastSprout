# 3. Service Dependency

<!-- example-source: examples/interfaces/rest/05_dependencies/03_service_dependency.py -->

Inject the return value of `current_rate` into a REST service action with `Depends(current_rate)`.

For `@rest.datas(..., dependencies=...)`, see the [DataS dependency example](../6-crud/3-custom-crud.md).

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/05_dependencies/03_service_dependency.py"
```

## Result

```text
{'amount': 24}
```
