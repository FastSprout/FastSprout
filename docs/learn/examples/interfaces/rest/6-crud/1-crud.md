# 1. CRUD

<!-- example-source: examples/interfaces/rest/06_crud/01_crud.py -->

Create, read, update, and delete a book over HTTP using the testing-data extra.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/06_crud/01_crud.py"
```

## Result

```text
Created: 201
Read: Dune
Updated: Dune Messiah
Deleted: 204
Read after delete: 404
```
