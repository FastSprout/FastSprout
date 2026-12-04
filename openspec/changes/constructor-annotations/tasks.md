## 1. Constructor dependency annotations

- [x] 1.1 Resolve class call parameter annotations without evaluating unrelated fields or requiring return annotations to resolve; verify direct injection and module activation, supported constructor forms, typing-only fields, installed module wheels, and Pydantic settings signatures.
- [x] 1.2 Allow a type-only annotation when a constructor parameter explicitly supplies its provider, without weakening implicit dependency validation.
- [x] 1.3 Accept explicitly supplied constructor arguments with unavailable annotations while continuing to validate other dependencies.
- [x] 1.5 Avoid evaluating the same constructor annotation again when deriving a dependency cache key.
