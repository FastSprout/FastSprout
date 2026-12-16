# 1. CRUD

<!-- example-source: examples/interfaces/rest/06_crud/01_crud.py -->

`@rest.datas(BookEntity)` exposes the entity's enabled DataS operations. The example
creates, reads, updates, and deletes a book through those generated routes.

[Install the CRUD example dependencies](../../../../../guide/rest.md#crud-examples)
and [run the example](../../../../../guide/rest.md#run-an-example).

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
