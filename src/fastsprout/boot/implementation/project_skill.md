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
to inspect declared module dependencies. Its arrows do not establish which
imports or calls are actually used; inspect the code for those relationships.

For signatures and types, build the project's MkDocs site and read the rendered
API reference, or inspect the installed public facade types. Read relevant
authored module guides when available. Depend on public facades rather than
another module's implementation.

If the generated references are stale, use the project's Boot application and
mode to run `fastsprout boot docs` and `fastsprout boot settings`. Discover the
current modules from the regenerated references instead of maintaining a list
in this skill. Do not fetch a source repository to use the published docs.
