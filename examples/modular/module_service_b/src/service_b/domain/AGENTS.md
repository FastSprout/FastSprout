# Domain rules

Keep business rules, value types, constants and enums here. Domain code is the
lowest internal dependency level and stays independent of actions, facade,
operation contracts and settings.

Keep invocation, transport and startup concerns outside this package. Export
types needed by consumers explicitly through the module facade. Add structure
only when the business responsibility requires it.
