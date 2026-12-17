# 2. Request Check

<!-- example-source: examples/interfaces/rest/05_dependencies/02_request_check.py -->

Check a FastAPI request before calling a REST action.

Declare the dependency on the service to check each request.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/05_dependencies/02_request_check.py"
```

## Result

```text
400 {'detail': 'Missing X-Request-ID'}
200 {'names': ['Notebook', 'Pen']}
```
