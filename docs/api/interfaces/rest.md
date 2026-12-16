# REST API

See the [REST guide](../../guide/rest.md) for routes, prefixes, and OpenAPI URLs.

::: fastsprout.interfaces.rest
    options:
      show_root_heading: false
      show_root_toc_entry: false
      inherited_members:
        - include
      members:
        - Rest
        - Serveable

## Decorators

Import `rest` from `fastsprout.interfaces.rest`.

::: fastsprout.interfaces.rest.declaration.RestDeclaration
    options:
      show_root_heading: false
      show_root_toc_entry: false
      members:
        - query
        - get
        - head
        - options
        - trace
        - post
        - put
        - patch
        - delete
        - websocket
