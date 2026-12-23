# Design

Use an internal exception subclass of FastSproutError and RuntimeError so both existing RuntimeError handlers and framework-wide handlers work.
