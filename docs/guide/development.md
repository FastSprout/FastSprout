# Development rules

Install the development extra and load its Pylint plugin:

```bash
pip install 'fastsprout[dev]'
```

```toml
[tool.pylint.main]
load-plugins = ["fastsprout.dev.rules"]
```

Generated modules enable these rules in their Pylint configuration. If your
project disables Pylint messages by default, enable the rule names explicitly.

| Declaration | File | Rule |
|---|---|---|
| Constants, including `Final` | `consts.py`, `*_consts.py` | `constant-file` |
| Type variables and aliases | `types.py`, `*_type.py` | `type-file` |
| Schemas | `schemas.py`, `*_schemas.py` | `schema-file` |
| Entities | `entities.py`, `*_entities.py` | `entity-file` |
| Services | `service.py`, `services.py`, or prefixed equivalents | `service-file` |

The type rule detects explicit aliases, type variables, and implicit aliases
whose names start with a capital letter. It does not interpret a lowercase
setting such as `page_schema = MyPage` as a type alias.

`related-file-prefix` reports three or more files sharing a prefix, including
test files. For example, put `orders_schemas.py`, `orders_entities.py`, and
`orders_service.py` in an `orders/` package as `schemas.py`, `entities.py`,
and `service.py`.

Generated modules run BasedPyright's public API completeness check and require
100% test coverage. Run the same checks locally with your package name:

```bash
basedpyright --verifytypes my_package --ignoreexternal
pytest
```

Coverage describes the last test run. A type checker can report missing types
in the editor without running the tests.
