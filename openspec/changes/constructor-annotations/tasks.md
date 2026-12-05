## 1. Constructor dependency annotations

- [x] 1.1 Resolve class call parameter annotations without evaluating unrelated fields or requiring return annotations to resolve; verify direct injection and module activation, supported constructor forms, typing-only fields, installed module wheels, and Pydantic settings signatures.
- [x] 1.2 Allow a type-only annotation when a constructor parameter explicitly supplies its provider, without weakening implicit dependency validation.
- [x] 1.3 Accept explicitly supplied constructor arguments with unavailable annotations while continuing to validate other dependencies.
- [x] 1.5 Avoid evaluating the same constructor annotation again when deriving a dependency cache key.
- [x] Report unusable callable signatures at the dependency boundary, preserving the original cause.
- [x] 1.6 Use None defaults for unrelated optional constructor parameters with unavailable types, while preserving dependency errors.
- [x] 1.4 Preserve forwarded operation arguments with type-only annotations without overriding explicitly declared dependency providers.
- [x] 1.7 Treat missing qualified annotation members as unavailable types without masking unrelated attribute errors.
- [x] 1.8 Resolve explicit providers in postponed Annotated constructor parameters during direct module activation.
- [x] Keep annotation, argument-binding and provider-call tests within the dependency injector lint limits without changing resolution or resource lifetime.
- [x] Verify installed Modular type completeness while preserving injector callback signatures, including keyword arguments for asynchronous provider calls.
