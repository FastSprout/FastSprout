# Domain test rules

Test business invariants and value behavior directly with deterministic inputs.
Parametrize related boundaries and reuse existing domain fixtures.

Domain tests should run without module startup, transport clients or settings.
Assert business outcomes rather than reproducing the implementation or checking
unchanging constant declarations.
