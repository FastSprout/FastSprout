# Tasks

## 1. Publication timing (FST-73)

- [ ] 1.1 Specify explicit immediate and deferred publication, including calls outside a transaction. Test both against existing EventBus and pub behavior.
- [ ] 1.2 Bind deferred messages to the owning DataR transaction. Test concurrent and sequential scopes, savepoints, aborts and commit failures.

## 2. Durable delivery (FST-71)

- [ ] 2.1 Define message identity, delivery guarantees and idempotency. Test atomic persistence of the outbox row with the business write.
- [ ] 2.2 Dispatch after commit and test retries after broker outage, process restart and duplicate delivery.
- [ ] 2.3 Agree on publication declarations with FST-51 and FST-65. Verify the approved contract with a publisher and a subscriber.
