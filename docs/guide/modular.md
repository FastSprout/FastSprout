# Modular packages

Build a monolith from Python packages that have their own versions and
settings. Service A calculates prices. Service B calls A through its facade,
then checks the result against B's budget policy. Boot runs both in one process.

## A public facade

Service A declares its pricing group on the facade. `Pricingable` describes
the operations callers can use without naming the implementation.

```{.python}
--8<-- "examples/modular/module_service_a/src/service_a/facade/__init__.py"
```

Import the facade and its public types from `service_a.facade`, including in
type annotations. That file lists its exports in `__all__`. Use
`help(ServiceAFacade)` to inspect the facade.

A structural facade can expose a function action as a class field, or store it
in an annotated, writable instance field. It can also expose a service or class
action stored on its instance. If a property returns a shared function action,
inherit from `Facade` so calls use the module's settings and lifecycle. The
linter reports this structural property when it can identify the action.

## Bind the implementation

The module's `configure` callback binds `Pricingable` to the `PricingService`
action group. Importing the declaration does not start the module.

```{.python}
--8<-- "examples/modular/module_service_a/src/service_a/module.py"
```

`PricingService.calculate` receives `ServiceASettings` through `Depends()`.
The action calls `calculate_total`, which raises the public `InvalidQuantity`
error when the quantity is outside the configured range:

```{.python}
--8<-- "examples/modular/module_service_a/src/service_a/actions/pricing_service.py"
```

The module declares its settings class and loads it from the environment at
each activation. Its `SERVICE_A_` prefix keeps these values separate from
Service B's settings:

```{.python}
--8<-- "examples/modular/module_service_a/src/service_a/settings/main.py"
```

To set values explicitly in a test, pass an instance to
`Module(ServiceAFacade, settings, configure=configure)`.

## Package metadata

Service A's `pyproject.toml` names its distribution, its FastSprout dependency,
and the extra for implementation dependencies:

```toml
--8<-- "examples/modular/module_service_a/pyproject.toml:package"
```

It also registers two entry points for Boot:

```toml
--8<-- "examples/modular/module_service_a/pyproject.toml:entry-points"
```

Both entry-point groups use the name `service_a`. Boot uses that match to find
the local module declaration for the public facade. Packages can put
implementation-only dependencies in a `runtime` extra. A's is empty.

Service B lists A as a regular package dependency:

```toml
--8<-- "examples/modular/module_service_b/pyproject.toml:package"
```

The `>=0.1.0,<1` constraint tells pip which A versions B accepts. B also
registers its own facade and implementation:

```toml
--8<-- "examples/modular/module_service_b/pyproject.toml:entry-points"
```

Pip resolves compatible versions and installs the packages. Once A is
installed, B can import its public types. At runtime, Boot reads the installed
requirements and entry points to find and start the modules the adapter needs.

```mermaid
graph LR
    B[Service B distribution] -->|declares dependency| A[Service A distribution]
    A -->|requires| FS[FastSprout]
    B -->|requires| FS
```

The example packages use local `uv` sources for development. Install published
packages from your package index. Include a provider's `runtime` extra if it
lists dependencies the implementation needs.

## Give a module its own command

To generate a package with its own command, use `--standalone`. The
generator adds a pricing action, the `standalone` extra and a console script
named after the distribution. Without the flag, the package has no local
Boot or command.

```bash
fastsprout boot new inventory --standalone
cd inventory
uv run --locked --extra standalone inventory calculate-price --quantity 3
```

Keep the module declaration in `module.py`. Add an optional `boot.py` next
to it when the package should run on its own. Both example packages use
the same file, with a relative import of their own module.

```{.python}
--8<-- "examples/modular/module_service_b/src/service_b/boot.py"
```

The `[project.scripts]` entry in each package points to `boot.launch`.
With the example wheels and their `standalone` extras installed, run either
command from any directory.

```bash
service-a pricing --quantity 3
service-b prepare-quote --quantity 3 --budget 100
```

With the default unit price, both commands return a total of 37.50. B
loads A through its package requirement. A runs in B's process and its
commands stay private. Run either command without arguments in an interactive
terminal to open its TUI.

A monolith imports the module declarations directly. Loading a module never
starts its console or imports its optional `boot.py`. The enclosing
application chooses which interfaces to run.

## Consume another module

B requests `ServiceAFacade` through `Depends()`. It sends a `PriceRequestSchema`
to A and checks the returned price using B's own settings.

