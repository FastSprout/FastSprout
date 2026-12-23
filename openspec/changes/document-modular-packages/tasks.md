## Documentation

- [x] Add a discoverable code-first Modular guide showing facade contracts, exposed types, errors, settings, action implementation and module declaration using the current API.
- [x] Explain the provider and consumer `pyproject.toml` files, version constraints, entry points and runtime extras, and why pip resolves installed packages while Boot discovers and starts modules.
- [x] Show the consuming module importing only the provider facade, including typing, and a complete runnable Boot adapter composing the independently installed A/B modules.
- [x] Explain module-owned configuration, lifecycle and context for concurrent and cross-module actions, with accurate limitations.
- [x] Add separate graphs for declared package dependencies and runtime facade calls. Identify automated graph generation and microservice deployment as future capabilities.
- [x] Link the guide from the main documentation and existing examples. Verify snippets and commands against the implementation, run relevant examples and build documentation strictly.
- [x] Publish a runnable example bundle built from the same source as the docs. Verify installation and execution without a checkout. Generate metadata badges without fetching repository source at runtime.
  In a clean Python 3.13 environment, the documented pip commands installed the bundled wheels and Boot/docs extras; the adapter and both documentation-generation commands ran successfully.
  The documentation built from commit `ffebed09` passed strict validation. Its bundled wheels installed in a clean Python 3.12 environment outside the checkout; `local.py` produced `37.50`, and the nested-service snippet extracted from the rendered page produced `21.75`.
- [x] Run the nested-service example from the rendered page using the bundled FastSprout wheel, even when PyPI does not yet contain that version's Modular extra.
- [x] Surface the runnable Modular and Boot example under Examples and expose both packages in Layers and API Reference.
- [x] Reduce the top navigation to Getting Started, Layers, Examples, API Reference and Project without changing existing URLs.
