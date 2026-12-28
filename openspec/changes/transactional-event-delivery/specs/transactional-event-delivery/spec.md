# Transactional publication and durable event delivery

## Purpose

Immediate publication can expose a write that later rolls back. An in-memory callback can lose a committed event when the process exits.

## ADDED Requirements

### Requirement: Transaction ownership

Deferred publication SHALL follow its own transaction and discard messages on rollback or failed commit.

#### Scenario: Two concurrent scopes publish and only one commits

- **WHEN** two concurrent scopes publish and only one commits
- **THEN** only the committed scope releases its messages.

### Requirement: Durable delivery

The dispatcher SHALL recover committed pending messages after a restart.

#### Scenario: A broker becomes available after an outage and restart

- **WHEN** a broker becomes available after an outage and restart
- **THEN** the dispatcher retries with the original message identity.
