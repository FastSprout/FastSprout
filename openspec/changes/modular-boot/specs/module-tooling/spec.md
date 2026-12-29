# Module tooling

## Purpose

Generate usable standalone module projects with compatible dependencies, ordinary development tooling, and optional documentation, without introducing another module runtime.

## ADDED Requirements

### Requirement: Project generation belongs to Boot
The module generator SHALL belong to the Boot layer and its Typer CLI, using the object name boot and layer command groups such as fastsprout boot and fastsprout modular. Runtime and public contract imports SHALL NOT require loading CLI or generation tooling.

#### Scenario: Import contracts without generator dependencies
- **WHEN** a consumer imports public Boot or module contracts in a runtime-only installation
- **THEN** CLI, template, documentation, and hook tooling are not imported or required by that import

### Requirement: Generation respects project choices and package metadata
Generation SHALL accept distribution/import names, destination, a compatible Python range, selected layers, module dependencies, and ordinary versus runtime-only dependencies. Supported extras and compatibility constraints SHALL come from package metadata rather than duplicated lists.

#### Scenario: Generate a module with dependencies and selected layers
- **WHEN** a user selects a supported Python range, module dependency, and action/data/event layers
- **THEN** generated requirements, extras, source structure, and CI agree with those choices
- **AND** invalid names, conflicting Python constraints, or incompatible explicit local sources produce actionable errors

#### Scenario: Validate an explicit local module source before generation
- **WHEN** a local dependency does not declare project metadata or its Python requirement excludes part of the selected project range
- **THEN** generation reports the incompatible source without creating the destination, including when lockfile generation is disabled

#### Scenario: Honor a patch-level Python requirement
- **WHEN** the selected Python range restricts the allowed patch versions
- **THEN** the generated local Python request and each CI matrix request satisfy that range as well as the selected minor version

#### Scenario: Select a Python version with a release suffix
- **WHEN** a Python version includes a prerelease, postrelease, development, or local suffix
- **THEN** generation preserves that exact version rather than forming an invalid wildcard requirement

### Requirement: Generated modules demonstrate the accepted API
The default output SHALL contain useful settings, a typed facade, a real capability implementation, tests, and import boundaries. It SHALL use the shared module declaration and ordinary Python files, with no deployment-mode branches, mandatory ModuleInfo/describe operation, empty layers, or parallel runtime.

#### Scenario: Inspect a generated module
- **WHEN** a user generates the default project
- **THEN** the typed pricing action calculates a total using module-owned settings and rejects quantities outside the configured limit
- **AND** a Core-only project exposes the same pricing rule through its facade namespace
- **AND** startup is not executed by importing the package or its declaration

#### Scenario: Generate code that follows FastSprout conventions
- **WHEN** a module is generated with Core, Actions, Data, SQL, or Events
- **THEN** its application code, tests, and documented examples use FastSprout's public imports for framework-provided types
- **AND** generated entity classes use the `Entity` suffix

### Requirement: Generated projects work independently
Generation SHALL produce a lockfile by default and a project installable from its declared dependencies. It SHALL preserve an existing destination rather than silently overwriting it. Published packages and templates SHALL be available from installed distributions without default Git downloads.

#### Scenario: Import a generated core module declaration
- **WHEN** a module generated without actions declares a package dependency
- **THEN** its Module declaration imports without loading the dependency facade
- **AND** standalone activation uses the declared facade without implicitly constructing settings

#### Scenario: Exercise a generated native action
- **WHEN** generation includes the Actions layer and a package dependency
- **THEN** the declaration configures the native action through its public callable protocol without importing that dependency
- **AND** the generated test supplies settings to the module and invokes the action through its active facade

#### Scenario: Generate using an installed framework wheel
- **WHEN** generation runs from an installed wheel in a clean directory with different valid package names
- **THEN** the project resolves, installs, executes its capability, and passes its declared checks
- **AND** it does not rely on the parent repository's environment or unavailable local paths
- **AND** projects using package indexes can sync their generated lockfiles after moving to another directory

