# Settings test rules

Check defaults, explicit overrides, validation and configuration isolation
between module instances. Use pytest environment fixtures so tests restore the
environment after each scenario.

Use explicit test values and temporary files. Keep settings tests independent of
real environment files, credentials, network services and optional docs tooling.
Verify that importing the settings declaration does not instantiate it.
