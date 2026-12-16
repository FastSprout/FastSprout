# 2. CRUD with Join

<!-- example-source: examples/interfaces/rest/06_crud/02_crud_join.py -->

Declare `author` with `Relationship()` on `BookEntity`. It creates the SQL
foreign key, which the example exposes as `author_id`. The CRUD decorator
takes `Join(BookEntity.author_id, AuthorEntity, name="author")` for GET,
POST, PUT, and PATCH responses. POST and PUT accept `author_id`, while the
configured PATCH schema accepts a new title. Responses show the ID as
`author.id`. Missing related rows return `null`.

[Install the CRUD example dependencies](../../../../../guide/rest.md#crud-examples)
and [run the example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/06_crud/02_crud_join.py"
```

## Result

```text
Dune by Frank Herbert
```
