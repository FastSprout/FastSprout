# 2. Library

<!-- example-source: examples/interfaces/tui/02_views/02_library.py -->

Edit books in a temporary SQLite database using Vim keys.

Save as library.py. Run `python -c "import library; library.run()"`.
Press a to add a title, i to edit it and dd to request deletion.
Closing the app discards the database.

## Source

```{.python}
--8<-- "examples/interfaces/tui/02_views/02_library.py"
```

## Result

```text
Created: Dune
```
