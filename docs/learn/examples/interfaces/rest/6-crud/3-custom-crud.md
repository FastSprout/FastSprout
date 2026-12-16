# 3. Custom CRUD

<!-- example-source: examples/interfaces/rest/06_crud/03_custom_crud.py -->

The generated `PATCH /products/{id}` uses the price-only `patch_schema`.
`@rest.patch("/admin/products/price")` adds a custom action under the same
module prefix. It accepts `product_id` and `price` in the request body and
delegates to `self.patch(...)`. Both routes keep the stored product name.
The audit dependency in `@rest.datas(..., dependencies=(Depends(audit_price_change),))`
runs for both calls to `DataS.patch`.

[Install the CRUD example dependencies](../../../../../guide/rest.md#crud-examples)
and [run the example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/06_crud/03_custom_crud.py"
```

## Result

```text
Audit: patch
Notebook 15
Audit: patch
Notebook 18
```
