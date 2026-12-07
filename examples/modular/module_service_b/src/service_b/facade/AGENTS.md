# Facade rules

Expose the module's supported public types explicitly from this package and
maintain `__all__`. The module root may re-export this same public surface.
Consumers use these exports rather than files beneath the facade or other
internal packages, including in `TYPE_CHECKING` blocks.

Reuse contracts, domain types and settings declarations. Keep the facade
independent of action implementations and optional runtime dependencies.
Importing it must not read settings, create resources or activate a module.
Export only implemented objects; do not hide missing implementations with
fallback imports or placeholder runtime behavior.
