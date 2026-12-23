---
name: fastsprout-project
description: Use the current module contracts and project documentation when working on this FastSprout application.
---

# FastSprout project knowledge

Read the relevant project guides in `docs/` and the generated references in
`docs/generated/` before changing code. The API reference lists the selected
modules, public facades, actions, and services; the configuration reference
describes their settings. Use any generated dependency graphs when present.

Run `fastsprout boot graph` with the project's configured application and mode
to inspect declared module dependencies and observed source imports. Solid
arrows show declared dependencies; dashed arrows show static imports with line
numbers. An import can be optional or used only for typing, and the graph does
not resolve dynamic calls. Check the source before drawing conclusions.

For signatures and types, build the project's MkDocs site and read the rendered
API reference, or inspect the installed public facade types. Read relevant
authored module guides when available. Depend on public facades rather than
another module's implementation.

If the generated references are stale, run `fastsprout boot docs` with the
project's Boot application and mode. It refreshes the API and configuration
references without changing `.env.example`. Run `fastsprout boot settings` when
the environment example also needs regeneration; it replaces that file.
Discover current modules from the generated references. Do not fetch a source
repository to use the published docs.
