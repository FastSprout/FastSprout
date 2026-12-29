# Service composition and architecture checks

## Purpose

Service and DataS both support reads. Developers need to know when to join data, compose actions in a workflow or introduce a separate read model.

## ADDED Requirements

### Requirement: Composition diagnostics

The checker SHALL identify both roles and the offending call site for each forbidden dependency.

#### Scenario: A project contains a forbidden dependency

- **WHEN** a project contains a forbidden dependency
- **THEN** CI reports the configured severity and source location.

### Requirement: Allowed composition

The checker SHALL accept the documented workflow and multi-entity read examples.

#### Scenario: A workflow composes actions through an allowed edge

- **WHEN** a workflow composes actions through an allowed edge
- **THEN** the checker emits no composition violation.
