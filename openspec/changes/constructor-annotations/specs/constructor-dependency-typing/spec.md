## Purpose

Class providers can declare typed dependencies without unrelated class fields interfering with construction.

## ADDED Requirements

### Requirement: Resolve only class call parameter annotations
The injector SHALL resolve class provider dependencies from the annotations of the class call's parameters without evaluating unrelated class attributes or requiring return annotations to resolve. It SHALL preserve supported constructor, metaclass, and explicit signature behavior in synchronous and asynchronous resolution.

#### Scenario: Facade has a typing-only field
- **WHEN** a module facade declares a public field whose type is imported only for type checking
- **THEN** the injector constructs the facade without evaluating that field annotation
- **AND** its constructor dependencies resolve from the module's settings

#### Scenario: Installed modules use typing-only contracts
- **WHEN** two installed module distributions declare facade fields using types imported only for type checking
- **THEN** Boot discovers and constructs both modules without importing those types at runtime
- **AND** the consumer receives the provider facade through its constructor

#### Scenario: Class field annotation has a side effect
- **WHEN** a class provider has an unrelated field annotation with an expression
- **THEN** dependency resolution does not evaluate that field annotation

#### Scenario: Constructor uses postponed dependency types
- **WHEN** a class call parameter uses a postponed or nested forward-reference dependency annotation
- **THEN** the injector resolves it in the call's defining namespace, including inherited and decorated constructors

#### Scenario: A constructor dependency type is missing
- **WHEN** an implicit constructor dependency type is unavailable in the defining namespace
- **THEN** the injector raises a FastSprout error naming the class and missing type
- **AND** it preserves the underlying error instead of using a name from another module

#### Scenario: An explicit provider has a type-only annotation
- **WHEN** a constructor parameter explicitly names its dependency provider
- **AND** its annotation refers to a type available only to the type checker
- **THEN** synchronous and asynchronous injection call the explicit provider
- **AND** other constructor dependencies remain validated and annotations are not evaluated twice

#### Scenario: An explicit provider is resolved through the injector
- **WHEN** the injector resolves a class with an explicit provider and a constructor annotation expression
- **THEN** the annotation expression is evaluated once, including while deriving its dependency cache key
- **AND** this also applies when that class is a nested dependency

#### Scenario: An explicitly supplied argument has a type-only annotation
- **WHEN** a caller supplies a positional or keyword argument whose constructor annotation is unavailable at runtime
- **THEN** synchronous and asynchronous injection preserve that value, including when its annotation declares a dependency
- **AND** other implicit dependencies are still resolved or reported as errors

#### Scenario: An installed module uses an explicit resource provider
- **WHEN** an installed consumer module uses an explicit resource provider with a type-only annotation
- **THEN** Boot activates its installed dependency and the consumer
- **AND** their resources close in reverse order, including after failed startup

#### Scenario: An optional-looking parameter declares an annotated dependency
- **WHEN** a parameter has a default and declares an implicit dependency through an aliased marker in `Annotated`
- **AND** the dependency type is unavailable at runtime
- **THEN** the injector reports the missing type instead of silently using the default

#### Scenario: The class call uses another callable
- **WHEN** the class call derives its signature from a custom `__new__`, metaclass `__call__`, or explicit signature
- **THEN** the injector resolves dependencies from that call's declared parameters
- **AND** an unresolved return annotation does not prevent construction
- **AND** an explicit signature works when an alternative callable has no inspectable signature

#### Scenario: An inherited metaclass defines the constructor call
- **WHEN** a class inherits a metaclass call with a dependency annotation
- **THEN** the annotation resolves in the metaclass that defined the call
- **AND** a same-named type in a derived metaclass does not replace it
