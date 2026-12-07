# Facade test rules

Test consumer imports from `service_b` and `service_b.facade`, including precise
typing of the exported operations and values. Verify that the base installation
can expose the facade without implementation-only dependencies.

Check that public imports do not instantiate settings or activate resources. Keep
architecture enforcement in import-linter rather than duplicating its import
parser in tests. A passing static graph is not a successful runtime import.
