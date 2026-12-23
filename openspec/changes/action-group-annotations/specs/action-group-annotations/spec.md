## ADDED Requirements

### Requirement: Action group dependency type resolution

Decorating an action group SHALL NOT require unrelated deferred type-only names to be available at runtime. An implicit dependency SHALL resolve its own field type in the namespace where that field was declared.

#### Scenario: An unrelated field is only available to static type checking
- **WHEN** an action group declares an unrelated deferred type-only field and an explicit or implicit dependency field
- **THEN** the group decorates and its dependency resolves without importing the unrelated field type

#### Scenario: The dependency annotation is inherited or Annotated
- **WHEN** an implicit dependency uses a field type inherited from a base class or wrapped in Annotated
- **THEN** the injector resolves the declared underlying provider type
- **AND** an inherited annotation uses the namespace of its declaring module

#### Scenario: The dependency annotation uses a type parameter
- **WHEN** an implicit dependency uses a type parameter declared on its group or an inherited contract
- **THEN** decoration retains the type parameter from its declaring class

#### Scenario: The dependency uses a class-only annotation
- **WHEN** an implicit dependency uses a class-only annotation such as ClassVar or Final
- **THEN** decoration preserves that annotation without treating it as a function parameter

#### Scenario: The implicit dependency type cannot be resolved
- **WHEN** an implicit dependency is missing a type annotation or the annotation cannot be resolved
- **THEN** decoration raises FastSproutError identifying the missing annotation or type

#### Scenario: An explicit dependency has no field annotation
- **WHEN** an action group field declares a dependency with an explicit provider but no annotation
- **THEN** the group decorates and resolves the declared provider

#### Scenario: Dependency types remain visible to type checkers
- **WHEN** a class or callable provides a typed group dependency
- **THEN** the dependency descriptor and group field retain their value type

#### Scenario: An existing callable annotation provides a dependency
- **WHEN** an implicit dependency annotation resolves to a callable provider
- **THEN** the group continues to resolve it as before
