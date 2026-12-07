# Service B rules

This is an independently packaged module in the modular example. Read nested
`AGENTS.md` files before editing their directories. Write documentation and
docstrings in English.

## Architecture

- Focus the current implementation on a working modular monolith. Distribution
  across processes is required before FastSprout 1.0.0.
- Keep the complete module code independent of deployment location. Framework
  bootstrap owns activation, lifecycle and local/remote bindings.
- Other modules use explicit public facade exports, including typing imports.
- Reuse FastSprout `Service`, actions, `Depends` and `Context`. Service methods
  are already actions; avoid forwarding wrappers and parallel runtime machinery.
- Keep settings and invocation context isolated between modules and calls.
- Keep the layout shallow. Add files or subpackages for concrete responsibilities.
- Preserve a lightweight base facade and declare implementation dependencies in
  the `runtime` extra. Use standard package constraints and tooling.

`service_b.module:module` declares the facade and native injector bindings
without constructing settings or services. Boot discovers A from B's installed
package requirements. `actions/prepare_quote.py` uses the public facade of A
and declares the dependencies it needs. Keep timeout middleware integration and
remote bindings in their tracked OpenSpec increments.

## Validation

Run commands from this project directory. Check imports with `uv run lint-imports`.
For Python changes, run the relevant tests and `uv run basedpyright src`; report
failures caused by incomplete source rather than suppressing them. For docs
changes, run `uv run --group docs mkdocs build --strict`.

Use the standard Git hooks configured by Boot. Keep docs and settings exports
opt-in. Never load real configuration or activate services during a docs build.
