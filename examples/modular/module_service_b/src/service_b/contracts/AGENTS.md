# Contract rules

Define precisely typed operation interfaces, inputs, results and public error
contracts. Reuse existing FastSprout schema and action contracts. Export the
consumer-facing subset through `service_b.facade`.

Contracts may use domain types. Keep them independent of action implementations,
settings, clients and resources. Preserve compatibility deliberately when
changing a public contract; package version constraints alone do not validate
the contract of a separately running provider.
