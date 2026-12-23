## ADDED Requirements

### Requirement: Bound actions do not retain unreachable groups

The bound-action cache SHALL preserve action identity per group instance without preventing an unreachable group and its actions from being collected.

#### Scenario: A group stores its own bound action
- **WHEN** the group and stored action have no external references
- **THEN** garbage collection can reclaim the group and action

#### Scenario: Independent slotted groups expose actions
- **WHEN** two groups that do not support weak references expose the same method
- **THEN** repeated access to each group's action preserves its identity while that action is referenced
- **AND** calls use the corresponding group instance

#### Scenario: An action is retained independently of its group
- **WHEN** the caller keeps a bound action after dropping its group reference
- **THEN** the action remains callable
- **AND** the group can be collected once the action is released
