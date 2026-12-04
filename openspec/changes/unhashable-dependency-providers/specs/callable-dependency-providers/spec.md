## ADDED Requirements

### Requirement: Callable providers do not require a hash
A callable instance SHALL resolve without changes to its class, whether supplied directly to Depends or registered as the implementation of a hashable contract.

#### Scenario: An action resolves an unhashable provider
- **WHEN** an action uses an unhashable callable as a parameter dependency or action dependency
- **THEN** the callable is invoked and its result is available as for a hashable callable

#### Scenario: Independent modules configure a provider
- **WHEN** two module activations register an unhashable implementation of a dependency contract
- **THEN** each implementation receives its own module's settings

#### Scenario: A configured override uses an unhashable implementation
- **WHEN** an override maps a hashable contract to an unhashable callable
- **THEN** resolution uses that callable with the configuring injector's dependencies

### Requirement: Unhashable provider caching uses identity
Repeated uses of the same unhashable callable SHALL respect use_cache. Distinct unhashable instances SHALL have independent cache entries even when they compare equal.

#### Scenario: Cache an unhashable callable
- **WHEN** an action resolves the same unhashable callable more than once
- **THEN** it is invoked once when caching is enabled and once per use when caching is disabled

#### Scenario: Equal instances are separate providers
- **WHEN** an action resolves distinct equal unhashable callables
- **THEN** each instance is invoked separately

#### Scenario: An invocation releases its cache
- **WHEN** a provider is no longer referenced outside an invocation cache
- **THEN** it remains available until the cache closes and can be collected afterward
