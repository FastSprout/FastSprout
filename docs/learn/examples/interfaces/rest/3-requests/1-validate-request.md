# 1. Validate Request

<!-- example-source: examples/interfaces/rest/03_requests/01_validate_request.py -->

Validate a JSON request with a FastSprout schema and return a typed result.

Save this example as `quote_api.py` next to a `pyproject.toml` with a
`[project].version` in major version 0. Serve it with Gunicorn.

```bash
pip install 'fastsprout[rest,testing]'
gunicorn -k asgi --asgi-lifespan on quote_api:app
```

Swagger UI for `quote_api.py` is at `http://127.0.0.1:8000/api/quote-api/v0/docs`.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

````{.python}
--8<-- "examples/interfaces/rest/03_requests/01_validate_request.py"
````

## Result

```text
{'total': 36}
422
```