```{.python}
--8<-- "examples/modular/module_service_b/src/service_b/actions/prepare_quote.py"
```

```mermaid
graph LR
    Adapter --> B[Service B facade]
    B --> Quote[prepare_quote]
    Quote --> A[Service A facade]
    A --> Pricing[pricing.calculate]
```

The first diagram shows package requirements. This one shows runtime calls.
Installing a package does not by itself mean its facade is called. Both diagrams
are hand-written. `fastsprout boot graph` can generate declared dependencies
and observed source imports; it does not trace runtime calls.

## Run the monolith

The adapter imports B's facade for its type and B's module declaration for
startup. It includes B with `adapter.include(module)`. Boot discovers A,
starts it before B, then runs the adapter. The adapter gets B from
`host.get(ServiceBFacade)`. Boot closes module resources after the adapters
finish.

```{.python}
--8<-- "examples/boot/local.py"
```

[Run the example](../learn/examples/modular/index.md) with its bundled wheels.

## Settings, context and lifetime

Each module owns its settings. The declarations in this example pass settings
classes to `Module`, so each activation reads and validates fresh values. For
example, from the extracted bundle:

```bash
SERVICE_A_UNIT_PRICE=7.25 SERVICE_B_MAX_TOTAL=30 python local.py
```

A uses its unit price to calculate the total, while B uses its own limit to
accept or reject the quote. A test can instead pass an existing settings
instance when declaring a module; Boot does not need a separate settings map.

