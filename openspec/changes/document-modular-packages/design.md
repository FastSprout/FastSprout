## Context

The existing A/B examples contain separately installable modules and a Boot adapter. Their READMEs describe parts of the workflow, but the main documentation does not connect the concepts.

## Goals / Non-Goals

- Show the current Python API through real, consistent examples, from a public facade to an installed modular monolith.
- Explain package resolution, public typing, module settings and lifecycle without requiring a second dependency registry.
- Distinguish an installed-package dependency graph from a graph of actual facade calls.
- Do not implement graph generation, adapters or microservice deployment in this change.

## Decisions

Use the existing A/B packages as the source of truth for snippets and installation, including their declared runtime extras and metadata entry points. Explain the version constraints and facade/implementation entry points alongside the relevant `pyproject.toml` snippets. Show the consumer importing exposed contracts, types and errors from the provider facade, including for typing.

Show a complete example of settings, declaration, action binding and Boot adapter composition, with links to runnable source. Explain that pip resolves and installs distributions while Boot discovers installed module declarations and manages their lifecycle. Cover configuration ownership and request context across concurrent and cross-module calls at the level needed to use the API.

Use two readable static diagrams for declared package dependencies and runtime calls. Installation alone does not prove a facade is used. Describe optional graph generation as planned until it exists and do not invent commands. Describe microservice extraction as a goal before 1.0, not a supported deployment mode.

## Risks / Trade-offs

Snippets can drift from implementation. Verify them against the checked-in examples and run the relevant examples and documentation build.