### Requirement: Git and hooks are configured automatically
A standalone generated project SHALL initialize Git and install standard prek hooks by default. Generation inside an existing repository SHALL use that root without a nested .git directory or custom hook dispatcher. An explicit opt-out SHALL disable this setup.

#### Scenario: Hooks work without a manual installation command
- **WHEN** generation finishes with default Git setup and the user attempts to commit invalid Python
- **THEN** the installed hook rejects the commit without requiring prek install
- **AND** repeating setup in an existing repository does not create a second Git root

#### Scenario: Enable native workspace discovery in an existing Git repository
- **WHEN** generation runs in a Git repository without a root prek configuration
- **THEN** it adds an empty root configuration and the installed Git hook runs checks from the generated module's configuration
- **AND** an existing root configuration is left intact

### Requirement: Generated CI validates compatible projects without duplicate release tests
Generated projects SHALL provide GitLab CI and GitHub Actions for appropriate Python versions, lint/format, typing, import boundaries, tests, reports, and package builds. Workflows SHALL avoid duplicate push/MR/PR checks and repeated full tests on verified development-to-main merges or tags. Docs CI SHALL remain opt-in.

#### Scenario: Check facade boundaries outside the framework repository
- **WHEN** a generated project runs its hooks or CI checks with its development dependencies installed
- **THEN** it checks facade exports and action re-exports using the FastSprout wheel alongside its import-linter contracts
- **AND** it enables the development rules for names, imports, and test phases
- **AND** Pylint is not required in the module's runtime installation

#### Scenario: Check naming rules from an installed package
- **WHEN** a project installs `fastsprout[dev]` and loads the `fastsprout.dev.rules` Pylint plugin
- **THEN** the existing Schema, Entity, and Protocol naming diagnostics are available outside the FastSprout repository
- **AND** schema subclasses retain the naming requirement through intermediate base classes without applying it to entities, DTOs, events, or pages
- **AND** a runtime-only installation does not require Pylint

#### Scenario: Check service declarations with the development plugin
- **WHEN** a project loads `fastsprout.dev.rules` in Pylint
- **THEN** it reports the existing module, service, and REST diagnostics
- **AND** projects upgrading from 0.3 replace the removed `fastsprout.boot.lint` plugin paths with `fastsprout.dev.rules`

#### Scenario: Generate a package with its own optional Boot
- **WHEN** a developer runs `fastsprout boot new inventory --standalone`
- **THEN** the generated package includes a local Console Boot and a wheel command named after its distribution
- **AND** the standalone extra includes the runtime requirements and terminal dependencies
- **AND** the module works without importing its Boot when used by a monolith
- **AND** generation without the flag omits the Boot file, script and standalone extra

#### Scenario: Check imports in a standalone module
- **WHEN** the import rule checks a project using its own Python package and an installed FastSprout module dependency
- **THEN** it permits those imports and continues to report disallowed third-party imports

#### Scenario: Check an installed test environment on each supported Python
- **WHEN** a generated workflow runs its test matrix
- **THEN** each job checks installed dependency compatibility and public type completeness
- **AND** each job writes JUnit and coverage reports for its Python version

#### Scenario: Check code organisation
- **WHEN** development rules inspect project code
- **THEN** constants are declared in `consts.py` or `*_consts.py` and type definitions in `types.py` or `*_type.py`
- **AND** schemas and entities are declared in `schemas.py` or `*_schemas.py` and `entities.py` or `*_entities.py`, respectively
- **AND** service declarations have a dedicated service file
- **AND** related files with a repeated responsibility prefix are identified for grouping into a package
- **AND** test-file prefixes such as `test_` and `base_test_` are not treated as responsibilities
- **AND** enum members remain in their enum class
- **AND** type variables and other type declarations are not mistaken for constants

#### Scenario: Apply organisation checks to projects
- **WHEN** FastSprout checks its own source, tests, and standalone examples
- **THEN** project file-organisation checks are not imposed on them
- **AND** the independently packaged examples under `examples/modular` and generated projects enable those checks

#### Scenario: Enforce type and test coverage
- **WHEN** a generated project or independently packaged modular example runs its checks
- **THEN** public API type completeness is checked with BasedPyright
- **AND** its tests measure package coverage and fail below 100 percent