A service can receive a nested action group with `Depends()`. Calls to the
nested group use its module's settings, including when called directly from
Python. See the [runnable example](../learn/examples/modular/index.md#call-a-nested-service).

A module can opt in to a dotenv file in its own settings:

```python
from typing import ClassVar

from fastsprout.modular import BaseSettings, SettingsConfigDict


class CatalogSettings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CATALOG_", env_file=".env"
    )
    currency: str = "EUR"
```

`Module(Catalog, CatalogSettings)` reads the file at activation. Environment
variables take precedence over the file. Passing a settings instance uses that
instance instead of loading a new one.

To generate a shared configuration reference for this application, install the
optional documentation tools and run the command from the extracted bundle:

```bash
pip install 'fastsprout[boot,docs]'
fastsprout boot settings --application local:boot
```

The command writes `.env.example` and `docs/generated/configuration.md` from
the selected module settings and their installed dependencies. It replaces
those generated files on each run. Required fields have empty values; defaults
are taken from the settings classes, not the current environment or a passed
settings instance. Fields marked `exclude=True` are omitted, and `SecretStr`
values are masked. Default factories are described as computed at runtime and
are not executed. If two modules use the same environment variable, the command
reports both owners instead of writing ambiguous files.

Generate a reference for public facade exports and declared namespace actions:

```bash
fastsprout boot docs --application local:boot
```

This writes `docs/generated/api.md` with MkDocs directives for the selected
modules and their installed dependencies, and links a regenerated
`docs/generated/configuration.md`. It does not change `.env.example`. Add the
API page to a MkDocs site using the `mkdocstrings` plugin to render signatures.
Service references are included by default; pass `--no-services` to omit them.
Service types declared on a public facade are included even when they are not
listed separately in the module's `__all__`.
Public service fields and typed properties are followed through nested groups,
including inherited fields. Referenced schemas remain documented when service
references are disabled; private fields are omitted.
Schemas used by public facade and service fields or typed properties are
included without evaluating those properties.
Concrete schema arguments in generic service bases are also included, such as
the entity in `DataS[BookEntity]`, including through inheritance.
Schemas configured through `DataS.options()` are included as well.
Interface actions declared alongside a facade are included without adding them
to the facade. When several modules share a namespace, actions that cannot be
assigned to one module are omitted.
Schemas and enums used by those services and namespace actions, including nested
schema fields, are documented too.
The API page also lists declared dependencies between facade modules; it does
not infer imports made by namespace modules.
It lists each selected interface and the modules explicitly included in it;
internal dependencies are not listed as exposed by that interface.
Regenerating replaces generated pages and leaves authored documentation untouched.

If an installed module wheel includes `docs/`, the command copies its guides
and assets into `docs/generated/modules/` and links its index from the API
reference. It removes its own copied files when the module is removed, while
preserving other files. A conflicting file stops generation instead of being
overwritten.

The command also creates `.agents/skills/fastsprout-project/SKILL.md` if it does
not already exist. The skill directs coding agents to the current generated
references and project guides, so it does not need a hand-maintained module
list. An existing skill file is preserved.

When a module is created with `fastsprout boot new --docs`, its wheel includes
the module's `docs/` directory, including authored guides and assets.

To inspect declared dependencies and observed imports without starting the
application, write a Graphviz DOT graph:

```bash
fastsprout boot graph --application local:boot > modules.dot
```

Solid arrows show declared module requirements. Dashed arrows show observed
imports, from the importing Python module to the imported module, with line
numbers in the importer. Imports outside the selected
packages appear as top-level external nodes. Names absent from the inspection
environment are marked `not found`; this alone does not mean a dependency is
missing, since imports can be optional or used only for typing. Unselected names
matching Python standard-library modules are omitted.
A missing installed distribution required by a selected module stops graph
generation and is reported by name.
A declared dependency between modules with distinct, available source roots is labeled
`observed source import` or `no source import observed`. These labels compare
direct static imports across whole source roots; they do not prove that a
dependency is used or unused at runtime. Shared or unavailable roots leave the
declared arrow unlabelled. A distribution without readable file records also
leaves the arrow unlabelled because its source ownership is unknown.
An orange dashed arrow between selected distributions means a source import
was observed but no active direct module dependency was declared. Check the
source-level arrow and its line number: an import may be optional, used only
for typing, or belong to another distribution sharing a source root. The graph
does not make this determination when selected modules share a root or a root
is unavailable.
Deduced self-references are omitted because they can refer to package members.
Dotted arrows connect module declarations to their source package. If the
observed imports contain cycles, the graph groups all participating modules
into cyclic regions and shows one example path per region in the direction of
the imports. It does not enumerate every possible cycle path.
Declared dependency cycles are shown separately in the graph; Boot still
rejects them before starting modules.
For example, the bundled modules include an observed import from
`service_b.actions.prepare_quote` to `service_a.facade`.

Source analysis starts from each selected facade and contract entry point.
For installed distributions with readable file records, it also includes
other top-level Python sources owned by those distributions. Grimp analyzes
whole top-level packages, including other modules in those packages;
standalone Python files are parsed without executing them. For standalone files,
the graph records absolute imports and does not resolve relative or dynamic
imports. A `from package import name` can refer to an attribute; when a matching
selected module exists, the graph shows that module as the inferred target.
Bytecode-only packages and packages loaded from ZIP archives are marked
as unavailable. For selected distributions with readable file records and
facade entry points, imports from another distribution outside its facade are
marked as possible facade violations. Named imports absent from a facade's
plain `__all__` are also flagged when the importing file has an unambiguous
record. Wildcard imports, dynamic attribute access, and unknown exports are
not checked. This check is incomplete: missing or
shared ownership, editable installations, and collapsed external packages may
leave imports unchecked. A statically inferred import may also refer to an
attribute; use the module boundary linter to investigate reported imports.
The graph does not resolve dynamic calls. It works without the documentation extra.
To render the DOT file as
an image, install Graphviz and run `dot -Tsvg modules.dot -o modules.svg`.

Add `--graph` to `fastsprout boot docs` to include declared dependencies as a
Mermaid diagram in the generated API page. A MkDocs Material site can render it
with this `mkdocs.yml` configuration. The built-in privacy plugin includes the
Mermaid script in the published site, so readers do not fetch it from a CDN:

```yaml
plugins:
  - search
  - privacy
  - mkdocstrings
markdown_extensions:
  - pymdownx.superfences:
      custom_fences:
        - name: mermaid
          class: mermaid
          format: !!python/name:pymdownx.superfences.fence_code_format
```

Boot starts dependencies before their consumers and closes their resources after
the adapters finish. In this example, calling a saved `prepare_quote` handle
after shutdown raises a FastSprout error. A new run creates new settings when
the declaration contains a settings class.
After shutdown, a facade property can still return metadata. Resolving an
ambient dependency while reading it raises an error instead of using another
module's settings. A property that returns a coroutine from an unbound action
does not retain the module context when the coroutine is awaited. Expose a
service method for that action instead.

The example's `InvocationID` is a `Context` value. B's `prepare_quote` and
A's `pricing.calculate` receive the same value during a call, while concurrent
calls retain their own values. A child action closes a resource it opens in the
same task before returning. If it reuses an active parent resource, the parent
still owns cleanup. This describes local calls in one process; context transport
between processes is not yet available.

See the [Boot API](../api/boot.md) for the runtime interfaces. FastSprout
currently runs these modules in one process. It does not deploy them as
microservices.
