# Design

Keep existing dictionary keys and hashable-provider cache behavior. For an unhashable provider, retain a private cache key that compares by the provider's identity and holds it for the key's lifetime. Use that key in invocation bindings and dependency caches; the provider itself remains unchanged.

Only hashable sources can be looked up in the existing provider and override dictionaries. A hashable contract can still map to an unhashable callable implementation. Using an unhashable instance as a dictionary key would require changing the public mapping behavior and is outside this increment.