#### Scenario: Reuse testing contracts across services
- **WHEN** a project derives tests for its data service or REST endpoint from a FastSprout testing suite
- **THEN** pytest collects and runs the shared contract tests against the project's service or endpoint
- **AND** the suite uses synthetic or project-provided domain data and isolates state between tests
- **AND** failures report broken behavior rather than claiming coverage of untested domain logic

#### Scenario: Test a data service with a chosen backend
- **WHEN** a project declares its entity type, data service, and backend factory
- **THEN** the testing suite enters and cleans up the selected backend for each test
- **AND** the inherited contract tests exercise the supplied service
- **AND** the same suite checks single and bulk CRUD operations by default
- **AND** it checks enabled operations and skips disabled operations before generating their samples
- **AND** it checks generated field, synchronous, and asynchronous predicates against matching and non-matching entities
- **AND** synthetic original and updated samples identify the same entity
- **AND** the project can override the generated samples for domain constraints

#### Scenario: Test custom DataS filters
- **WHEN** a DataS service uses custom filters in its queries
- **THEN** the suite discovers the filters it can identify from the service without requiring a separate registration
- **AND** it discovers `filter_schema` from the DataS contract and generates values that satisfy its declared types and constraints
- **AND** `list(filters=...)` and the REST list route use the same schema and `apply_filters` predicates, with equality for non-null fields by default
- **AND** it generates typed filter inputs and synthetic matching and non-matching entities where possible
- **AND** it checks query results against the filter conditions, including synchronous and asynchronous predicates
- **AND** generated values exercise equality and inclusive lower and upper bounds, including values on and outside each boundary
- **AND** schema value validation remains separate from comparisons against entity fields
- **AND** checks cover declared length constraints as well as numeric constraints
- **AND** the development linter reports statically identifiable missing checks for declared Field constraints
- **AND** these checks run directly against DataS without a REST or other interface adapter
- **AND** projects can override generated samples for domain rules
- **AND** the documentation explains that contract checks do not prove the intended business rules

#### Scenario: Test custom filters through REST
- **WHEN** REST exposes a DataS service with custom filters
- **THEN** the REST contract generates typed request parameters and synthetic data where possible
- **AND** the request parameters are derived from the same filter schema used by DataS
- **AND** it checks that matching and non-matching data are reflected correctly in responses
- **AND** projects can override generated inputs and samples for domain rules

#### Scenario: Test a service independently of its interfaces
- **WHEN** a project tests a service and its actions
- **THEN** the reusable testing API operates on the service and its declared actions
- **AND** it does not require an HTTP application, routes, or an interface adapter
- **AND** it generates typed inputs and checks the declared return type for each action, including actions in nested groups
- **AND** the project can override generated inputs and isolate dependencies
- **AND** business expectations remain separate assertions

#### Scenario: Check data service tests before execution
- **WHEN** a project declares a DataS test without its service or backend
- **THEN** the development linter reports the missing declaration
- **AND** Pyright and mypy check the backend, service, and sample types
- **AND** normal entity constructors expose field names and types to the type checker

#### Scenario: A change is reviewed and released
- **WHEN** a module change enters review and its verified commit is later merged or tagged
- **THEN** the change checks run without duplicate review pipelines or repeated full merge/tag tests
- **AND** package artifacts and test reports are available while documentation jobs remain optional

#### Scenario: Review a fork whose source branch is named development
- **WHEN** a pull or merge request targets `main` from a fork's `development` branch
- **THEN** the normal review checks run
- **AND** the promotion exception applies only to requests between `development` and `main` in the same repository

### Requirement: CI claims require evidence from the relevant environment
Generated workflow validation SHALL distinguish local command/workflow checks from actual execution on GitLab and GitHub. A completed end-to-end CI task SHALL include successful remote execution and rejection of a representative invalid change.

#### Scenario: Only local workflow validation has run
- **WHEN** workflow syntax and equivalent commands pass locally without a remote run
- **THEN** reporting states that remote execution is still unverified
- **AND** the remote CI acceptance task remains incomplete
