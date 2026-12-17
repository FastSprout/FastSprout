# 1. Errors And Dependencies

<!-- example-source: examples/interfaces/rest/05_dependencies/01_errors_and_dependencies.py -->

Document errors raised by a FastAPI dependency and a REST action.

A required header validates the request. OpenAPI includes the 403 and 404
responses inferred from the dependency and action, without a responses map.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/05_dependencies/01_errors_and_dependencies.py"
```

## Result

```text
403 404
OpenAPI responses: ['200', '403', '404', '422', '500']
```
