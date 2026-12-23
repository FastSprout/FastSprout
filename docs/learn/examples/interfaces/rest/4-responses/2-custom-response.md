# 2. Custom Response

<!-- example-source: examples/interfaces/rest/04_responses/02_custom_response.py -->

Return a custom FastAPI response from a versioned REST action.

Set `response_class` to document the media type. The returned response owns
the body and headers, and FastSprout still runs the action in its module.
FastAPI validates the request ID before the action copies it to the response.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/04_responses/02_custom_response.py"
```

## Result

```text
text/csv; charset=utf-8
attachment; filename="inventory.csv"
00000000-0000-4000-8000-000000000001
item,quantity
Notebook,12
```
